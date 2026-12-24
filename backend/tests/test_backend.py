"""后端主测试套件：覆盖认证、健康记录、家庭、通知等核心接口及数据访问逻辑的自动化测试。
"""
import asyncio
import base64
import csv
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import TypedDict
from unittest.mock import AsyncMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DIR = Path(tempfile.mkdtemp(prefix="medical_agent_test_", dir=os.environ.get("TEMP", None)))
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(TEST_DIR / 'medical.db').as_posix()}"
os.environ["CHECKPOINT_DATABASE_URL"] = f"sqlite+aiosqlite:///{(TEST_DIR / 'checkpoint.sqlite').as_posix()}"
os.environ["DATABASE_SCHEMA_MODE"] = "legacy"
os.environ["JWT_SECRET_KEY"] = "unit-test-secret-key-0123456789abcdef0123456789"
os.environ["UPLOAD_DIR"] = str(TEST_DIR / "uploads")
os.environ["WECHAT_REMINDER_ENABLED"] = "false"

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import Annotated
from langgraph.graph.message import add_messages

from app.agent.checkpoint import persistent_agent, setup_checkpointer
from app.config.config import Settings, settings
from app.config.rate_limit import ai_rate_limiter
from app.config.runtime import validate_runtime_settings
from app.main import app
from scripts.db_backup import backup_database
from scripts.db_restore import restore_sqlite
from app.services.reminder_service import _claim_reminder, _finish_claim, _reserve_subscription
from app.services.notification_service import sync_notification_inbox
from app.db.models import AsyncSessionLocal, ReminderSubscription


