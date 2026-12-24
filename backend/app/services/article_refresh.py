"""科普文章自动抓取与更新服务。

直接从国内权威卫生健康机构及官方媒体网站（中国疾病预防控制中心、健康报、
人民网健康等）抓取公开的糖尿病/血糖科普文章正文，清洗排版后写入
``tk_article`` 表，供小程序「科普专区」展示。

抓取策略：
1. 从来源网站的科普栏目列表页、首页发现与血糖/糖尿病相关的新文章链接；
2. 同时保留一批已核实的权威文章地址作为种子，保证首次入库即有真实内容；
3. 逐篇抓取详情页 HTML，按站点结构提取标题、发布时间、正文段落和来源；
4. 按标题与原文链接双重去重，历史文章只增不删。

不依赖 RSS 摘要，也不使用本地知识库改写生成内容；所有入库文章正文均来自
来源网站公开页面，并在文末保留原文链接与版权说明。
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config.config import BACKEND_DIR, settings
from app.db import tangkang


logger = logging.getLogger(__name__)

# 中国疾控中心科普栏目列表页：每天检查一次，发现新的糖尿病/血糖科普文章
CHINACDC_LIST_URLS = (
    "https://www.chinacdc.cn/jkkp/yyjk/jbyy/",
    "https://www.chinacdc.cn/jkkp/mxfcrb/fpdx/",
)

# 健康报：首页用于发现新文章，种子地址为已核实的糖尿病相关权威报道/科普
JKB_LIST_URLS = ("https://www.jkb.com.cn/",)
JKB_SEED_URLS = (
    "https://www.jkb.com.cn/technology/2026/1209/516110.html",
    "https://www.jkb.com.cn/industryNews/2026/1116/515494.html",
    "https://www.jkb.com.cn/depth/2026/1126/515788.html",
    "https://jkb.com.cn/science/2026/0810/512997.html",
)

# 人民网健康：首页用于发现新文章，种子地址为已核实的糖尿病相关科普/服务信息
PEOPLE_LIST_URLS = ("http://health.people.com.cn/",)
PEOPLE_SEED_URLS = (
    "http://health.people.com.cn/n1/2026/0112/c14739-40643389.html",
    "http://health.people.com.cn/n1/2025/1114/c14739-40604191.html",
    "http://health.people.com.cn/n1/2025/1206/c14739-40618686.html",
    "http://health.people.com.cn/n1/2025/1115/c14739-40604377.html",
    "http://health.people.com.cn/n1/2023/0519/c14739-32689753.html",
)

# 与血糖、糖尿病相关的关键词；标题或正文至少命中一个才会收录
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
    "people.com.cn": "人民网健康",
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

# 正文抽取时需要剔除的页面噪声段落
BOILERPLATE_PARTS = (
    "责任编辑",
    "责编：",
    "点击播报本文",
    "分享到：",
    "扫一扫",
    "字体：",
    "打印本页",
    "关闭窗口",
    "相关阅读",
    "上一篇",
    "下一篇",
    "（本报记者",
    "(本报记者",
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
    """去除 HTML 标签、反转义实体并压缩空白，得到纯文本。"""
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    text = html.unescape(text)
    text = text.replace("\xa0", " ").replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_title(title: str) -> str:
    """生成标题去重键：忽略大小写、空白与标点差异。"""
    return re.sub(r"[\W_]+", "", (title or "").lower())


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
    """判断标题/正文文本是否命中血糖或糖尿病相关关键词（忽略大小写）。"""
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in KEYWORDS)


def _categorize(text: str) -> str:
    """按标题/正文关键词归类到现有科普分类。"""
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
            "食养",
            "升糖",
            "GI",
            "怎么吃",
            "吃什么",
            "能吃",
            "控糖餐",
            "补水",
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
            "新药",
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
            "活动",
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
            "筛查",
            "诊断",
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
            "糖尿病足",
            "眼底",
            "视网膜",
            "肾病",
            "护理",
            "老年",
            "睡眠",
            "情绪",
            "戒烟",
            "疫苗",
            "体重",
        )
    ):
        return "生活"
    if any(word in text for word in ("预防", "高危人群", "早发现", "早行动")):
        return "预防"
    return "基础知识"


def _parse_datetime_text(value: Optional[str], fallback: Optional[datetime] = None) -> datetime:
    """从常见中文/数字日期文本中解析发布时间（东八区、无时区 info）。

    依次尝试 ``YYYY-MM-DD HH:MM:SS``、``YYYY-MM-DD``、``YYYY年M月D日 HH:MM``；
    缺失、异常或未来时间回退到 ``fallback``，未提供 fallback 时使用当前时间。
    """
    text = (value or "").strip()
    fallback = fallback or datetime.now()
    patterns = (
        (r"(20\d{2})-(\d{1,2})-(\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?", "dash"),
        (r"(20\d{2})/(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?", "dash"),
        (r"(20\d{2})年(\d{1,2})月(\d{1,2})日\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", "cn"),
        (r"(20\d{2})-(\d{1,2})-(\d{1,2})", "dash"),
        (r"(20\d{2})年(\d{1,2})月(\d{1,2})日", "cn"),
    )
    for pattern, _kind in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        groups = list(match.groups())
        year, month, day = int(groups[0]), int(groups[1]), int(groups[2])
        hour = int(groups[3]) if len(groups) > 3 and groups[3] is not None else 8
        minute = int(groups[4]) if len(groups) > 4 and groups[4] is not None else 0
        second = int(groups[5]) if len(groups) > 5 and groups[5] is not None else 0
        try:
            dt = datetime(year, month, day, hour, minute, second)
        except ValueError:
            continue
        now = datetime.now()
        if dt.year < 2000 or dt > now + timedelta(days=1):
            return min(fallback, now)
        return min(dt, now)
    return min(fallback, now)


def _parse_pub_date(value: Optional[str], fallback: datetime) -> datetime:
    """解析 RSS 等来源的日期字符串并转成东八区本地时间。

    兼容 RFC2822（RSS pubDate）与常见中文日期；解析失败时返回 ``fallback``。
    """
    text = (value or "").strip()
    if not text:
        return fallback
    parsed = _parse_datetime_text(text, fallback=fallback) if re.search(r"20\d{2}[-年/]", text) else fallback
    if parsed != fallback or re.search(r"20\d{2}[-年/]\d{1,2}[-月/]", text):
        return parsed
    from email.utils import parsedate_to_datetime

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


def _build_candidate(
    raw: dict, source_override: Optional[str] = None
) -> Optional[dict]:
    """把原始条目清洗为可入库的文章字典（兼容旧版 RSS 采集与单元测试）。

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


