"""科普文章自动更新服务。

从公开 RSS 源（必应搜索 RSS、中国新闻网健康 RSS）采集最近与血糖/糖尿病相关的
文章摘要，仅保留国家卫生健康部门、疾控中心、医学会、公立医院及官方媒体等
权威来源，写入 ``tk_article`` 表供小程序「科普专区」展示。

只保存标题、摘要、来源和原文链接，不抓取受版权保护或需要登录的完整正文；
入库时按标题去重，重复刷新不会产生重复文章。
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import zipfile
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlparse
from xml.etree import ElementTree as ET

import httpx

from app.config.config import APP_DIR, BACKEND_DIR, settings
from app.db import tangkang


logger = logging.getLogger(__name__)

BING_RSS_URL = (
    "https://www.bing.com/search?q={query}&format=rss&setlang=zh-cn&cc=cn"
)
BING_QUERIES = (
    "血糖 糖尿病",
    "控糖 饮食",
    "血糖监测 最新",
    "糖尿病 用药",
    "糖尿病 运动",
)
CHINANEWS_HEALTH_RSS = "https://www.chinanews.com.cn/rss/health.xml"

# 每日自动整理文章使用的本地权威资料（只读取 docx 正文，不修改原文档）。
# 外部权威源当天没有新文章时，从这些指南轮换选取片段整理科普文章。
KNOWLEDGE_BASE_DIR = APP_DIR / "agent" / "knowledge_base"
DAILY_SOURCE_DOCS = (
    ("中国糖尿病防治指南（2024年版）.docx", "中国糖尿病防治指南（2024年版）"),
    ("中国糖尿病医学营养治疗指南.docx", "中国糖尿病医学营养治疗指南"),
    ("中国1型糖尿病诊治指南.docx", "中国1型糖尿病诊治指南"),
    ("中国持续葡萄糖监测临床应用指南.docx", "中国持续葡萄糖监测临床应用指南"),
    ("中国妊娠期糖尿病母儿共同管理指南.docx", "中国妊娠期糖尿病母儿共同管理指南"),
    ("2型糖尿病患者体重管理专家共识.docx", "2型糖尿病患者体重管理专家共识"),
    ("糖尿病的三级预防.docx", "糖尿病的三级预防"),
    ("糖尿病的分类.docx", "糖尿病的分类"),
)
DAILY_ARTICLE_CATEGORIES = (
    "血糖监测",
    "饮食",
    "运动",
    "用药",
    "急救",
    "老年关怀",
    "基础知识",
    "并发症",
    "预防",
)

# 与血糖、糖尿病相关的关键词；标题或摘要至少命中一个才会收录
KEYWORDS = (
    "血糖",
    "糖尿病",
    "控糖",
    "降糖",
    "升糖",
    "胰岛素",
    "糖化血红蛋白",
    "低血糖",
    "高血糖",
    "糖友",
    "糖耐量",
    "血糖仪",
    "口服降糖药",
    "GI",
)

# 来源域名白名单 -> 展示用来源名；只收录政府卫健部门、疾控、医学会、
# 公立医院及中央官方媒体，商业健康站、自媒体、问答和营销号一律不收录。
SOURCE_NAMES = {
    "nhc.gov.cn": "国家卫健委",
    "chinacdc.cn": "中国疾控中心",
    "nmpa.gov.cn": "国家药监局",
    "natcm.gov.cn": "国家中医药管理局",
    "gov.cn": "政府卫生健康部门",
    "cma.org.cn": "中华医学会",
    "cnsoc.org": "中国营养学会",
    "pumch.cn": "北京协和医院",
    "pumch.edu.cn": "北京协和医院",
    "jkb.com.cn": "健康报",
    "jksb.com.cn": "健康时报",
    "chinanews.com.cn": "中国新闻网",
    "people.com.cn": "人民网",
    "xinhuanet.com": "新华网",
    "news.cn": "新华网",
    "cctv.com": "央视网",
}

# 命中以下词的标题直接跳过（广告、招聘、行情等噪声）
BLOCKED_TITLE_WORDS = (
    "招聘",
    "股价",
    "涨停",
    "优惠券",
    "抽奖",
    "下载APP",
    "挂号",
    "直播预告",
)

# 固定东八区，避免 Windows 缺少 tzdata 时 zoneinfo 报错
_TZ_CST = timezone(timedelta(hours=8))

_refresh_lock: Optional[asyncio.Lock] = None


def _get_lock() -> asyncio.Lock:
    """惰性获取刷新互斥锁，避免并发请求同时抓取导致重复入库。"""
    global _refresh_lock
    if _refresh_lock is None:
        _refresh_lock = asyncio.Lock()
    return _refresh_lock


def _clean_text(value: Optional[str]) -> str:
    """去除 HTML 标签、反转义实体并压缩空白，得到纯文本摘要。"""
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_title(title: str) -> str:
    """生成标题去重键：忽略大小写、空白与标点差异。"""
    # 去掉空白与标点，统一大小写，避免“标题稍作改动”导致重复入库
    return re.sub(r"[\W_]+", "", (title or "").lower())


def _parse_pub_date(value: Optional[str], fallback: datetime) -> datetime:
    """解析 RSS 发布时间并转成东八区本地时间；缺失/异常/未来时间回退到 ``fallback``。"""
    text = (value or "").strip()
    if not text:
        return fallback
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return fallback
    if dt is None:
        return fallback
    if dt.tzinfo is not None:
        dt = dt.astimezone(_TZ_CST).replace(tzinfo=None)
    now = datetime.now()
    if dt.year < 2000 or dt > now + timedelta(days=1):
        return fallback
    return min(dt, now)


def _source_name(url: str) -> Optional[str]:
    """根据链接域名匹配白名单，返回展示用来源名；不在白名单返回 None。"""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return None
    for domain, name in SOURCE_NAMES.items():
        if host == domain or host.endswith("." + domain):
            return name
    return None


def _is_relevant(text: str) -> bool:
    """判断标题+摘要文本是否命中血糖/糖尿病相关关键词（忽略大小写）。"""
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in KEYWORDS)


def _categorize(text: str) -> str:
    """按标题/摘要关键词归类到现有科普分类。"""
    if any(
        word in text
        for word in (
            "饮食",
            "食谱",
            "主食",
            "水果",
            "蔬菜",
            "膳食",
            "营养",
            "升糖",
            "GI",
            "怎么吃",
            "吃什么",
            "能吃",
            "控糖餐",
        )
    ):
        return "饮食"
    if any(
        word in text
        for word in (
            "用药",
            "药物",
            "服药",
            "吃药",
            "停药",
            "胰岛素",
            "降糖药",
            "二甲双胍",
            "司美格鲁肽",
            "GLP-1",
            "治疗",
        )
    ):
        return "用药"
    if any(
        word in text
        for word in (
            "运动",
            "锻炼",
            "跑步",
            "快走",
            "散步",
            "太极",
            "健身",
            "瑜伽",
            "步数",
            "走路",
        )
    ):
        return "运动"
    if any(
        word in text
        for word in (
            "监测",
            "检测",
            "测量",
            "血糖仪",
            "空腹",
            "餐后",
            "糖化",
            "正常值",
            "血糖标准",
            "指标",
            "自测",
            "复查",
        )
    ):
        return "血糖监测"
    if any(
        word in text
        for word in (
            "低血糖",
            "急救",
            "酮症",
            "并发症",
            "足部",
            "护理",
            "老年",
            "睡眠",
            "情绪",
            "戒烟",
            "疫苗",
        )
    ):
        return "生活"
    return "血糖监测"


def _parse_rss_items(content: bytes, fallback_time: datetime) -> list[dict]:
    """解析 RSS XML，返回 title/link/summary/published_at 列表。"""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        logger.warning("RSS 解析失败: %s", exc)
        return []

    result: list[dict] = []
    for item in root.iter():
        if item.tag.split("}")[-1] != "item":
            continue
        fields: dict[str, str] = {}
        for child in item:
            tag = child.tag.split("}")[-1]
            if tag in ("title", "link", "description", "pubDate", "published", "updated"):
                fields[tag] = child.text or ""
        title = _clean_text(fields.get("title"))
        link = (fields.get("link") or "").strip()
        summary = _clean_text(fields.get("description"))
        if not title or not link:
            continue
        pub_date = (
            fields.get("pubDate")
            or fields.get("published")
            or fields.get("updated")
        )
        result.append(
            {
                "title": title,
                "link": link,
                "summary": summary,
                "published_at": _parse_pub_date(pub_date, fallback_time),
            }
        )
    return result


async def _fetch_rss(url: str) -> Optional[bytes]:
    """以浏览器 UA 抓取 RSS 原始字节；HTTP 错误由 ``raise_for_status`` 抛出。"""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
        ),
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    async with httpx.AsyncClient(
        timeout=settings.ARTICLE_REFRESH_TIMEOUT_SECONDS,
        follow_redirects=True,
        headers=headers,
    ) as client:
        response = await client.get(url)
    response.raise_for_status()
    return response.content


async def _fetch_bing(query: str, now: datetime) -> tuple[list[dict], bool]:
    """抓取并解析一个必应搜索 RSS 查询，返回（条目列表, 是否成功）。"""
    url = BING_RSS_URL.format(query=quote(query))
    try:
        content = await _fetch_rss(url)
    except Exception as exc:
        logger.warning("抓取必应 RSS 失败（%s）: %s", query, exc)
        return [], False
    return _parse_rss_items(content or b"", now), True


async def _fetch_chinanews(now: datetime) -> tuple[list[dict], bool]:
    """抓取中新网健康 RSS，并只保留最近 21 天的条目。"""
    try:
        content = await _fetch_rss(CHINANEWS_HEALTH_RSS)
    except Exception as exc:
        logger.warning("抓取中新网健康 RSS 失败: %s", exc)
        return [], False
    items = _parse_rss_items(content or b"", now)
    cutoff = now - timedelta(days=21)
    recent = [item for item in items if item["published_at"] >= cutoff]
    return recent, True


def _build_candidate(
    raw: dict, source_override: Optional[str] = None
) -> Optional[dict]:
    """把原始 RSS 条目清洗为可入库的文章字典。

    过滤条件：缺标题/链接、标题含广告招聘噪声、与血糖主题无关、来源不在白名单。
    通过后截断标题(150)/摘要(480)/标签(255)并按关键词归类。
    """
    title = (raw.get("title") or "").strip()
    summary = (raw.get("summary") or "").strip()
    link = (raw.get("link") or "").strip()
    if not title or not link:
        return None
    if any(word in title for word in BLOCKED_TITLE_WORDS):
        return None
    if not _is_relevant(f"{title} {summary}"):
        return None

    source_name = _source_name(link) or source_override
    if not source_name:
        # 不在白名单内的站点（百科、问答、小型营销站等）不收录
        return None

    title = title[:150]
    summary = summary[:480]
    category = _categorize(f"{title} {summary}")
    tags = f"血糖,网络科普,{source_name}"[:255]
    content = "\n\n".join(
        part
        for part in (
            summary,
            f"来源：{source_name}",
            f"原文链接：{link}",
            "温馨提示：本文由科普专区自动采集自公开网络资讯，仅供健康科普参考，具体诊疗请遵医嘱。",
        )
        if part
    )
    return {
        "title": title,
        "category": category,
        "summary": summary,
        "content": content,
        "author": source_name[:50],
        "tags": tags,
        "link": link,
        "published_at": raw.get("published_at") or datetime.now(),
        "source": source_name,
    }


async def _collect_candidates() -> tuple[list[dict], int, list[str]]:
    """并发抓取所有文章源，返回（候选文章、成功源数量、失败信息）。"""
    now = datetime.now()
    tasks = [_fetch_bing(query, now) for query in BING_QUERIES]
    tasks.append(_fetch_chinanews(now))
    results = await asyncio.gather(*tasks, return_exceptions=True)

    raws: list[dict] = []
    ok_sources = 0
    errors: list[str] = []
    for index, result in enumerate(results):
        if isinstance(result, Exception):
            errors.append(f"source-{index}: {result}")
            continue
        items, ok = result
        if ok:
            ok_sources += 1
        else:
            errors.append(f"source-{index}: fetch failed")
        raws.extend(items)

    candidates: list[dict] = []
    seen_titles: set[str] = set()
    seen_links: set[str] = set()
    for raw in raws:
        candidate = _build_candidate(raw)
        if candidate is None:
            continue
        title_key = _normalize_title(candidate["title"])
        link_key = candidate["link"].split("#", 1)[0]
        if not title_key or title_key in seen_titles or link_key in seen_links:
            continue
        seen_titles.add(title_key)
        seen_links.add(link_key)
        candidates.append(candidate)

    # 新的在前；同一时间按标题稳定排序，避免每次刷新顺序漂移
    candidates.sort(key=lambda item: (item["published_at"], item["title"]), reverse=True)
    return candidates, ok_sources, errors


async def audit_untrusted_articles() -> dict:
    """统计历史自动采集文章中来源不在新版权威白名单内的条目。

    历史推送文章全部保留、不再删除，只在返回结果中记录数量，方便后台核对。

    返回：
        dict：包含 removed（固定为 0）、retained（保留的历史非白名单文章数）
        与 titles（对应文章标题列表）的字典。
    """
    rows = await tangkang.fetch_all("SELECT id, title, content, tags FROM tk_article")
    legacy_titles = []
    for row in rows:
        content = str(row.get("content") or "")
        tags = str(row.get("tags") or "")
        is_auto = "原文链接：" in content or "网络科普" in tags
        if not is_auto:
            continue
        link_match = re.search(r"原文链接：(\S+)", content)
        link = link_match.group(1) if link_match else ""
        if link and _source_name(link):
            continue
        legacy_titles.append(str(row.get("title") or ""))
    return {"removed": 0, "retained": len(legacy_titles), "titles": legacy_titles}


async def refresh_articles() -> dict:
    """抓取并入库最新血糖相关科普文章（按标题去重）。

    历史推送文章全部保留；仅新增白名单内权威来源的文章。

    返回包含 added / skipped / scanned / removed / retained_history /
    fetched_sources / errors / items 的字典。
    """
    async with _get_lock():
        audit_result = await audit_untrusted_articles()
        candidates, ok_sources, errors = await _collect_candidates()
        if ok_sources == 0:
            return {
                "added": 0,
                "skipped": 0,
                "scanned": 0,
                "removed": 0,
                "retained_history": audit_result["retained"],
                "fetched_sources": 0,
                "errors": errors,
                "items": [],
            }

        existing_rows = await tangkang.fetch_all("SELECT title, content FROM tk_article")
        existing_titles = {
            _normalize_title(str(row.get("title") or "")) for row in existing_rows
        }
        # 同时按原文链接去重：同一篇文章标题被媒体改写时也不重复入库
        existing_links: set[str] = set()
        for row in existing_rows:
            for link in re.findall(r"原文链接：(\S+)", str(row.get("content") or "")):
                existing_links.add(link.split("#", 1)[0])

        added = 0
        skipped = 0
        added_items: list[dict] = []
        max_add = max(1, settings.ARTICLE_REFRESH_MAX_ADD)
        for candidate in candidates:
            title_key = _normalize_title(candidate["title"])
            link_key = candidate["link"].split("#", 1)[0]
            if not title_key or title_key in existing_titles or link_key in existing_links:
                skipped += 1
                continue
            if added >= max_add:
                break
            try:
                await tangkang.execute(
                    """
                    INSERT INTO tk_article
                        (title, category, cover_url, summary, content, author, tags, status, published_at)
                    VALUES (%s, %s, NULL, %s, %s, %s, %s, 1, %s)
                    """,
                    (
                        candidate["title"],
                        candidate["category"],
                        candidate["summary"],
                        candidate["content"],
                        candidate["author"],
                        candidate["tags"],
                        candidate["published_at"],
                    ),
                )
            except Exception:
                logger.exception("写入采集文章失败: %s", candidate["title"])
                continue
            existing_titles.add(title_key)
            existing_links.add(link_key)
            added += 1
            added_items.append(
                {
                    "title": candidate["title"],
                    "category": candidate["category"],
                    "source": candidate["source"],
                    "published_at": candidate["published_at"].strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                }
            )

        return {
            "added": added,
            "skipped": skipped,
            "scanned": len(candidates),
            "removed": 0,
            "retained_history": audit_result["retained"],
            "fetched_sources": ok_sources,
            "errors": errors,
            "items": added_items,
        }


def _auto_refresh_state_path() -> Path:
    """返回每日自动刷新状态文件的路径。

    状态文件放在 ``backend/data`` 下（该目录已在 .gitignore 中忽略），
    只记录本机上次尝试日期和最近一次结果，不随代码提交到 Git。
    """
    return BACKEND_DIR / "data" / "article_auto_refresh_state.json"


def _read_auto_refresh_state() -> dict:
    """读取自动刷新状态文件；文件不存在或内容损坏时返回空字典。"""
    path = _auto_refresh_state_path()
    try:
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        logger.warning("读取科普文章自动刷新状态失败，按未执行处理", exc_info=True)
        return {}


def _write_auto_refresh_state(state: dict) -> None:
    """把自动刷新状态以 UTF-8 JSON 写入本地状态文件，写入失败只记录日志。"""
    path = _auto_refresh_state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        logger.warning("写入科普文章自动刷新状态失败", exc_info=True)


def _read_docx_text(path: Path) -> str:
    """读取 docx 文档正文并返回纯文本。

    使用标准库 ``zipfile`` 解析 ``word/document.xml``，按段落拼接文本，
    不依赖 python-docx；文件缺失或解析失败时返回空字符串。
    """
    try:
        with zipfile.ZipFile(path) as archive:
            xml_content = archive.read("word/document.xml")
        root = ET.fromstring(xml_content)
        namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        paragraphs: list[str] = []
        for paragraph in root.findall(".//w:p", namespace):
            text = "".join(
                node.text or "" for node in paragraph.findall(".//w:t", namespace)
            ).strip()
            if len(text) >= 8:
                paragraphs.append(text)
        return "\n".join(paragraphs)
    except Exception:
        logger.warning("读取知识库文档失败: %s", path.name, exc_info=True)
        return ""


def _split_text_chunks(text: str, chunk_size: int = 2400) -> list[str]:
    """把长文档按段落切分为约 ``chunk_size`` 字的片段，便于每天轮换选段。"""
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if current and current_len + len(paragraph) > chunk_size:
            chunks.append("\n".join(current))
            current = []
            current_len = 0
        current.append(paragraph)
        current_len += len(paragraph)
    if current:
        chunks.append("\n".join(current))
    return chunks


def _select_daily_source_text(day_of_year: int) -> tuple[str, str]:
    """按日期轮换选择一份知识库指南及其中一段正文。

    返回 ``(资料标题, 片段文本)``；当天所有候选文档都不存在时返回空字符串对。
    """
    if not DAILY_SOURCE_DOCS:
        return "", ""
    start_index = day_of_year % len(DAILY_SOURCE_DOCS)
    for offset in range(len(DAILY_SOURCE_DOCS)):
        index = (start_index + offset) % len(DAILY_SOURCE_DOCS)
        filename, title = DAILY_SOURCE_DOCS[index]
        path = KNOWLEDGE_BASE_DIR / filename
        if not path.exists():
            continue
        chunks = _split_text_chunks(_read_docx_text(path))
        if not chunks:
            continue
        chunk_index = (day_of_year // len(DAILY_SOURCE_DOCS)) % len(chunks)
        return title, chunks[chunk_index]
    return "", ""


def _extract_json_object(text: str) -> dict:
    """从模型返回文本中提取 JSON 对象；解析失败返回空字典。"""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        data = json.loads(cleaned[start : end + 1])
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def generate_daily_article_from_knowledge(
    publish_date: Optional[datetime] = None,
) -> Optional[dict]:
    """从本地知识库指南片段整理生成一篇每日科普文章并入库。

    仅在外部权威源当天没有新增文章、且当天没有预排库存文章时作为兜底使用。
    模型只被要求改写给定资料片段，不补充原文没有的医学事实；生成结果会经过
    标题去重、分类白名单、长度与作者来源校验后再写入 ``tk_article``。

    参数：
        publish_date (Optional[datetime])：指定发布时间；传未来日期可用于提前
            生成库存文章，小程序列表只展示 ``published_at <= NOW()`` 的文章。
            省略时使用当前东八区时间。

    返回：
        成功时返回新增文章摘要字典；未配置模型、知识库缺失、模型输出
        不合规或写入失败时返回 ``None``。
    """
    if not settings.ARTICLE_AUTO_GENERATE_ENABLED:
        return None
    providers: list[tuple[str, str, str, int]] = []
    if settings.MIMO_API_KEY.strip() and settings.MIMO_BASE_URL.strip():
        providers.append(
            (
                "mimo",
                settings.MIMO_BASE_URL.strip(),
                settings.MIMO_API_KEY.strip(),
                1800,
            )
        )
    if settings.DEEPSEEK_API_KEY.strip() and settings.DEEPSEEK_BASE_URL.strip():
        providers.append(
            (
                "deepseek",
                settings.DEEPSEEK_BASE_URL.strip(),
                settings.DEEPSEEK_API_KEY.strip(),
                6000,
            )
        )
    if not providers:
        logger.warning("未配置可用的模型 API Key，跳过知识库每日文章整理")
        return None

    existing_rows = await tangkang.fetch_all("SELECT title FROM tk_article")
    existing_titles = {
        _normalize_title(str(row.get("title") or "")) for row in existing_rows
    }
    now = publish_date or datetime.now(_TZ_CST)
    day_of_year = now.timetuple().tm_yday
    source_title, excerpt = _select_daily_source_text(day_of_year)
    if not source_title or not excerpt:
        logger.warning("知识库中没有可用的每日文章资料")
        return None

    prompt = (
        "你是医疗健康科普编辑。只能依据下面提供的资料片段进行改写，"
        "不得补充片段中没有的医学事实、药物剂量、诊断结论或治疗建议。\n"
        f"资料标题：《{source_title}》\n"
        f"已有文章标题：{'、'.join(list(existing_titles)[:60])}\n"
        f"资料片段：\n{excerpt}\n\n"
        "请写一篇面向糖尿病患者的科普短文，并只返回一个 JSON 对象，字段如下：\n"
        '{"title":"不超过30字的标题","category":"从 血糖监测/饮食/运动/用药/急救/老年关怀/基础知识/并发症/预防 中选择一个","summary":"不超过80字的摘要","content":"250到400字的正文，分3到4段，只用中文，不加参考资料和提示语"}\n'
        "如果资料片段信息不足、与糖尿病无关或无法成文，请返回 {\"title\":\"\"}。"
    )
    data: dict = {}
    for provider_name, base_url, api_key, max_tokens in providers:
        model_name = (
            settings.MIMO_MODEL if provider_name == "mimo" else settings.DEEPSEEK_MODEL
        )
        endpoint = f"{base_url.rstrip('/')}/chat/completions"
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                response = await client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model_name,
                        "messages": [
                            {
                                "role": "system",
                                "content": "你只做资料改写，不编造医学事实，只输出合法的 JSON。",
                            },
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.3,
                        "max_tokens": max_tokens,
                        "response_format": {"type": "json_object"},
                    },
                )
                response.raise_for_status()
                payload = response.json()
            content_text = (
                payload.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            parsed = _extract_json_object(str(content_text))
            if parsed:
                data = parsed
                break
            logger.warning("模型 %s 返回的每日文章为空或不是合法 JSON", provider_name)
        except Exception:
            logger.exception("模型 %s 生成每日文章失败", provider_name)
            continue

    title = str(data.get("title") or "").strip()[:150]
    summary = str(data.get("summary") or "").strip()[:500]
    body = str(data.get("content") or "").strip()
    category = str(data.get("category") or "").strip()
    if not title or len(body) < 100:
        logger.warning("模型生成的每日文章不符合要求，已跳过")
        return None
    if _normalize_title(title) in existing_titles:
        logger.info("模型生成的每日文章标题已存在，已跳过: %s", title)
        return None
    if category not in DAILY_ARTICLE_CATEGORIES:
        category = "基础知识"
    if not summary:
        summary = body[:120]

    author = f"糖康智护科普组（据《{source_title}》整理）"[:50]
    tags = f"血糖,知识库整理,{category}"[:255]
    content = (
        f"{body}\n\n参考资料：《{source_title}》\n"
        "温馨提示：本文由糖康智护知识库整理，仅供健康科普参考，具体诊疗请遵医嘱。"
    )
    published_at = now.strftime("%Y-%m-%d %H:%M:%S")
    try:
        await tangkang.execute(
            """
            INSERT INTO tk_article
                (title, category, cover_url, summary, content, author, tags, status, published_at)
            VALUES (%s, %s, NULL, %s, %s, %s, %s, 1, %s)
            """,
            (title, category, summary, content, author, tags, published_at),
        )
    except Exception:
        logger.exception("写入每日整理文章失败: %s", title)
        return None

    return {
        "title": title,
        "category": category,
        "source": source_title,
        "published_at": published_at,
        "generated": True,
    }


async def _has_scheduled_article_on(day: datetime) -> bool:
    """判断指定日期是否已有已发布的库存/外部文章（用于避免当天重复生成）。

    参数：
        day (datetime)：要检查的日期（只取年月日，按东八区自然日计算）。

    返回：
        bool：当天 00:00 到次日 00:00 之间存在 ``status=1`` 文章时返回 ``True``。
    """
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_article "
        "WHERE status=1 AND published_at >= %s AND published_at < %s",
        (start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S")),
    )
    return bool(row and int(row.get("total") or 0) > 0)


async def run_daily_article_refresh_if_due() -> Optional[dict]:
    """每天在设定时间之后自动执行一次科普文章刷新。

    判断逻辑：
    1. 使用东八区时间，未到 ``ARTICLE_AUTO_REFRESH_HOUR`` 时直接跳过；
    2. 读取本地状态文件，若当天已经尝试过则不再重复执行；
    3. 未执行时先调用 ``refresh_articles()`` 抓取权威外部源；
    4. 若外部源当天新增 0 篇，则调用 ``generate_daily_article_from_knowledge()``
       从本地知识库指南整理一篇，尽量保证每天都有新内容；
    5. 无论成功或异常都会记录当天尝试日期，避免上游故障时短时间内
       反复请求外部来源。

    返回：
        本次刷新结果字典；当天不需要执行时返回 ``None``。
    """
    now = datetime.now(_TZ_CST)
    today = now.strftime("%Y-%m-%d")
    target_hour = min(23, max(0, int(settings.ARTICLE_AUTO_REFRESH_HOUR)))
    if now.hour < target_hour:
        return None

    state = _read_auto_refresh_state()
    if str(state.get("last_attempt_date") or "") == today:
        return None

    try:
        result = await refresh_articles()
        if int(result.get("added", 0)) == 0 and not await _has_scheduled_article_on(now):
            generated = await generate_daily_article_from_knowledge()
            if generated:
                result["added"] = int(result.get("added", 0)) + 1
                result["generated"] = 1
                result_items = list(result.get("items") or [])
                result_items.append(generated)
                result["items"] = result_items
    except Exception as exc:
        _write_auto_refresh_state(
            {
                "last_attempt_date": today,
                "last_success_date": state.get("last_success_date"),
                "last_status": "failed",
                "last_error": str(exc)[:500],
                "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        raise

    _write_auto_refresh_state(
        {
            "last_attempt_date": today,
            "last_success_date": today,
            "last_status": "success",
            "last_result": {
                "added": int(result.get("added", 0)),
                "generated": int(result.get("generated", 0)),
                "scanned": int(result.get("scanned", 0)),
                "fetched_sources": int(result.get("fetched_sources", 0)),
                "retained_history": int(result.get("retained_history", 0)),
            },
            "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    return result
