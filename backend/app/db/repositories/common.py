from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, select


@dataclass(frozen=True)
class PageResult:
    items: list
    total: int
    page: int
    page_size: int


def normalize_measure_period(value: str) -> str:
    aliases = {
        "餐后两小时": "餐后2h",
        "餐后2小时": "餐后2h",
        "早餐后2小时": "餐后2h",
        "饭后2小时": "餐后2h",
        "晚饭后2小时": "餐后2h",
    }
    return aliases.get(value.strip(), value.strip())


def normalize_intensity(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    aliases = {
        "轻度": "低",
        "低强度": "低",
        "low": "低",
        "中等": "中",
        "medium": "中",
        "剧烈": "高",
        "高强度": "高",
        "high": "高",
    }
    return aliases.get(value.strip().lower(), value.strip())


def date_range_filters(column, start: Optional[datetime], end: Optional[datetime]):
    filters = []
    if start is not None:
        filters.append(column >= start)
    if end is not None:
        # end 统一为次日零点（右开区间），避免多算一天。
        filters.append(column < end)
    return filters


async def paginated_records(
    session,
    model,
    time_column,
    username: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    page: Optional[int] = 1,
    page_size: int = 20,
):
    conditions = [model.username == username, *date_range_filters(time_column, start, end)]
    total = await session.scalar(select(func.count()).select_from(model).where(*conditions))
    stmt = select(model).where(*conditions).order_by(time_column.desc(), model.id.desc())
    if page is not None:
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await session.execute(stmt)
    items = list(result.scalars().all())
    if page is None:
        return items
    return PageResult(items=items, total=int(total or 0), page=page, page_size=page_size)


def page_payload(result: PageResult) -> dict:
    return {
        "items": result.items,
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
    }