def _decode_html(response: httpx.Response) -> str:
    """按响应头/meta 声明的编码解码 HTML 字节，失败时回退 UTF-8/GB18030。

    参数：
        response (httpx.Response)：已经完成请求的响应对象。

    返回：
        str：解码后的 HTML 文本；无法可靠解码时返回空字符串。
    """
    content = response.content or b""
    if not content:
        return ""
    match = re.search(rb"charset=['\"]?\s*([\w-]+)", content[:4096], re.I)
    encodings: list[str] = []
    if match:
        encodings.append(match.group(1).decode("ascii", errors="ignore"))
    if response.charset_encoding:
        encodings.append(response.charset_encoding)
    encodings.extend(["utf-8", "gb18030"])
    for encoding in dict.fromkeys(encodings):
        try:
            text = content.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
        if text.count("\ufffd") <= 10:
            return text
    return content.decode("utf-8", errors="ignore")


def _extract_paragraphs(container) -> list[str]:
    """从正文容器中提取干净段落列表。

    优先读取 ``p``/``h1``-``h5``/``li`` 等块级节点；若页面只用 ``<br>`` 分段，
    则按换行拆分文本。自动剔除脚本、分享栏、责任编辑和重复段落。

    参数：
        container (bs4.Tag)：正文所在的 DOM 容器。

    返回：
        list[str]：按原文顺序排列的正文段落，最多 80 段。
    """
    if container is None:
        return []
    for selector in ("script", "style", "noscript", "iframe", "form", ".editor", ".share"):
        for node in container.select(selector):
            node.decompose()

    blocks = container.find_all(["p", "h1", "h2", "h3", "h4", "h5", "li"])
    if blocks:
        raw_lines = [block.get_text(" ", strip=True) for block in blocks]
    else:
        raw_lines = container.get_text("\n").split("\n")

    paragraphs: list[str] = []
    seen: set[str] = set()
    for raw in raw_lines:
        line = _clean_text(raw)
        if len(line) < 4:
            continue
        if any(part in line for part in BOILERPLATE_PARTS):
            continue
        key = re.sub(r"[\W_]+", "", line)
        if not key or key in seen:
            continue
        seen.add(key)
        paragraphs.append(line)
        if len(paragraphs) >= 80:
            break
    return paragraphs


def _build_summary(paragraphs: list[str], max_length: int = 140) -> str:
    """从正文前几段中截取一段适合列表/详情页展示的摘要。"""
    for paragraph in paragraphs[:3]:
        if len(paragraph) >= 30:
            text = paragraph.strip()
            return text[:max_length] + ("…" if len(text) > max_length else "")
    joined = " ".join(paragraphs[:2]).strip()
    return joined[:max_length] + ("…" if len(joined) > max_length else "")