class BackendIntegrationTests(unittest.TestCase):
    """后端集成测试类：基于 TestClient 对后端核心接口做端到端测试。"""

    @classmethod
    def setUpClass(cls):
        """设置恢复类。

        功能说明：设置恢复类。

        返回：
            无返回值（None）。
        """
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        """tearDown类。

        功能说明：tearDown类。

        返回：
            无返回值（None）。
        """
        cls.client.__exit__(None, None, None)
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def make_user(self):
        """生成用户。

        功能说明：生成用户。

        返回：
            tuple：包含记录 ID 与状态等字段的结果元组。
        """
        username = "test_" + uuid.uuid4().hex[:10]
        response = self.client.post(
            "/register",
            json={"username": username, "password": "Test1234", "privacy_accepted": True},
        )
        self.assertEqual(response.status_code, 201, response.text)
        login = self.client.post("/login", data={"username": username, "password": "Test1234"})
        self.assertEqual(login.status_code, 200, login.text)
        tokens = login.json()
        return username, tokens, {"Authorization": "Bearer " + tokens["access_token"]}

    def test_health_and_validation(self):
        """测试：健康校验。

        功能说明：测试：健康校验。

        返回：
            无返回值（None）。
        """
        response = self.client.get("/health", headers={"X-Request-ID": "test-request-123"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database"], "connected")
        self.assertEqual(response.headers["X-Request-ID"], "test-request-123")
        ready = self.client.get("/ready")
        self.assertEqual(ready.status_code, 200, ready.text)
        self.assertEqual(ready.json()["schema_version"], 8)
        invalid = self.client.post(
            "/register", json={"username": "ab", "password": "123", "age": 0}
        )
        self.assertEqual(invalid.status_code, 422)

    def test_refresh_logout_and_password_invalidation(self):
        """测试：刷新退出登录密码失效。

        功能说明：测试：刷新退出登录密码失效。

        返回：
            无返回值（None）。
        """
        username, tokens, headers = self.make_user()
        refresh = self.client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
        self.assertEqual(refresh.status_code, 200, refresh.text)
        new_tokens = refresh.json()
        logout = self.client.post(
            "/auth/logout",
            headers=headers,
            json={"refresh_token": new_tokens["refresh_token"]},
        )
        self.assertEqual(logout.status_code, 200, logout.text)
        self.assertEqual(self.client.get("/user/info", headers=headers).status_code, 401)
        self.assertEqual(
            self.client.post("/auth/refresh", json={"refresh_token": new_tokens["refresh_token"]}).status_code,
            401,
        )
        _, tokens2, headers2 = self.make_user()
        changed = self.client.put(
            "/user/change-password",
            headers=headers2,
            json={"old_password": "Test1234", "new_password": "New1234"},
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(self.client.get("/user/info", headers=headers2).status_code, 401)
        self.assertNotEqual(username, "")

    def test_historical_records_pagination_and_stats(self):
        """测试：历史记录分页统计。

        功能说明：测试：历史记录分页统计。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        yesterday = date.today() - timedelta(days=1)
        for value in (5.5, 8.0):
            response = self.client.post(
                "/glucose/add",
                headers=headers,
                json={
                    "glucose_value": value,
                    "measure_period": "空腹",
                    "record_time": f"{yesterday.isoformat()}T08:00:00",
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
        response = self.client.post(
            "/glucose/add",
            headers=headers,
            json={
                "glucose_value": 8.0,
                "measure_period": "餐后2小时",
                "record_time": datetime.now().replace(second=0, microsecond=0).isoformat(),
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        listing = self.client.get(
            "/glucose/list",
            headers=headers,
            params={"start": yesterday.isoformat(), "end": yesterday.isoformat(), "page_size": 1},
        ).json()
        self.assertEqual(listing["total"], 2)
        self.assertEqual(len(listing["items"]), 1)
        self.assertEqual(listing["data"], listing["items"])
        self.assertTrue(listing["items"][0]["record_time"].startswith(yesterday.isoformat()))
        stats = self.client.get(
            "/glucose/stats",
            headers=headers,
            params={"start": yesterday.isoformat(), "end": yesterday.isoformat()},
        ).json()
        self.assertEqual(stats["count"], 2)
        self.assertEqual(stats["target_rate"], 50.0)
        future = self.client.post(
            "/glucose/add",
            headers=headers,
            json={
                "glucose_value": 6.0,
                "measure_period": "随机",
                "record_time": (datetime.now() + timedelta(hours=1)).isoformat(),
            },
        )
        self.assertEqual(future.status_code, 422)
        self.assertEqual(
            self.client.post(
                "/sport/add", headers=headers, json={"sport_type": "快走", "duration": 0}
            ).status_code,
            422,
        )

    def test_structured_diet_nutrients_and_private_export(self):
        """测试：结构化饮食营养素私有导出。

        功能说明：测试：结构化饮食营养素私有导出。

        返回：
            无返回值（None）。
        """
        username, _, headers = self.make_user()
        diet = self.client.post(
            "/diet/add",
            headers=headers,
            json={
                "meal_type": "午餐",
                "food_content": "糙米饭和鸡胸肉",
                "calories": 420,
                "carbohydrate": 45,
                "protein": 32,
                "fat": 10,
                "fiber": 6,
                "sugar": 3,
                "remark": "=2+2",
            },
        )
        self.assertEqual(diet.status_code, 200, diet.text)
        listing = self.client.get("/diet/list", headers=headers).json()
        item = listing["items"][0]
        self.assertEqual(item["protein"], 32)
        self.assertEqual(item["fiber"], 6)
        summary = self.client.get("/report/summary", headers=headers, params={"type": "day"}).json()
        self.assertEqual(summary["diet"]["total_protein"], 32)
        self.assertEqual(summary["diet"]["total_fiber"], 6)

        exported = self.client.get("/user/export", headers=headers)
        self.assertEqual(exported.status_code, 200, exported.text)
        self.assertEqual(exported.headers["content-type"], "application/zip")
        self.assertEqual(exported.headers["x-export-row-count"], "2")
        with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
            self.assertIn("diet.csv", archive.namelist())
            self.assertIn("diet_templates.csv", archive.namelist())
            self.assertIn("profile.csv", archive.namelist())
            self.assertIn("chat_history.csv", archive.namelist())
            self.assertIn("health_observations.csv", archive.namelist())
            self.assertIn("blood_glucose.csv", archive.namelist())
            self.assertNotIn(username.encode(), exported.content)
            with archive.open("diet.csv") as csv_file:
                rows = list(csv.DictReader(io.TextIOWrapper(csv_file, encoding="utf-8-sig")))
        self.assertEqual(rows[0]["protein_g"], "32.0")
        self.assertEqual(rows[0]["fiber_g"], "6.0")
        self.assertEqual(rows[0]["remark"], "'=2+2")

    def test_diet_templates_save_reuse_search_and_isolate(self):
        """测试：饮食模板保存复用搜索隔离。

        功能说明：测试：饮食模板保存复用搜索隔离。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        created = self.client.post(
            "/diet/add",
            headers=headers,
            json={
                "meal_type": "早餐",
                "food_content": "燕麦粥和鸡蛋",
                "calories": 310,
                "carbohydrate": 36,
                "protein": 18,
                "fat": 9,
                "fiber": 5,
                "sugar": 2,
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        record_id = created.json()["id"]
        template = self.client.post(
            f"/diet/templates/from-record/{record_id}",
            headers=headers,
            json={"name": "工作日早餐"},
        )
        self.assertEqual(template.status_code, 201, template.text)
        template_id = template.json()["id"]
        self.assertEqual(template.json()["protein"], 18)

        duplicate = self.client.post(
            f"/diet/templates/from-record/{record_id}",
            headers=headers,
            json={"name": "工作日早餐"},
        )
        self.assertEqual(duplicate.status_code, 409)

        found = self.client.get(
            "/diet/templates",
            headers=headers,
            params={"search": "燕麦", "page": 1, "page_size": 5},
        ).json()
        self.assertEqual(found["total"], 1)
        self.assertEqual(found["items"][0]["id"], template_id)

        yesterday_time = datetime.combine(date.today() - timedelta(days=1), datetime.min.time()).replace(hour=8)
        used = self.client.post(
            f"/diet/templates/{template_id}/use",
            headers=headers,
            json={"meal_type": "午餐", "meal_time": yesterday_time.isoformat(), "remark": "复用模板"},
        )
        self.assertEqual(used.status_code, 201, used.text)
        self.assertEqual(used.json()["meal_type"], "午餐")
        self.assertEqual(used.json()["protein"], 18)
        self.assertEqual(used.json()["food_content"], "燕麦粥和鸡蛋")

        _, _, other_headers = self.make_user()
        self.assertEqual(
            self.client.get("/diet/templates", headers=other_headers).json()["total"],
            0,
        )
        self.assertEqual(
            self.client.post(
                f"/diet/templates/{template_id}/use",
                headers=other_headers,
                json={},
            ).status_code,
            404,
        )
        deleted = self.client.delete(f"/diet/templates/{template_id}", headers=headers)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(
            self.client.get("/diet/list", headers=headers).json()["total"],
            2,
        )

    def test_export_is_isolated_by_user_and_requires_auth(self):
        """测试：导出隔离按用户要求认证。

        功能说明：测试：导出隔离按用户要求认证。

        返回：
            无返回值（None）。
        """
        _, _, owner_headers = self.make_user()
        self.client.post(
            "/glucose/add",
            headers=owner_headers,
            json={"glucose_value": 6.4, "measure_period": "空腹"},
        )
        _, _, other_headers = self.make_user()
        exported = self.client.get("/user/export", headers=other_headers)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported.headers["x-export-row-count"], "1")
        self.assertEqual(self.client.get("/user/export").status_code, 401)

    def test_glucose_csv_import_is_validated_and_idempotent(self):
        """测试：血糖CSV导入校验幂等。

        功能说明：测试：血糖CSV导入校验幂等。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        template = self.client.get("/glucose/import/template.csv", headers=headers)
        self.assertEqual(template.status_code, 200)
        self.assertIn("source_record_id", template.text)

        reading_time = (datetime.now() - timedelta(days=1)).replace(second=0, microsecond=0)
        csv_content = (
            "record_time,glucose_value,measure_period,source_record_id\r\n"
            f"{reading_time.strftime('%Y-%m-%d %H:%M')},6.4,餐后2小时,reading-001\r\n"
            f"{reading_time.strftime('%Y-%m-%d %H:%M')},6.4,餐后2h,reading-001\r\n"
        ).encode("utf-8-sig")
        imported = self.client.post(
            "/glucose/import/csv?source=libre",
            headers=headers,
            files={"file": ("readings.csv", csv_content, "text/csv")},
        )
        self.assertEqual(imported.status_code, 200, imported.text)
        self.assertEqual(imported.json()["rows_in_file"], 2)
        self.assertEqual(imported.json()["imported"], 1)
        self.assertEqual(imported.json()["duplicates"], 1)

        repeated = self.client.post(
            "/glucose/import/csv?source=libre",
            headers=headers,
            files={"file": ("readings.csv", csv_content, "text/csv")},
        )
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["imported"], 0)
        self.assertEqual(repeated.json()["duplicates"], 2)
        listing = self.client.get(
            "/glucose/list", headers=headers, params={"start": reading_time.date().isoformat()}
        ).json()
        imported_item = next(item for item in listing["items"] if item["source"] == "libre")
        self.assertEqual(imported_item["measure_period"], "餐后2h")
        self.assertEqual(imported_item["source_record_id"], "reading-001")

        split_columns = (
            "日期,时间,血糖值,时段\r\n"
            f"{reading_time.date().isoformat()},{reading_time.strftime('%H:%M')},5.8,空腹\r\n"
        ).encode("gb18030")
        split_import = self.client.post(
            "/glucose/import/csv?source=device2",
            headers=headers,
            files={"file": ("device.csv", split_columns, "text/csv")},
        )
        self.assertEqual(split_import.status_code, 200, split_import.text)
        self.assertEqual(split_import.json()["imported"], 1)

        invalid_content = (
            "record_time,glucose_value,measure_period\r\n"
            f"{reading_time.strftime('%Y-%m-%d %H:%M')},6.0,空腹\r\n"
            f"{reading_time.strftime('%Y-%m-%d %H:%M')},90,空腹\r\n"
        ).encode("utf-8")
        invalid = self.client.post(
            "/glucose/import/csv?source=invalid-source",
            headers=headers,
            files={"file": ("bad.csv", invalid_content, "text/csv")},
        )
        self.assertEqual(invalid.status_code, 422, invalid.text)
        self.assertIn("0.1-33.3", invalid.json()["detail"])

    def test_android_health_connect_sync_is_idempotent_and_private(self):
        """测试：安卓健康连接同步幂等私有。

        功能说明：测试：安卓健康连接同步幂等私有。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        now = datetime.now(timezone.utc).replace(microsecond=0)
        sleep_start = now - timedelta(hours=8)
        sleep_end = now - timedelta(hours=1)
        batch = {
            "app_version": "1.2.3",
            "records": [
                {
                    "record_type": "steps_daily",
                    "external_id": "steps-" + date.today().isoformat(),
                    "start_time": now.replace(hour=0, minute=0, second=0).isoformat(),
                    "end_time": now.isoformat(),
                    "value": 4200,
                    "timezone": "UTC",
                    "metadata": {"source_app": "health_connect"},
                },
                {
                    "record_type": "heart_rate",
                    "external_id": "hr-" + uuid.uuid4().hex,
                    "start_time": (now - timedelta(minutes=10)).isoformat(),
                    "value": 72,
                    "timezone": "UTC",
                },
                {
                    "record_type": "sleep",
                    "external_id": "sleep-" + uuid.uuid4().hex,
                    "start_time": sleep_start.isoformat(),
                    "end_time": sleep_end.isoformat(),
                    "value": 7,
                    "timezone": "UTC",
                },
                {
                    "record_type": "weight",
                    "external_id": "weight-" + uuid.uuid4().hex,
                    "start_time": now.isoformat(),
                    "value": 68.2,
                    "timezone": "UTC",
                },
            ],
        }
        sync = self.client.post(
            "/wearables/health-connect/sync", headers=headers, json=batch
        )
        self.assertEqual(sync.status_code, 200, sync.text)
        self.assertEqual(sync.json()["inserted"], 4)
        repeated = self.client.post(
            "/wearables/health-connect/sync", headers=headers, json=batch
        )
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["inserted"], 0)
        self.assertEqual(repeated.json()["unchanged"], 4)

        updated_batch = dict(batch)
        updated_batch["records"] = [dict(record) for record in batch["records"]]
        updated_batch["records"][0]["value"] = 4500
        updated = self.client.post(
            "/wearables/health-connect/sync", headers=headers, json=updated_batch
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["updated"], 1)

        status = self.client.get("/wearables/health-connect/status", headers=headers).json()
        self.assertTrue(status["connected"])
        self.assertEqual(status["record_count"], 4)
        summary = self.client.get(
            "/wearables/health-connect/summary",
            headers=headers,
            params={"days": 7},
        ).json()
        self.assertTrue(any(item["steps"] == 4500 for item in summary["items"]))
        records = self.client.get(
            "/wearables/health-connect/records",
            headers=headers,
            params={"record_type": "heart_rate"},
        ).json()
        self.assertEqual(records["total"], 1)

        _, _, other_headers = self.make_user()
        other_status = self.client.get(
            "/wearables/health-connect/status", headers=other_headers
        ).json()
        self.assertFalse(other_status["connected"])
        self.assertEqual(other_status["record_count"], 0)
        self.assertEqual(
            self.client.delete(
                "/wearables/health-connect/data", headers=other_headers
            ).json()["deleted_records"],
            0,
        )
        disconnected = self.client.delete(
            "/wearables/health-connect/data", headers=headers
        )
        self.assertEqual(disconnected.status_code, 200, disconnected.text)
        self.assertEqual(disconnected.json()["deleted_records"], 4)
        self.assertFalse(
            self.client.get(
                "/wearables/health-connect/status", headers=headers
            ).json()["connected"]
        )

    def test_visit_report_pdf_is_private_and_audited(self):
        """测试：就诊报告PDF私有审计。

        功能说明：测试：就诊报告PDF私有审计。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        observed_at = datetime.now().replace(second=0, microsecond=0)
        glucose = self.client.post(
            "/glucose/add",
            headers=headers,
            json={
                "glucose_value": 6.1,
                "measure_period": "空腹",
                "record_time": observed_at.isoformat(),
                "remark": "就诊报告记录",
            },
        )
        self.assertEqual(glucose.status_code, 200, glucose.text)
        report = self.client.get(
            "/reports/visit.pdf",
            headers=headers,
            params={
                "start": observed_at.date().isoformat(),
                "end": observed_at.date().isoformat(),
            },
        )
        self.assertEqual(report.status_code, 200, report.content[:200])
        self.assertEqual(report.headers["content-type"], "application/pdf")
        self.assertTrue(report.content.startswith(b"%PDF-"))
        self.assertGreater(len(report.content), 1000)
        self.assertIn("visit_report_", report.headers["content-disposition"])
        audit = self.client.get("/audit/logs", headers=headers).json()
        self.assertEqual(audit["items"][0]["action"], "export_visit_report")
        self.assertEqual(
            self.client.get("/reports/visit.pdf").status_code,
            401,
        )
        too_wide = self.client.get(
            "/reports/visit.pdf",
            headers=headers,
            params={"start": "2024-01-01", "end": "2026-01-01"},
        )
        self.assertEqual(too_wide.status_code, 422)

    def test_health_observations_validation_trend_and_user_scope(self):
        """测试：健康观测记录校验趋势用户范围。

        功能说明：测试：健康观测记录校验趋势用户范围。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        weight = self.client.post(
            "/health/observations",
            headers=headers,
            json={"kind": "weight", "value": 67.5, "observed_at": datetime.now().isoformat()},
        )
        self.assertEqual(weight.status_code, 201, weight.text)
        pressure = self.client.post(
            "/health/observations",
            headers=headers,
            json={"kind": "blood_pressure", "systolic": 118, "diastolic": 76},
        )
        self.assertEqual(pressure.status_code, 201, pressure.text)
        sleep = self.client.post(
            "/health/observations",
            headers=headers,
            json={"kind": "sleep", "value": 7.5},
        )
        self.assertEqual(sleep.status_code, 201, sleep.text)
        symptom = self.client.post(
            "/health/observations",
            headers=headers,
            json={"kind": "symptom", "text": "午餐后轻微口渴", "remark": "主观记录"},
        )
        self.assertEqual(symptom.status_code, 201, symptom.text)

        invalid = self.client.post(
            "/health/observations",
            headers=headers,
            json={"kind": "blood_pressure", "systolic": 70, "diastolic": 110},
        )
        self.assertEqual(invalid.status_code, 422)
        trend = self.client.get(
            "/health/observations/trend",
            headers=headers,
            params={"kind": "blood_pressure", "days": 7},
        )
        self.assertEqual(trend.status_code, 200, trend.text)
        self.assertEqual(trend.json()["count"], 1)
        self.assertEqual(trend.json()["items"][0]["systolic"], 118)

        filtered = self.client.get(
            "/health/observations",
            headers=headers,
            params={"kind": "sleep", "page": 1, "page_size": 1},
        ).json()
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["unit"], "hours")

        _, _, other_headers = self.make_user()
        other_list = self.client.get("/health/observations", headers=other_headers).json()
        self.assertEqual(other_list["total"], 0)
        cross_user_delete = self.client.delete(
            f"/health/observations/{weight.json()['id']}", headers=other_headers
        )
        self.assertEqual(cross_user_delete.status_code, 404)

    def test_profile_and_medicine_plan(self):
        """测试：个人资料药品计划。

        功能说明：测试：个人资料药品计划。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        info = self.client.get("/user/info", headers=headers).json()
        self.assertIsNone(info["age"])
        self.assertIsNone(info["gender"])
        profile = self.client.put(
            "/user/profile",
            headers=headers,
            json={
                "age": 34,
                "gender": 1,
                "height": 170,
                "weight": 68,
                "diabetes_type": "2型",
                "target_glucose_min": 4.0,
                "target_glucose_max": 8.0,
            },
        )
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertEqual(profile.json()["bmi"], 23.5)
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )
        avatar = self.client.post(
            "/user/avatar", headers=headers, files={"file": ("avatar.png", png, "image/png")}
        )
        self.assertEqual(avatar.status_code, 200, avatar.text)
        self.assertEqual(self.client.get(avatar.json()["avatar_url"]).status_code, 200)

        now = datetime.now()
        first = (now - timedelta(hours=3)).replace(second=0, microsecond=0)
        second = (now - timedelta(hours=2)).replace(second=0, microsecond=0)
        plan = self.client.post(
            "/medicine/plan",
            headers=headers,
            json={
                "medicine_name": "二甲双胍",
                "dosage": "0.5g",
                "frequency": "daily",
                "times": [first.strftime("%H:%M"), second.strftime("%H:%M")],
                "start_date": date.today().isoformat(),
            },
        )
        self.assertEqual(plan.status_code, 201, plan.text)
        plan_id = plan.json()["id"]
        taken = self.client.post(
            "/medicine/intake",
            headers=headers,
            json={
                "plan_id": plan_id,
                "scheduled_time": first.isoformat(),
                "status": "taken",
                "taken_time": now.isoformat(),
            },
        )
        self.assertEqual(taken.status_code, 200, taken.text)
        today = self.client.get("/medicine/today", headers=headers).json()
        self.assertEqual(len(today["taken"]), 1)
        self.assertEqual(len(today["missed"]), 1)
        adherence = self.client.get("/medicine/adherence", headers=headers, params={"days": 1}).json()
        self.assertEqual(adherence["scheduled_count"], 2)
        self.assertEqual(adherence["adherence_rate"], 50.0)
        edited = self.client.put(
            f"/medicine/plan/{plan_id}",
            headers=headers,
            json={"times": [first.strftime("%H:%M"), second.strftime("%H:%M")]},
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(
            self.client.get("/medicine/adherence", headers=headers, params={"days": 1}).json()["adherence_rate"],
            50.0,
        )
        stopped = self.client.delete(f"/medicine/plan/{plan_id}", headers=headers)
        self.assertEqual(stopped.status_code, 200)
        preserved = self.client.get("/medicine/adherence", headers=headers, params={"days": 1}).json()
        self.assertEqual(preserved["scheduled_count"], 2)
        self.assertEqual(preserved["adherence_rate"], 50.0)

    def test_medicine_stock_refill_and_usage_are_idempotent(self):
        """测试：药品库存refillusage幂等。

        功能说明：测试：药品库存refillusage幂等。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        now = datetime.now().replace(second=0, microsecond=0)
        scheduled = (now - timedelta(hours=2)).replace(hour=max(0, now.hour - 2))
        # Ensure the schedule date stays today and the timestamp is not in the future.
        if scheduled.date() != date.today() or scheduled >= now:
            scheduled = (now - timedelta(minutes=5)).replace(second=0, microsecond=0)
        plan = self.client.post(
            "/medicine/plan",
            headers=headers,
            json={
                "medicine_name": "库存测试药",
                "frequency": "daily",
                "times": [scheduled.strftime("%H:%M")],
                "start_date": date.today().isoformat(),
                "stock_quantity": 10,
                "stock_unit": "片",
                "low_stock_threshold": 9,
            },
        )
        self.assertEqual(plan.status_code, 201, plan.text)
        plan_id = plan.json()["id"]
        intake_payload = {
            "plan_id": plan_id,
            "scheduled_time": scheduled.isoformat(),
            "status": "taken",
            "quantity_used": 2,
        }
        intake = self.client.post("/medicine/intake", headers=headers, json=intake_payload)
        self.assertEqual(intake.status_code, 200, intake.text)
        self.assertEqual(intake.json()["stock_quantity"], 8)
        self.assertTrue(intake.json()["is_low_stock"])
        repeated = self.client.post("/medicine/intake", headers=headers, json=intake_payload)
        self.assertEqual(repeated.status_code, 200, repeated.text)
        self.assertEqual(repeated.json()["stock_quantity"], 8)
        self.client.portal.call(sync_notification_inbox)
        inbox = self.client.get(
            "/notifications", headers=headers, params={"unread_only": True}
        ).json()
        low_stock_notice = next(item for item in inbox["items"] if item["kind"] == "low_stock")
        self.assertIn("库存偏低", low_stock_notice["title"])
        self.assertEqual(
            self.client.get("/notifications/unread-count", headers=headers).json()["unread_count"],
            inbox["unread_count"],
        )
        marked = self.client.post(
            f"/notifications/{low_stock_notice['id']}/read", headers=headers
        )
        self.assertEqual(marked.status_code, 200, marked.text)
        self.assertEqual(
            self.client.get("/notifications/unread-count", headers=headers).json()["unread_count"],
            inbox["unread_count"] - 1,
        )
        preferences = self.client.put(
            "/notifications/preferences",
            headers=headers,
            json={
                "in_app_enabled": True,
                "wechat_enabled": False,
                "quiet_start": "22:00",
                "quiet_end": "07:00",
                "timezone": "Asia/Shanghai",
            },
        )
        self.assertEqual(preferences.status_code, 200, preferences.text)
        self.assertFalse(preferences.json()["wechat_enabled"])

        mismatch = self.client.post(
            f"/medicine/plan/{plan_id}/stock",
            headers=headers,
            json={"quantity": 5, "unit": "盒"},
        )
        self.assertEqual(mismatch.status_code, 422)
        restocked = self.client.post(
            f"/medicine/plan/{plan_id}/stock",
            headers=headers,
            json={"quantity": 10, "unit": "片", "note": "补充库存"},
        )
        self.assertEqual(restocked.status_code, 200, restocked.text)
        self.assertEqual(restocked.json()["stock_quantity"], 18)
        self.assertFalse(restocked.json()["is_low_stock"])
        active_inbox = self.client.get("/notifications", headers=headers).json()
        self.assertFalse(any(item["kind"] == "low_stock" for item in active_inbox["items"]))
        history = self.client.get(
            f"/medicine/plan/{plan_id}/stock/history", headers=headers
        ).json()["items"]
        self.assertEqual(len(history), 3)
        stock = self.client.get("/medicine/stock", headers=headers).json()
        self.assertEqual(stock["low_stock_count"], 0)

        _, _, other_headers = self.make_user()
        self.assertEqual(self.client.get("/medicine/stock", headers=other_headers).json()["items"], [])
        self.assertEqual(
            self.client.post(
                f"/medicine/plan/{plan_id}/stock",
                headers=other_headers,
                json={"quantity": 10, "unit": "片"},
            ).status_code,
            404,
        )

    def test_appointment_reminders_and_user_isolation(self):
        """测试：预约提醒用户隔离。

        功能说明：测试：预约提醒用户隔离。

        返回：
            无返回值（None）。
        """
        _, _, headers = self.make_user()
        now = datetime.now().replace(second=0, microsecond=0)
        appointment_at = now + timedelta(days=2)
        appointment = self.client.post(
            "/appointments",
            headers=headers,
            json={
                "title": "复诊",
                "provider": "内分泌科",
                "location": "门诊楼",
                "appointment_at": appointment_at.isoformat(),
                "reminder_minutes_before": 10080,
            },
        )
        self.assertEqual(appointment.status_code, 201, appointment.text)
        appointment_id = appointment.json()["id"]
        self.assertEqual(
            appointment.json()["reminder_at"],
            (appointment_at - timedelta(days=7)).isoformat(),
        )
        due = self.client.get("/appointments/reminders/due", headers=headers).json()
        self.assertEqual(len(due["items"]), 1)
        self.client.portal.call(sync_notification_inbox)
        notifications = self.client.get("/notifications", headers=headers).json()
        appointment_notice = next(
            item for item in notifications["items"] if item["kind"] == "appointment_due"
        )
        ack = self.client.post(
            f"/appointments/{appointment_id}/reminder/ack", headers=headers
        )
        self.assertEqual(ack.status_code, 200, ack.text)
        self.assertEqual(
            self.client.get("/appointments/reminders/due", headers=headers).json()["items"],
            [],
        )
        self.assertFalse(
            any(
                item["id"] == appointment_notice["id"]
                for item in self.client.get("/notifications", headers=headers).json()["items"]
            )
        )
        completed = self.client.put(
            f"/appointments/{appointment_id}",
            headers=headers,
            json={"status": "completed"},
        )
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(completed.json()["status"], "completed")

        _, _, other_headers = self.make_user()
        self.assertEqual(self.client.get("/appointments", headers=other_headers).json()["items"], [])
        self.assertEqual(
            self.client.delete(f"/appointments/{appointment_id}", headers=other_headers).status_code,
            404,
        )
        in_past = self.client.post(
            "/appointments",
            headers=headers,
            json={"title": "过去的复诊", "appointment_at": (now - timedelta(days=1)).isoformat()},
        )
        self.assertEqual(in_past.status_code, 422)

    def test_reminder_claim_is_idempotent_and_retryable(self):
        """测试：提醒领取幂等retryable。

        功能说明：测试：提醒领取幂等retryable。

        返回：
            无返回值（None）。
        """
        username, _, _ = self.make_user()

        async def scenario():
            """场景。

            功能说明：场景。

            返回：
                无返回值（None）。
            """
            base = {
                "username": username,
                "plan_id": None,
                "template_id": "test-template",
                "scheduled_time": datetime.now(),
                "idempotency_key": uuid.uuid4().hex,
            }
            claims = await asyncio.gather(_claim_reminder(base), _claim_reminder(base))
            active = [claim for claim in claims if claim is not None]
            self.assertEqual(len(active), 1)
            await _finish_claim(active[0], "skipped", "test retry")
            retry = await _claim_reminder(base)
            self.assertIsNotNone(retry)
            await _finish_claim(retry, "sent", None)
            self.assertIsNone(await _claim_reminder(base))

        self.client.portal.call(scenario)

    def test_failed_reminder_restores_reserved_subscription(self):
        """测试：失败提醒恢复reserved订阅。

        功能说明：测试：失败提醒恢复reserved订阅。

        返回：
            无返回值（None）。
        """
        username, _, _ = self.make_user()
        template_id = "restore-template"

        async def scenario():
            """场景。

            功能说明：场景。

            返回：
                无返回值（None）。
            """
            async with AsyncSessionLocal() as session:
                session.add(
                    ReminderSubscription(
                        username=username,
                        template_id=template_id,
                        status="active",
                        remaining_count=1,
                    )
                )
                await session.commit()
            base = {
                "username": username,
                "plan_id": None,
                "template_id": template_id,
                "scheduled_time": datetime.now(),
                "idempotency_key": uuid.uuid4().hex,
            }
            claim = await _claim_reminder(base)
            self.assertIsNotNone(claim)
            reservation = await _reserve_subscription(username, template_id)
            self.assertIsNotNone(reservation)
            self.assertEqual(reservation["remaining_count"], 0)
            await _finish_claim(claim, "failed", "mock send failure", reservation)
            async with AsyncSessionLocal() as session:
                restored = await session.scalar(
                    select(ReminderSubscription).where(
                        ReminderSubscription.username == username,
                        ReminderSubscription.template_id == template_id,
                    )
                )
                self.assertEqual(restored.remaining_count, 1)
                self.assertEqual(restored.status, "active")

        from sqlalchemy import select

        self.client.portal.call(scenario)

    def test_reminder_subscription_uses_server_template_and_single_grant(self):
        """测试：提醒订阅使用服务端模板单个授予。

        功能说明：测试：提醒订阅使用服务端模板单个授予。

        返回：
            无返回值（None）。
        """
        username, _, headers = self.make_user()
        openid = "openid_" + uuid.uuid4().hex
        connection = sqlite3.connect(TEST_DIR / "medical.db")
        connection.execute("UPDATE user SET wx_openid=? WHERE username=?", (openid, username))
        connection.commit()
        connection.close()
        template_id = "configured-template"
        with patch.object(settings, "WECHAT_REMINDER_TEMPLATE_ID", template_id):
            wrong_template = self.client.post(
                "/medicine/subscribe",
                headers=headers,
                json={"template_id": "caller-selected-template", "status": "active"},
            )
            self.assertEqual(wrong_template.status_code, 422)
            too_many = self.client.post(
                "/medicine/subscribe",
                headers=headers,
                json={"template_id": template_id, "status": "active", "remaining_count": 20},
            )
            self.assertEqual(too_many.status_code, 422)
            saved = self.client.post(
                "/medicine/subscribe",
                headers=headers,
                json={"template_id": template_id, "status": "active", "remaining_count": 1},
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            state = self.client.get("/medicine/reminders", headers=headers).json()
        self.assertEqual(saved.json()["remaining_count"], 1)
        self.assertEqual(state["subscriptions"][0]["template_id"], template_id)

    def test_family_binding_audit_and_steps(self):
        """测试：家庭绑定审计步数。

        功能说明：测试：家庭绑定审计步数。

        返回：
            无返回值（None）。
        """
        _, _, owner_headers = self.make_user()
        owner = self.client.get("/user/info", headers=owner_headers).json()["username"]
        _, _, family_headers = self.make_user()
        family = self.client.get("/user/info", headers=family_headers).json()["username"]
        code = self.client.post("/family/bind/create", headers=owner_headers).json()["invite_code"]
        accepted = self.client.post(
            "/family/bind/accept", headers=family_headers, json={"invite_code": code}
        )
        self.assertEqual(accepted.status_code, 200, accepted.text)
        binding_list = self.client.get("/family/bind/list", headers=owner_headers).json()
        binding_id = binding_list["owners"][0]["id"]
        care_people_before_grant = self.client.get(
            "/family/care/people", headers=family_headers
        ).json()["items"]
        self.assertEqual(len(care_people_before_grant), 1)
        self.assertFalse(care_people_before_grant[0]["can_view_health_data"])
        denied_before_grant = self.client.get(
            f"/family/shared/{owner}/summary", headers=family_headers
        )
        self.assertEqual(denied_before_grant.status_code, 403)
        permissions = self.client.put(
            f"/family/bind/{binding_id}/permissions",
            headers=owner_headers,
            json={
                "permissions": ["glucose", "sport", "diet", "medicine"],
                "expires_at": (datetime.now() + timedelta(days=30)).isoformat(),
            },
        )
        self.assertEqual(permissions.status_code, 200, permissions.text)
        self.client.post(
            "/glucose/add",
            headers=owner_headers,
            json={"glucose_value": 9.5, "measure_period": "餐后2h"},
        )
        summary = self.client.get(f"/family/shared/{owner}/summary", headers=family_headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        self.assertEqual(len(summary.json()["abnormal_glucose"]), 1)
        detail = self.client.get(
            f"/family/care/{owner}/records/glucose",
            headers=family_headers,
            params={"days": 7},
        )
        self.assertEqual(detail.status_code, 200, detail.text)
        self.assertEqual(detail.json()["total"], 1)
        logs = self.client.get("/audit/logs", headers=family_headers).json()
        self.assertEqual(logs["items"][0]["action"], "view_shared_records")
        glucose_only = self.client.put(
            f"/family/bind/{binding_id}/permissions",
            headers=owner_headers,
            json={"permissions": ["glucose"]},
        )
        self.assertEqual(glucose_only.status_code, 200, glucose_only.text)
        limited_summary = self.client.get(
            f"/family/shared/{owner}/summary", headers=family_headers
        ).json()
        self.assertIn("latest_glucose", limited_summary)
        self.assertNotIn("sport_count", limited_summary)
        denied_diet = self.client.get(
            f"/family/care/{owner}/records/diet", headers=family_headers
        )
        self.assertEqual(denied_diet.status_code, 403)
        revoked = self.client.put(
            f"/family/bind/{binding_id}/permissions",
            headers=owner_headers,
            json={"permissions": []},
        )
        self.assertEqual(revoked.status_code, 200)
        revoked_summary = self.client.get(
            f"/family/shared/{owner}/summary", headers=family_headers
        )
        self.assertEqual(revoked_summary.status_code, 403)
        steps = self.client.get("/sport/steps", headers=owner_headers, params={"days": 7}).json()["data"]
        self.assertEqual(len(steps), 7)
        self.assertTrue(all("date" in item and "steps" in item for item in steps))
        self.assertNotEqual(family, owner)

    def test_ai_rate_limit_and_timeout(self):
        """测试：AI速率限制超时。

        功能说明：测试：AI速率限制超时。

        返回：
            dict：包含 messages 字段的响应字典。
        """
        _, _, headers = self.make_user()

        async def fake_invoke(input_data, config, max_messages=20):
            """模拟调用。

            功能说明：模拟调用。

            参数：
                input_data：请求数据。
                config：配置。
                max_messages：max消息。

            返回：
                dict：包含 messages 字段的响应字典。
            """
            return {"messages": input_data["messages"] + [AIMessage(content="测试回答")]}

        with patch.object(ai_rate_limiter, "max_requests", 1), patch.object(
            persistent_agent, "invoke", side_effect=fake_invoke
        ):
            first = self.client.post("/chat", headers=headers, json={"user_query": "第一次"})
            self.assertEqual(first.status_code, 200, first.text)
            limited = self.client.post("/chat", headers=headers, json={"user_query": "第二次"})
            self.assertEqual(limited.status_code, 429, limited.text)
            self.assertGreaterEqual(int(limited.headers["Retry-After"]), 1)

        _, _, timeout_headers = self.make_user()

        async def slow_invoke(input_data, config, max_messages=20):
            """慢速调用。

            功能说明：慢速调用。

            参数：
                input_data：请求数据。
                config：配置。
                max_messages：max消息。

            返回：
                dict：包含 messages 字段的响应字典。
            """
            await asyncio.sleep(0.05)
            return {"messages": input_data["messages"]}

        with patch.object(settings, "AI_REQUEST_TIMEOUT_SECONDS", 0.01), patch.object(
            persistent_agent, "invoke", side_effect=slow_invoke
        ):
            timeout = self.client.post("/chat", headers=timeout_headers, json={"user_query": "超时测试"})
        self.assertEqual(timeout.status_code, 504, timeout.text)

    def test_account_deletion_removes_health_data(self):
        """测试：账户删除移除健康数据。

        功能说明：测试：账户删除移除健康数据。

        返回：
            无返回值（None）。
        """
        username, _, headers = self.make_user()
        self.client.post(
            "/glucose/add",
            headers=headers,
            json={"glucose_value": 6.0, "measure_period": "随机"},
        )
        invalid_avatar = self.client.put(
            "/user/profile", headers=headers, json={"avatar_url": "/uploads/avatars/../../.env"}
        )
        self.assertEqual(invalid_avatar.status_code, 422)
        deleted = self.client.request("DELETE", "/user", headers=headers, json={"password": "Test1234"})
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(self.client.get("/user/info", headers=headers).status_code, 401)
        login = self.client.post("/login", data={"username": username, "password": "Test1234"})
        self.assertEqual(login.status_code, 401)

    def test_wechat_account_can_delete_with_fresh_code(self):
        """测试：微信账户能否删除使用全新编码。

        功能说明：测试：微信账户能否删除使用全新编码。

        返回：
            无返回值（None）。
        """
        username, _, headers = self.make_user()
        openid = "wx_" + uuid.uuid4().hex
        connection = sqlite3.connect(TEST_DIR / "medical.db")
        connection.execute("UPDATE user SET wx_openid=? WHERE username=?", (openid, username))
        connection.commit()
        connection.close()
        with patch("app.api.routes.profile.code2session", new=AsyncMock(return_value={"openid": openid})):
            deleted = self.client.request(
                "DELETE", "/user", headers=headers, json={"wechat_code": "fresh-wechat-code"}
            )
        self.assertEqual(deleted.status_code, 200, deleted.text)
        login = self.client.post("/login", data={"username": username, "password": "Test1234"})
        self.assertEqual(login.status_code, 401)

    def test_chat_session_history_with_fake_agent(self):
        """测试：聊天会话历史使用模拟智能体。

        功能说明：测试：聊天会话历史使用模拟智能体。

        返回：
            dict：包含 messages 字段的响应字典。
        """
        _, _, headers = self.make_user()

        async def fake_invoke(input_data, config, max_messages=20):
            """模拟调用。

            功能说明：模拟调用。

            参数：
                input_data：请求数据。
                config：配置。
                max_messages：max消息。

            返回：
                dict：包含 messages 字段的响应字典。
            """
            return {"messages": input_data["messages"] + [AIMessage(content="测试回答")]}

        with patch.object(persistent_agent, "invoke", side_effect=fake_invoke):
            first = self.client.post("/chat", headers=headers, json={"user_query": "第一问"})
            self.assertEqual(first.status_code, 200, first.text)
            thread_id = first.json()["thread_id"]
            second = self.client.post(
                "/chat", headers=headers, json={"user_query": "第二问", "thread_id": thread_id}
            )
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual(second.json()["thread_id"], thread_id)
        history = self.client.get("/chat/history", headers=headers, params={"thread_id": thread_id}).json()
        self.assertEqual(history["total"], 2)
        with patch.object(persistent_agent, "delete_thread", side_effect=RuntimeError("checkpoint unavailable")):
            with self.assertRaises(RuntimeError):
                self.client.delete(f"/chat/history/{first.json()['session_id']}", headers=headers)
        self.assertEqual(
            self.client.get("/chat/history", headers=headers, params={"thread_id": thread_id}).status_code,
            200,
        )
        deleted = self.client.delete(f"/chat/history/{first.json()['session_id']}", headers=headers)
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(
            self.client.get("/chat/history", headers=headers, params={"thread_id": thread_id}).status_code,
            404,
        )


class CheckpointPersistenceTests(unittest.TestCase):
    """检查点PersistenceTests类：检查点Persistence测试。"""
    def test_messages_survive_reopen(self):
        """测试：消息仍保持重新打开。

        功能说明：测试：消息仍保持重新打开。

        返回：
            无返回值（None）。
        """
        async def scenario():
            """场景。

            功能说明：场景。

            返回：
                dict：包含 messages 字段的响应字典。
            """
            class State(TypedDict):
                """状态类：状态。"""
                messages: Annotated[list[AnyMessage], add_messages]

            def respond(state):
                """响应。

                功能说明：响应。

                参数：
                    state：状态。

                返回：
                    dict：包含 messages 字段的响应字典。
                """
                return {"messages": [AIMessage(content="ok")]}

            persistence_dir = Path(tempfile.mkdtemp(prefix="medical_checkpoint_test_", dir=os.environ.get("TEMP", None)))
            self.addCleanup(shutil.rmtree, persistence_dir, True)
            path = persistence_dir / "persistence.sqlite"
            config = {"configurable": {"thread_id": "persistent-thread"}}
            async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
                await setup_checkpointer(saver)
                graph = StateGraph(State).add_node("respond", respond).add_edge(START, "respond").add_edge("respond", END).compile(checkpointer=saver)
                await graph.ainvoke({"messages": [HumanMessage(content="first")]}, config)
            async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
                await setup_checkpointer(saver)
                graph = StateGraph(State).add_node("respond", respond).add_edge(START, "respond").add_edge("respond", END).compile(checkpointer=saver)
                snapshot = await graph.aget_state(config)
                self.assertEqual(len(snapshot.values["messages"]), 2)
                result = await graph.ainvoke({"messages": [HumanMessage(content="second")]}, config)
                self.assertEqual(len(result["messages"]), 4)

        asyncio.run(scenario())


class BackupRestoreTests(unittest.TestCase):
    """备份恢复Tests类：备份恢复测试。"""
    def test_sqlite_backup_manifest_and_restore(self):
        """测试：SQLite备份清单恢复。

        功能说明：测试：SQLite备份清单恢复。

        返回：
            无返回值（None）。
        """
        work_dir = Path(tempfile.mkdtemp(prefix="medical_backup_test_", dir=os.environ.get("TEMP", None)))
        self.addCleanup(shutil.rmtree, work_dir, True)
        source = work_dir / "source.db"
        checkpoint_source = work_dir / "checkpoint.sqlite"
        connection = sqlite3.connect(source)
        connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, value TEXT)")
        connection.execute("INSERT INTO sample (value) VALUES ('kept')")
        connection.commit()
        connection.close()
        checkpoint = sqlite3.connect(checkpoint_source)
        checkpoint.execute("CREATE TABLE checkpoints (thread_id TEXT)")
        checkpoint.commit()
        checkpoint.close()

        result = backup_database(
            f"sqlite+aiosqlite:///{source.as_posix()}",
            work_dir / "backups",
            checkpoint_url=f"sqlite+aiosqlite:///{checkpoint_source.as_posix()}",
            keep=2,
        )
        manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["files"]), 2)
        self.assertTrue(all(len(item["sha256"]) == 64 for item in manifest["files"]))
        backup_file = Path(result["files"][0])

        connection = sqlite3.connect(source)
        connection.execute("DELETE FROM sample")
        connection.commit()
        connection.close()
        pre_restore = restore_sqlite(backup_file, source)
        self.assertIsNotNone(pre_restore)
        self.assertTrue(pre_restore.exists())
        connection = sqlite3.connect(source)
        self.assertEqual(connection.execute("SELECT count(*) FROM sample").fetchone()[0], 1)
        connection.close()


class RuntimeConfigurationTests(unittest.TestCase):
    """运行时配置Tests类：运行时配置测试。"""
    def valid_production_settings(self, **overrides):
        """有效生产环境设置。

        功能说明：有效生产环境设置。

        参数：
            **overrides：入参 overrides。

        返回：
            返回处理结果（结构见调用处）。
        """
        values = {
            "ENVIRONMENT": "production",
            "JWT_SECRET_KEY": "production-secret-key-0123456789-abcdefghijklmnop",
            "DATABASE_URL": "mysql+aiomysql://app_user:app_password@localhost/medical_agent",
            "DEEPSEEK_API_KEY": "configured-api-key",
            "CORS_ORIGINS": "https://app.example.com",
            "DB_ECHO": False,
            "ACCESS_LOG": False,
        }
        values.update(overrides)
        return Settings(_env_file=None, **values)

    def test_valid_production_configuration_passes(self):
        """测试：有效生产环境配置通过。

        功能说明：测试：有效生产环境配置通过。

        返回：
            无返回值（None）。
        """
        validate_runtime_settings(self.valid_production_settings())

    def test_production_rejects_root_and_unsafe_cors(self):
        """测试：生产环境拒绝根不安全CORS。

        功能说明：测试：生产环境拒绝根不安全CORS。

        返回：
            无返回值（None）。
        """
        with self.assertRaisesRegex(RuntimeError, "root/admin/sa"):
            validate_runtime_settings(
                self.valid_production_settings(
                    DATABASE_URL="mysql+aiomysql://root:secret@localhost/medical_agent"
                )
            )
        with self.assertRaisesRegex(RuntimeError, "HTTPS"):
            validate_runtime_settings(
                self.valid_production_settings(CORS_ORIGINS="http://app.example.com")
            )
        with self.assertRaisesRegex(RuntimeError, "通配符"):
            validate_runtime_settings(self.valid_production_settings(CORS_ORIGINS="*"))

    def test_production_requires_wechat_secrets_when_reminders_enabled(self):
        """测试：生产环境要求微信密钥当提醒已启用。

        功能说明：测试：生产环境要求微信密钥当提醒已启用。

        返回：
            无返回值（None）。
        """
        with self.assertRaisesRegex(RuntimeError, "WECHAT_APPID"):
            validate_runtime_settings(
                self.valid_production_settings(WECHAT_REMINDER_ENABLED=True)
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
