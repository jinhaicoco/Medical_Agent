"""通用、幂等的血糖 CSV 导入。"""

import csv
import hashlib
import io
import math
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import AsyncSessionLocal, BloodGlucoseRecord
from app.db.repositories.common import normalize_measure_period


MAX_IMPORT_ROWS = 5000
VALID_PERIODS = {"空腹", "餐前", "餐后2h", "睡前", "随机"}

HEADER_ALIASES = {
    "record_time": {
        "record_time", "timestamp", "datetime", "date_time", "测量时间", "记录时间",
    },
    "date": {"date", "日期", "测量日期"},
    "time": {"time", "时间", "时间点", "测量时间点"},
    "glucose_value": {
        "glucose_value", "glucose", "value", "血糖", "血糖值",
        "血糖值(mmol/l)", "血糖值（mmol/l）", "mmol/l",
    },
    "measure_period": {
        "measure_period", "period", "measurement_period", "时段", "测量时段", "测量类型",
    },
    "source_record_id": {"source_record_id", "record_id", "reading_id", "id", "记录id", "记录编号"},
}


class GlucoseImportError(ValueError):
    """GlucoseImportError 业务异常类：血糖导入错误异常类。"""
    pass


def _decode_csv(content: bytes) -> str:
    """解码CSV。

    参数：
        content (bytes)：正文内容。

    返回：
        str：`decode` 的返回结果。

    异常：
        GlucoseImportError：CSV 文件为空。
        GlucoseImportError：CSV 编码不支持，请保存为 UTF-8 或 GB18030。
    """
    if not content:
        raise GlucoseImportError("CSV 文件为空")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise GlucoseImportError("CSV 编码不支持，请保存为 UTF-8 或 GB18030")


def _parse_datetime(value: str) -> datetime:
    """解析日期时间。

    参数：
        value (str)：字段值。

    返回：
        datetime：变量 parsed 的值。

    异常：
        ValueError：记录时间不能为空。
        ValueError：时间格式无效，请使用 YYYY-MM-DD HH:MM。
        ValueError：记录时间不能晚于当前时间。
    """
    raw = value.strip()
    if not raw:
        raise ValueError("记录时间不能为空")
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
    )
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        parsed = None
        for fmt in formats:
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        raise ValueError("时间格式无效，请使用 YYYY-MM-DD HH:MM")
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    if parsed > datetime.now():
        raise ValueError("记录时间不能晚于当前时间")
    return parsed


def _normalized_headers(fieldnames: Optional[list[str]]) -> dict[str, str]:
    """规范化请求头。

    参数：
        fieldnames (Optional[list[str]])：参数 fieldnames。

    返回：
        dict[str, str]：变量 normalized 的值。

    异常：
        GlucoseImportError：CSV 缺少表头。
        GlucoseImportError：缺少记录时间列；需要 record_time 或 date+time。
        GlucoseImportError：缺少 glucose_value（mmol/L）列。
        GlucoseImportError：缺少 measure_period 列。
    """
    if not fieldnames:
        raise GlucoseImportError("CSV 缺少表头")
    normalized = {}
    for header in fieldnames:
        clean = (header or "").strip().lower().replace("\ufeff", "")
        for field, aliases in HEADER_ALIASES.items():
            if clean in aliases:
                normalized[field] = header
                break
    if "record_time" not in normalized and not {"date", "time"}.issubset(normalized):
        raise GlucoseImportError("缺少记录时间列；需要 record_time 或 date+time")
    if "glucose_value" not in normalized:
        raise GlucoseImportError("缺少 glucose_value（mmol/L）列")
    if "measure_period" not in normalized:
        raise GlucoseImportError("缺少 measure_period 列")
    return normalized