def _extract_key_points(paragraphs: list[str], max_points: int = 3) -> list[str]:
    """从正文中提取 2～3 条可操作的健康要点，供详情页「记住这几个要点」展示。

    优先选择含“建议/应/要/注意/避免/及时”等建议语气且长度适中的句子；
    去除逗号等分隔符，避免前端按标点拆分成碎片。
    """
    cues = ("建议", "应", "要", "注意", "避免", "不要", "及时", "坚持", "需要", "警惕", "如果", "可以")
    points: list[str] = []
    seen: set[str] = set()
    for paragraph in paragraphs[1:] or paragraphs:
        for sentence in re.split(r"[。！？!?；;]", paragraph):
            sentence = _clean_text(sentence)
            if len(sentence) < 10 or len(sentence) > 70:
                continue
            if re.match(r"^[一二三四五六七八九十0-9]+[、.．\s]", sentence):
                continue
            if not any(cue in sentence for cue in cues):
                continue
            point = re.sub(r"[,，、]", " ", sentence)
            point = re.sub(r"\s+", " ", point).strip(" ：:")[:36]
            key = re.sub(r"[\W_]+", "", point)
            if len(point) < 8 or not key or key in seen:
                continue
            seen.add(key)
            points.append(point)
            if len(points) >= max_points:
                return points
    if not points:
        for paragraph in paragraphs[1:4]:
            point = re.sub(r"[,，、]", " ", paragraph)[:30]
            key = re.sub(r"[\W_]+", "", point)
            if len(point) >= 8 and key and key not in seen:
                seen.add(key)
                points.append(point)
            if len(points) >= max_points:
                break
    return points


def _parse_article_page(url: str, html_text: str) -> Optional[dict]:
    """解析单篇权威网站文章详情页，返回可入库的候选文章字典。

    支持中国疾控中心、健康报、人民网健康三种页面结构，并提供通用兜底选择器。
    若页面缺少标题、正文不足 120 字、非血糖/糖尿病主题或来源不在白名单，
    返回 ``None``。

    参数：
        url (str)：文章详情页地址。
        html_text (str)：已解码的详情页 HTML。

    返回：
        Optional[dict]：包含 title/category/summary/content/author/tags/link/
        published_at/source 的候选字典；不符合收录条件时返回 None。
    """
    source_name = _source_name(url)
    if not source_name:
        return None
    soup = BeautifulSoup(html_text or "", "lxml")
    host = (urlparse(url).hostname or "").lower()
    title = ""
    date_text = ""
    paragraphs: list[str] = []
    page_source = source_name

    if host.endswith("chinacdc.cn"):
        left = soup.select_one(".containerBox .left")
        if left:
            h5 = left.find("h5")
            title = _clean_text(h5.get_text(" ", strip=True)) if h5 else ""
            xq = left.select_one(".xqCon")
            date_text = _clean_text(xq.get_text(" ", strip=True)) if xq else ""
            paragraphs = _extract_paragraphs(left.select_one("#articleCon") or left.select_one(".content"))
    elif host.endswith("jkb.com.cn"):
        info_node = soup.select_one("#ttde_info")
        if info_node:
            try:
                info = json.loads(info_node.get_text(strip=True))
                title = _clean_text(str(info.get("title") or ""))
                date_text = _clean_text(str(info.get("crtime") or ""))
            except Exception:
                logger.debug("解析健康报文章元信息失败: %s", url, exc_info=True)
        paragraphs = _extract_paragraphs(soup.select_one("#ttde_con"))
    elif host.endswith("people.com.cn"):
        article_node = soup.select_one(".articleCont") or soup
        title_node = soup.select_one(".articleCont .title") or article_node.find("h2")
        if title_node:
            raw_title = title_node.get_text("\n", strip=True).split("\n")[0]
            title = _clean_text(raw_title)
        meta_node = soup.select_one(".articleCont .artOri")
        meta_text = _clean_text(meta_node.get_text(" ", strip=True)) if meta_node else ""
        date_text = meta_text
        source_match = re.search(r"来源[：:]\s*([^\s]+)", meta_text)
        if source_match:
            page_source = source_match.group(1)[:30]
        paragraphs = _extract_paragraphs(soup.select_one(".articleCont .artDet"))

    if not paragraphs:
        generic = (
            soup.select_one("article")
            or soup.select_one(".TRS_Editor")
            or soup.select_one(".content")
            or soup.select_one("#content")
        )
        paragraphs = _extract_paragraphs(generic)
    if not title:
        heading = soup.find("h1") or soup.find("h2")
        title = _clean_text(heading.get_text(" ", strip=True)) if heading else ""
        if title and " - " in title:
            title = title.split(" - ", 1)[0]
    if not title:
        og = soup.find("meta", attrs={"property": "og:title"})
        title = _clean_text(og.get("content") if og else "")
    if not date_text:
        date_match = re.search(r"20\d{2}[-年/]\d{1,2}[-月/]\d{1,2}日?", soup.get_text(" ", strip=True))
        date_text = date_match.group(0) if date_match else ""

    # 去掉标题里常见的站点尾巴
    title = re.sub(r"(?:[-－—|｜].*(?:健康报|人民网|中国疾病预防控制中心).*)$", "", title).strip()
    title = title[:150]
    body_text = "\n".join(paragraphs).strip()
    if not title or len(body_text) < 120:
        return None
    if any(word in title for word in BLOCKED_TITLE_WORDS):
        return None
    if not _is_relevant(f"{title} {body_text[:2000]}"):
        return None

    published_at = _parse_datetime_text(date_text)
    summary = _build_summary(paragraphs)
    key_points = _extract_key_points(paragraphs)
    # 优先按标题归类，标题无法判断时再看摘要，避免正文里的通用词把分类带偏
    category = _categorize(title)
    if category == "基础知识":
        category = _categorize(summary)
    display_source = page_source if page_source and page_source != source_name else source_name
    if len(display_source) > 20:
        display_source = source_name

    content_lines = list(paragraphs[:60])
    content_lines.append(f"来源：{display_source}")
    content_lines.append(f"原文链接：{url}")
    content_lines.append(
        f"温馨提示：本文自动采集自{display_source}公开文章，版权归原作者及原发布平台所有；"
        "内容仅供健康科普参考，具体诊疗请遵医嘱。"
    )
    content = "\n".join(content_lines)[:12000]
    tags = ",".join(key_points[:3]) if key_points else f"血糖,{category},{source_name}"
    return {
        "title": title,
        "category": category,
        "summary": summary[:500],
        "content": content,
        "author": display_source[:50],
        "tags": tags[:255],
        "link": url,
        "published_at": published_at,
        "source": source_name,
        "paragraph_count": len(paragraphs),
    }


