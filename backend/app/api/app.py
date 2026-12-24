"""FastAPI 应用工厂与生命周期管理。

职责：
1. ``lifespan``：启动时校验运行配置、按模式初始化数据库、拉起后台循环任务；
   关闭时先取消后台任务，再释放 Agent/数据库连接资源；
2. ``create_app``：装配中间件、全局异常处理、路由、静态目录，并返回应用实例；
3. 模块末尾的 ``app`` 供 ``uvicorn`` / ``app.main`` 直接导入。
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.agent.checkpoint import persistent_agent
from app.api.errors import register_exception_handlers
from app.api.middleware import configure_middlewares
from app.api.routes import (
    appointments,
    auth,
    chat,
    diet_templates,
    family,
    medicine,
    notifications,
    observations,
    profile,
    records,
    reports,
    system,
    tangkang as tangkang_routes,
    wearables,
)
from app.config.config import settings
from app.config.runtime import validate_runtime_settings
from app.db.models import engine
from app.db.migrations import initialize_database
from app.services.article_refresh import run_daily_article_refresh_if_due
from app.services.notification_service import sync_notification_inbox
from app.services.reminder_service import dispatch_due_reminders


logger = logging.getLogger(__name__)

# 后台循环任务的固定轮询间隔（秒）
BACKGROUND_POLL_SECONDS = 60


def _is_tangkang_mode() -> bool:
    """当前是否运行在 TangKang（tk_*）数据库模式。"""
    return settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang"


async def _reminder_loop() -> None:
    """提醒调度后台循环。

    每 60 秒扫描一次到期的用药/复诊提醒并投递；单轮异常只记录日志，
    不退出循环；收到任务取消时向外抛出 ``CancelledError`` 以正常结束。
    """
    while True:
        try:
            result = await dispatch_due_reminders()
            logger.info("提醒调度完成: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            # 单轮失败不能终止整个定时任务，记录堆栈后等待下一轮重试。
            logger.exception("提醒调度失败")
        await asyncio.sleep(BACKGROUND_POLL_SECONDS)


async def _notification_loop() -> None:
    """通知收件箱同步后台循环：把业务提醒同步为站内通知，行为与提醒循环一致。"""
    while True:
        try:
            result = await sync_notification_inbox()
            logger.info("通知收件箱同步完成: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("通知收件箱同步失败")
        await asyncio.sleep(BACKGROUND_POLL_SECONDS)


async def _article_refresh_loop() -> None:
    """科普文章每日自动更新后台循环。

    按 ``ARTICLE_AUTO_REFRESH_POLL_SECONDS`` 间隔检查一次是否到达每日刷新时间；
    每天最多实际刷新一次（由 ``article_refresh`` 模块的状态文件控制）。
    单轮异常只记录日志，不终止循环；收到取消信号时正常退出。
    """
    poll_seconds = max(30, int(settings.ARTICLE_AUTO_REFRESH_POLL_SECONDS))
    while True:
        try:
            result = await run_daily_article_refresh_if_due()
            if result is not None:
                logger.info("科普文章每日自动更新完成: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("科普文章每日自动更新失败")
        await asyncio.sleep(poll_seconds)


def _start_background_tasks(tangkang_mode: bool) -> list[asyncio.Task]:
    """按运行模式创建后台任务并返回任务列表，便于关闭时统一取消。

    TangKang schema 不包含旧版通知/提醒表，因此该模式下旧版两个循环不启动；
    但 TangKang 模式下会按配置启动科普文章每日自动更新循环。
    legacy 模式下提醒循环仍受 ``WECHAT_REMINDER_ENABLED`` 开关控制。
    """
    tasks: list[asyncio.Task] = []
    if not tangkang_mode:
        tasks.append(asyncio.create_task(_notification_loop()))
        if settings.WECHAT_REMINDER_ENABLED:
            tasks.append(asyncio.create_task(_reminder_loop()))
    elif settings.ARTICLE_AUTO_REFRESH_ENABLED:
        tasks.append(asyncio.create_task(_article_refresh_loop()))
    return tasks


async def _stop_background_tasks(tasks: list[asyncio.Task]) -> None:
    """取消后台任务并等待它们退出，吞掉取消过程中的异常避免影响关闭流程。"""
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用生命周期：启动时准备资源，关闭时按「任务 → Agent → 数据库」顺序释放。"""
    validate_runtime_settings(settings)
    tangkang_mode = _is_tangkang_mode()
    if tangkang_mode:
        # TangKang 使用外部预置的 MySQL schema，这里只建连接池并校验对象数量。
        from app.db.tangkang import open_pool, verify_schema

        await open_pool()
        await verify_schema()
    else:
        # legacy 模式使用项目自带 SQLAlchemy 模型，启动时自动建表/补列/迁移。
        await initialize_database()

    background_tasks = _start_background_tasks(tangkang_mode)
    try:
        yield
    finally:
        # 先停后台任务，避免关闭过程中继续写库或调用模型。
        await _stop_background_tasks(background_tasks)
        await persistent_agent.close()
        if tangkang_mode:
            from app.db.tangkang import close_pool

            await close_pool()
        await engine.dispose()


def _select_routers(tangkang_mode: bool) -> tuple:
    """根据数据库模式返回需要挂载的 APIRouter 列表。

    两种模式的路由集合互斥：TangKang 模式走 ``tangkang/*`` 下基于存储过程的
    接口；legacy 模式走旧版 SQLAlchemy 接口，避免同名路径互相覆盖。
    """
    if tangkang_mode:
        return (
            tangkang_routes.auth.router,
            tangkang_routes.glucose.router,
            tangkang_routes.medication.router,
            tangkang_routes.membership.router,
            tangkang_routes.diet_exercise.router,
            tangkang_routes.devices.router,
            tangkang_routes.engagement.router,
            tangkang_routes.family.router,
            tangkang_routes.reports.router,
            tangkang_routes.chat.router,
            tangkang_routes.content.router,
            tangkang_routes.settings.router,
            tangkang_routes.admin.router,
            tangkang_routes.system.router,
        )
    return (
        auth.router,
        profile.router,
        records.router,
        reports.router,
        diet_templates.router,
        medicine.router,
        appointments.router,
        observations.router,
        notifications.router,
        wearables.router,
        family.router,
        chat.router,
        system.router,
    )


def _mount_static_directories(application: FastAPI) -> None:
    """挂载用户上传目录与内置静态资源目录（目录不存在时自动创建）。"""
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/uploads",
        StaticFiles(directory=str(upload_dir)),
        name="uploads",
    )
    # 内容 Banner 等内置图片（/static/banner/glucose.png 等）
    static_dir = Path(__file__).resolve().parents[1] / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/static",
        StaticFiles(directory=str(static_dir)),
        name="static",
    )


def create_app() -> FastAPI:
    """创建并装配 FastAPI 应用实例。

    装配顺序：中间件（CORS/请求体大小/请求 ID）→ 全局异常处理 → 业务路由 →
    静态资源挂载。返回的实例已可交由 ASGI 服务器或 TestClient 使用。
    """
    application = FastAPI(
        title="糖康智护后端 API",
        version="2.0.0",
        description="医疗健康管理接口。所有 AI 与统计内容仅供参考，不构成诊断或治疗建议。",
        lifespan=lifespan,
    )
    configure_middlewares(application, settings)
    register_exception_handlers(application)
    for router in _select_routers(_is_tangkang_mode()):
        application.include_router(router)
    _mount_static_directories(application)
    return application


app = create_app()