def parse_glucose_csv(content: bytes, source: str) -> tuple[list[dict], int]:
    """解析血糖CSV。

    参数：
        content (bytes)：正文内容。
        source (str)：来源。

    返回：
        tuple[list[dict], int]：解析血糖CSV的结果。

    异常：
        GlucoseImportError。
        ValueError：血糖值必须在0.1-33.3 mmol/L之间。
        ValueError：测量时段无效，可选：空腹、餐前、餐后2h、睡前、随机。
        ValueError：source_record_id 最长64个字符。
        GlucoseImportError：CSV 中没有数据行。
    """
    text = _decode_csv(content)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = _normalized_headers(reader.fieldnames)
    parsed_rows: list[dict] = []
    seen_ids: set[str] = set()
    errors: list[str] = []
    total_rows = 0

    for row_number, row in enumerate(reader, start=2):
        if None in row:
            errors.append(f"第{row_number}行：列数与 CSV 表头不一致")
            continue
        if not row or not any((value or "").strip() for value in row.values()):
            continue
        total_rows += 1
        if total_rows > MAX_IMPORT_ROWS:
            raise GlucoseImportError(f"单次最多导入{MAX_IMPORT_ROWS}条血糖记录")
        try:
            if "record_time" in headers:
                timestamp = _parse_datetime(row.get(headers["record_time"]) or "")
            else:
                timestamp = _parse_datetime(
                    f"{row.get(headers['date'], '')} {row.get(headers['time'], '')}"
                )
            raw_value = (row.get(headers["glucose_value"]) or "").strip().replace(",", ".")
            glucose_value = float(raw_value)
            if not math.isfinite(glucose_value) or not 0.1 <= glucose_value <= 33.3:
                raise ValueError("血糖值必须在0.1-33.3 mmol/L之间")
            period_raw = (row.get(headers["measure_period"]) or "").strip()
            period = normalize_measure_period(period_raw)
            if period not in VALID_PERIODS:
                raise ValueError("测量时段无效，可选：空腹、餐前、餐后2h、睡前、随机")
            external_id = (
                (row.get(headers["source_record_id"]) or "").strip()
                if "source_record_id" in headers
                else ""
            )
            canonical = f"{timestamp.isoformat()}|{glucose_value:.4f}|{period}"
            source_record_id = external_id or hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if len(source_record_id) > 64:
                raise ValueError("source_record_id 最长64个字符")
            if source_record_id in seen_ids:
                continue
            seen_ids.add(source_record_id)
            parsed_rows.append(
                {
                    "record_time": timestamp,
                    "glucose_value": glucose_value,
                    "measure_period": period,
                    "source": source,
                    "source_record_id": source_record_id,
                }
            )
        except (ValueError, TypeError) as exc:
            errors.append(f"第{row_number}行：{str(exc)[:120]}")
            if len(errors) >= 20:
                break

    if errors:
        suffix = "（仅列出前20条）" if len(errors) >= 20 else ""
        raise GlucoseImportError("；".join(errors) + suffix)
    if total_rows == 0:
        raise GlucoseImportError("CSV 中没有数据行")
    return parsed_rows, total_rows


async def import_glucose_csv(username: str, content: bytes, source: str) -> dict:
    """导入血糖CSV。

    参数：
        username (str)：用户名。
        content (bytes)：正文内容。
        source (str)：来源。

    返回：
        dict：包含 source、rows_in_file、imported、duplicates、message 字段的字典。

    异常：
        GlucoseImportError：导入时检测到并发重复记录，请重新上传文件。
    """
    rows, total_rows = parse_glucose_csv(content, source)
    source_ids = [row["source_record_id"] for row in rows]
    async with AsyncSessionLocal() as session:
        existing = set()
        if source_ids:
            existing = set(
                (
                    await session.execute(
                        select(BloodGlucoseRecord.source_record_id).where(
                            BloodGlucoseRecord.username == username,
                            BloodGlucoseRecord.source == source,
                            BloodGlucoseRecord.source_record_id.in_(source_ids),
                        )
                    )
                ).scalars().all()
            )
        new_rows = [row for row in rows if row["source_record_id"] not in existing]
        session.add_all(
            [BloodGlucoseRecord(username=username, **row) for row in new_rows]
        )
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            raise GlucoseImportError("导入时检测到并发重复记录，请重新上传文件") from exc
    return {
        "source": source,
        "rows_in_file": total_rows,
        "imported": len(new_rows),
        "duplicates": total_rows - len(new_rows),
        "message": "重复记录已跳过，重复执行导入不会重复写入",
    }