def _is_article_link(url: str, source: str) -> bool:
    """判断链接是否像来源网站的详情页文章地址（排除栏目首页与文件下载）。"""
    lower = url.lower()
    if not lower.startswith(("http://", "https://")):
        return False
    if any(ext in lower for ext in (".pdf", ".jpg", ".png", ".zip", ".doc")):
        return False
    host = (urlparse(url).hostname or "").lower()
    if source == "chinacdc":
        return host.endswith("chinacdc.cn") and bool(re.search(r"/t\d{8}_\d+\.html?$", lower))
    if source == "jkb":
        return host.endswith("jkb.com.cn") and bool(re.search(r"/20\d{2}/\d{4}/\d+\.html?$", lower))
    if source == "people":
        return host.endswith("people.com.cn") and bool(re.search(r"/n1/20\d{2}/\d{4}/c\d+-\d+\.html?$", lower))
    return False


async def _discover_article_links(client: httpx.AsyncClient) -> list[str]:
    """访问来源栏目列表页/首页，发现标题命中关键词的文章详情页链接。

    参数：
        client (httpx.AsyncClient)：复用的异步 HTTP 客户端。

    返回：
        list[str]：去重后的候选文章详情页 URL 列表（含固定种子地址）。
    """
    discovered: list[str] = []

    async def scan_list(url: str, source: str) -> None:
        try:
            response = await client.get(url)
            response.raise_for_status()
            soup = BeautifulSoup(_decode_html(response), "lxml")
            for anchor in soup.find_all("a", href=True):
                text = _clean_text(anchor.get_text(" ", strip=True))
                if not text or not _is_relevant(text):
                    continue
                link = urljoin(url, anchor["href"].strip())
                link = link.split("#", 1)[0]
                if _is_article_link(link, source):
                    discovered.append(link)
        except Exception as exc:
            logger.warning("扫描栏目列表失败（%s）: %s", url, exc)

    tasks: list = []
    for url in CHINACDC_LIST_URLS:
        tasks.append(scan_list(url, "chinacdc"))
    for url in JKB_LIST_URLS:
        tasks.append(scan_list(url, "jkb"))
    for url in PEOPLE_LIST_URLS:
        tasks.append(scan_list(url, "people"))
    await asyncio.gather(*tasks, return_exceptions=True)

    # 固定种子放在最前面，保证首次运行即使列表页改版也能抓取到已核实的文章
    seeds = list(JKB_SEED_URLS) + list(PEOPLE_SEED_URLS)
    # 补充疾控栏目中已核实但可能因翻页/改版漏掉的常见文章
    seeds.extend(
        [
            "https://www.chinacdc.cn/jkkp/yyjk/jbyy/202611/t20261120_1843114.html",
            "https://www.chinacdc.cn/jkkp/mxfcrb/fpdx/202612/t20261202_1843319.html",
            "https://www.chinacdc.cn/jkkp/mxfcrb/fpdx/202601/t20260119_314732.html",
        ]
    )
    ordered: list[str] = []
    seen: set[str] = set()
    for link in seeds + discovered:
        key = link.split("#", 1)[0]
        if key not in seen:
            seen.add(key)
            ordered.append(key)
    return ordered


