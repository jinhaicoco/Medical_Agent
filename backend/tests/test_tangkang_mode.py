"""糖康模式测试套件：验证糖康 schema 下核心接口与业务规则是否正常。
"""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault(
    "DATABASE_URL", "sqlite+aiosqlite:///./medical.db"
)

from app.config.config import Settings, settings
from app.config.runtime import validate_runtime_settings
from app.db import tangkang


class TangKangModeTests(unittest.TestCase):
    """TangKang模式Tests类：TangKang模式测试。"""
    def test_runtime_validation_rejects_unsafe_tangkang_configuration(self):
        """测试：运行时校验拒绝不安全糖康配置。

        功能说明：测试：运行时校验拒绝不安全糖康配置。

        返回：
            无返回值（None）。
        """
        safe = Settings(
            _env_file=None,
            DATABASE_SCHEMA_MODE="tangkang",
            DATABASE_URL="mysql+aiomysql://tk_app:secret@127.0.0.1:3306/tangkang?charset=utf8mb4",
            JWT_SECRET_KEY="tangkang-test-secret-key-0123456789abcdef",
        )
        validate_runtime_settings(safe)

        root = safe.model_copy(
            update={"DATABASE_URL": "mysql+aiomysql://root:secret@127.0.0.1:3306/tangkang"}
        )
        with self.assertRaisesRegex(RuntimeError, "root/admin/sa"):
            validate_runtime_settings(root)

        wrong_database = safe.model_copy(
            update={"DATABASE_URL": "mysql+aiomysql://tk_app:secret@127.0.0.1:3306/other"}
        )
        with self.assertRaisesRegex(RuntimeError, "tangkang"):
            validate_runtime_settings(wrong_database)

        invalid_mode = safe.model_copy(update={"DATABASE_SCHEMA_MODE": "unknown"})
        with self.assertRaisesRegex(RuntimeError, "DATABASE_SCHEMA_MODE"):
            validate_runtime_settings(invalid_mode)

    def test_tangkang_pool_url_guard(self):
        """测试：糖康连接池地址守卫。

        功能说明：测试：糖康连接池地址守卫。

        返回：
            无返回值（None）。
        """
        with patch.object(
            settings,
            "DATABASE_URL",
            "mysql+aiomysql://tk_app:secret@127.0.0.1:3306/tangkang",
        ):
            url = tangkang._url()
            self.assertEqual(url.database, "tangkang")
        with patch.object(
            settings,
            "DATABASE_URL",
            "mysql+aiomysql://root:secret@127.0.0.1:3306/tangkang",
        ):
            with self.assertRaisesRegex(RuntimeError, "最小权限"):
                tangkang._url()
        with patch.object(
            settings,
            "DATABASE_URL",
            "sqlite+aiosqlite:///./medical.db",
        ):
            with self.assertRaisesRegex(RuntimeError, "tangkang"):
                tangkang._url()

    def test_legacy_mode_refuses_to_run_against_tangkang_database(self):
        """测试：旧版模式拒绝为执行针对糖康数据库。

        功能说明：测试：旧版模式拒绝为执行针对糖康数据库。

        返回：
            无返回值（None）。
        """
        import asyncio

        from app.db.migrations import initialize_database

        async def scenario():
            """场景。

            功能说明：场景。

            返回：
                无返回值（None）。
            """
            with patch.object(settings, "DATABASE_SCHEMA_MODE", "legacy"), patch.object(
                settings,
                "DATABASE_URL",
                "mysql+aiomysql://tk_app:secret@127.0.0.1:3306/tangkang",
            ):
                with self.assertRaisesRegex(RuntimeError, "DATABASE_SCHEMA_MODE=tangkang"):
                    await initialize_database()

        asyncio.run(scenario())

    def test_stored_procedure_identifiers_are_static(self):
        """测试：已存储存储过程identifiersstatic。

        功能说明：测试：已存储存储过程identifiersstatic。

        返回：
            无返回值（None）。
        """
        async def scenario():
            """场景。

            功能说明：场景。

            返回：
                无返回值（None）。
            """
            with self.assertRaises(ValueError):
                await tangkang.call_procedure("sp_record_glucose; DROP TABLE tk_user")
            with self.assertRaises(ValueError):
                await tangkang.call_procedure(
                    "sp_record_glucose", (1,), ("@out_id", "id); DROP TABLE tk_user")
                )

        import asyncio

        asyncio.run(scenario())

    def test_tangkang_app_uses_only_tangkang_routes(self):
        """测试：糖康应用使用仅路由。

        功能说明：测试：糖康应用使用仅路由。

        返回：
            无返回值（None）。
        """
        from app.api.app import create_app

        with patch.object(settings, "DATABASE_SCHEMA_MODE", "tangkang"):
            application = create_app()
        paths = {route.path for route in application.routes}
        self.assertIn("/glucose/trend", paths)
        self.assertIn("/login", paths)
        self.assertIn("/health", paths)
        self.assertIn("/medicine/plan", paths)
        self.assertIn("/diet/add", paths)
        self.assertIn("/family/bindings", paths)
        self.assertIn("/report/generate", paths)
        self.assertIn("/chat", paths)
        self.assertIn("/chat/history", paths)
        self.assertIn("/articles", paths)
        self.assertIn("/devices", paths)
        self.assertIn("/points/checkin", paths)
        self.assertIn("/user/settings", paths)
        self.assertIn("/health/goals", paths)
        self.assertIn("/admin/feedback", paths)
        self.assertNotIn("/appointments", paths)
        self.assertNotIn("/wearables/health-connect/sync", paths)


if __name__ == "__main__":
    unittest.main(verbosity=2)
