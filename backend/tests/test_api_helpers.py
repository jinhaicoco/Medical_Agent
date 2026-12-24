"""API 公共辅助与全局异常处理的单元测试。"""
import sys
import unittest
from pathlib import Path

from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.common import like_contains
from app.api.errors import _translate_validation_error, register_exception_handlers


class ApiHelpersTests(unittest.TestCase):
    def test_like_contains_escapes_wildcards(self):
        self.assertEqual(like_contains("50%_a\\b"), "%50\\%\\_a\\\\b%")
        self.assertEqual(like_contains("  米饭  "), "%米饭%")
        self.assertEqual(like_contains(None), "%%")
        self.assertEqual(like_contains("   "), "%%")

    def test_translate_validation_error(self):
        self.assertEqual(
            _translate_validation_error(
                {"type": "missing", "loc": ("body", "glucose_value")}
            ),
            "缺少必填项：血糖值",
        )
        self.assertEqual(
            _translate_validation_error(
                {"type": "int_parsing", "loc": ("query", "page")}
            ),
            "page必须是数字",
        )
        self.assertEqual(
            _translate_validation_error(
                {
                    "type": "string_too_long",
                    "loc": ("body", "remark"),
                    "ctx": {"max_length": 255},
                }
            ),
            "备注过长（最多 255 个字符）",
        )
        self.assertEqual(
            _translate_validation_error(
                {
                    "type": "greater_than_equal",
                    "loc": ("query", "page"),
                    "ctx": {"ge": 1},
                }
            ),
            "page不能小于 1",
        )
        self.assertEqual(
            _translate_validation_error(
                {"type": "date_parsing", "loc": ("query", "start")}
            ),
            "start日期格式应为 YYYY-MM-DD",
        )
        self.assertEqual(
            _translate_validation_error(
                {"type": "something_else", "loc": ("body", "unknown_field")}
            ),
            "unknown_field格式不正确",
        )

    def test_validation_and_unhandled_exception_handlers(self):
        app = FastAPI()
        register_exception_handlers(app)

        class Payload(BaseModel):
            glucose_value: float = Field(ge=0.5, le=40)

        @app.post("/probe")
        async def probe(item: Payload):
            return {"ok": True, "value": item.glucose_value}

        @app.get("/boom")
        async def boom():
            raise RuntimeError("boom")

        client = TestClient(app, raise_server_exceptions=False)
        ok_res = client.post("/probe", json={"glucose_value": 5.6})
        self.assertEqual(ok_res.status_code, 200)

        missing_res = client.post("/probe", json={})
        self.assertEqual(missing_res.status_code, 422)
        self.assertIn("缺少必填项：血糖值", missing_res.json()["detail"][0]["msg"])

        bad_type_res = client.post("/probe", json={"glucose_value": "abc"})
        self.assertEqual(bad_type_res.status_code, 422)
        self.assertIn("血糖值必须是数字", bad_type_res.json()["detail"][0]["msg"])

        range_res = client.post("/probe", json={"glucose_value": 100})
        self.assertEqual(range_res.status_code, 422)
        self.assertIn("血糖值不能大于 40", range_res.json()["detail"][0]["msg"])

        with self.assertLogs("app.api.errors", level="ERROR"):
            boom_res = client.get("/boom")
        self.assertEqual(boom_res.status_code, 500)
        self.assertEqual(boom_res.json()["detail"], "服务器内部错误，请稍后重试")


class ArticleRefreshHelperTests(unittest.TestCase):
    def test_normalize_title_ignores_punctuation_and_case(self):
        from app.services.article_refresh import _normalize_title

        self.assertEqual(
            _normalize_title("控糖饮食：5 个误区！"),
            _normalize_title("控糖饮食 5个误区"),
        )
        self.assertNotEqual(_normalize_title("GI 指数"), _normalize_title("空腹血糖"))

    def test_build_candidate_filters_noise_and_unknown_sources(self):
        from app.services.article_refresh import _build_candidate

        relevant = {
            "title": "糖尿病患者如何科学控糖饮食",
            "summary": "控糖饮食要关注主食与升糖指数。",
            "link": "https://www.nhc.gov.cn/guihuaxxs/s3585u/202401/abc.shtml",
            "published_at": None,
        }
        candidate = _build_candidate(relevant)
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["source"], "国家卫健委")
        self.assertEqual(candidate["category"], "饮食")

        irrelevant = dict(relevant, title="今日股市行情", summary="大盘收涨")
        self.assertIsNone(_build_candidate(irrelevant))

        spam = dict(relevant, title="糖尿病用药招聘信息")
        self.assertIsNone(_build_candidate(spam))

        unknown_source = dict(relevant, link="https://baike.baidu.com/item/血糖")
        self.assertIsNone(_build_candidate(unknown_source))

        # 知乎等自媒体/聚合资讯站不再收录
        self.assertIsNone(_build_candidate(dict(relevant, link="https://www.zhihu.com/question/123")))
        self.assertIsNone(_build_candidate(dict(relevant, link="https://www.39.net/a/123.html")))


if __name__ == "__main__":
    unittest.main()