async def _fetch_and_parse(
    client: httpx.AsyncClient, url: str, semaphore: asyncio.Semaphore
) -> tuple[Optional[dict], Optional[str]]:
    """抓取并解析一篇文章详情页，返回（候选文章, 错误信息）。"""
    async with semaphore:
        try:
            response = await client.get(url)
            response.raise_for_status()
            html_text = _decode_html(response)
            candidate = _parse_article_page(url, html_text)
            if candidate is None:
                return None, None
            return candidate, None
        except Exception as exc:
            logger.warning("抓取文章详情失败（%s）: %s", url, exc)
            return None, f"{url}: {exc}"


async def _collect_candidates() -> tuple[list[dict], int, list[str]]:
    """发现并抓取所有权威来源文章，返回（候选文章、成功抓取页数、错误信息）。

    并发抓取详情页，按标题和原文链接去重，并按发布时间从新到旧排序。

    返回：
        tuple[list[dict], int, list[str]]：候选文章列表、成功解析的页面数量、
        失败信息列表。
    """
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    timeout = max(10, int(settings.ARTICLE_REFRESH_TIMEOUT_SECONDS))
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers=headers,
        verify=False,
    ) as client:
        links = await _discover_article_links(client)
        semaphore = asyncio.Semaphore(5)
        results = await asyncio.gather(
            *[_fetch_and_parse(client, link, semaphore) for link in links]
        )

    candidates: list[dict] = []
    errors: list[str] = []
    ok_pages = 0
    seen_titles: set[str] = set()
    seen_links: set[str] = set()
    for candidate, error in results:
        if error:
            errors.append(error)
            continue
        if candidate is None:
            continue
        ok_pages += 1
        title_key = _normalize_title(candidate["title"])
        link_key = candidate["link"].split("#", 1)[0]
        if not title_key or title_key in seen_titles or link_key in seen_links:
            continue
        seen_titles.add(title_key)
        seen_links.add(link_key)
        candidates.append(candidate)

    candidates.sort(key=lambda item: (item["published_at"], item["title"]), reverse=True)
    return candidates, ok_pages, errors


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
    """抓取并入库最新血糖相关科普文章（按标题和原文链接双重去重）。

    历史推送文章全部保留；本次抓取到的新文章正文全部来自权威网站公开页面，
    按原始发布时间倒序入库，供科普专区列表展示。

    返回：
        dict：包含 added / skipped / scanned / removed / retained_history /
        fetched_sources / errors / items 的刷新结果。
    """
    async with _get_lock():
        audit_result = await audit_untrusted_articles()
        candidates, ok_pages, errors = await _collect_candidates()
        if ok_pages == 0:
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
        max_add = max(20, int(settings.ARTICLE_REFRESH_MAX_ADD))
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
                        candidate["published_at"].strftime("%Y-%m-%d %H:%M:%S"),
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
                    "author": candidate["author"],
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
            "fetched_sources": ok_pages,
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


async def run_daily_article_refresh_if_due() -> Optional[dict]:
    """每天在设定时间之后自动执行一次权威网站科普文章抓取。

    判断逻辑：
    1. 使用东八区时间，未到 ``ARTICLE_AUTO_REFRESH_HOUR`` 时直接跳过；
    2. 读取本地状态文件，若当天已经尝试过则不再重复执行；
    3. 未执行时调用 ``refresh_articles()`` 抓取权威网站公开文章；
    4. 无论成功或异常都会记录当天尝试日期，避免上游故障时短时间内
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
                "scanned": int(result.get("scanned", 0)),
                "fetched_sources": int(result.get("fetched_sources", 0)),
                "retained_history": int(result.get("retained_history", 0)),
            },
            "updated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    return result