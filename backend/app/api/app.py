"""FastAPI application factory and lifecycle management."""

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.agent.checkpoint import persistent_agent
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
from app.services.notification_service import sync_notification_inbox
from app.services.reminder_service import dispatch_due_reminders


logger = logging.getLogger(__name__)


async def _reminder_loop():
    """提醒循环。

    功能说明：提醒循环。

    返回：
        无返回值（None）。
    """
    while True:
        try:
            result = await dispatch_due_reminders()
            logger.info("提醒调度完成: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("提醒调度失败")
        await asyncio.sleep(60)


async def _notification_loop():
    """通知循环。

    功能说明：通知循环。

    返回：
        无返回值（None）。
    """
    while True:
        try:
            result = await sync_notification_inbox()
            logger.info("通知收件箱同步完成: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("通知收件箱同步失败")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用生命周期管理（启动与关闭时的资源初始化/清理）。

    功能说明：应用生命周期管理（启动与关闭时的资源初始化/清理）。

    参数：
        _app（FastAPI）：应用。

    返回：
        无返回值（None）。
    """
    validate_runtime_settings(settings)
    tangkang_mode = settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang"
    if tangkang_mode:
        from app.db.tangkang import open_pool, verify_schema

        await open_pool()
        await verify_schema()
    else:
        await initialize_database()
    # TangKang schema does not contain the legacy notification/reminder tables;
    # its inbox and reminder jobs stay disabled until they are mapped to tk_* tables.
    reminder_task = (
        asyncio.create_task(_reminder_loop())
        if settings.WECHAT_REMINDER_ENABLED and not tangkang_mode
        else None
    )
    notification_task = (
        None if tangkang_mode else asyncio.create_task(_notification_loop())
    )
    try:
        yield
    finally:
        if reminder_task:
            reminder_task.cancel()
            await asyncio.gather(reminder_task, return_exceptions=True)
        if notification_task:
            notification_task.cancel()
            await asyncio.gather(notification_task, return_exceptions=True)
        await persistent_agent.close()
        if tangkang_mode:
            from app.db.tangkang import close_pool

            await close_pool()
        await engine.dispose()


def create_app() -> FastAPI:
    """创建应用。

    功能说明：创建应用。

    返回：
        FastAPI：函数处理结果。
    """
    application = FastAPI(
        title="糖康智护后端 API",
        version="2.0.0",
        description="医疗健康管理接口。所有 AI 与统计内容仅供参考，不构成诊断或治疗建议。",
        lifespan=lifespan,
    )
    configure_middlewares(application, settings)
    tangkang_mode = settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang"
    routers = (
        (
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
        if tangkang_mode
        else (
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
    )
    for router in routers:
        application.include_router(router)

    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/uploads",
        StaticFiles(directory=str(upload_dir)),
        name="uploads",
    )
    # 内容 Banner 等静态资源（/static/banner/glucose.png 等）
    static_dir = Path(__file__).resolve().parents[1] / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/static",
        StaticFiles(directory=str(static_dir)),
        name="static",
    )
    return application


app = create_app()
