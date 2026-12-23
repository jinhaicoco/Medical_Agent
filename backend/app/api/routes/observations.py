from datetime import date, datetime, time, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select

from app.api.common import optional_date_range
from app.api.dependencies import get_current_user
from app.api.schemas import HealthObservationCreate
from app.db.models import AsyncSessionLocal, HealthObservation, User
from app.db.repositories.common import PageResult, page_payload


router = APIRouter(tags=["健康观察"])


def observation_payload(item: HealthObservation) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "value": item.value,
        "systolic": item.systolic,
        "diastolic": item.diastolic,
        "text": item.value_text,
        "unit": item.unit,
        "observed_at": item.observed_at,
        "remark": item.remark,
    }


@router.post("/health/observations", status_code=201)
async def create_observation(
    item: HealthObservationCreate,
    current_user: User = Depends(get_current_user),
):
    async with AsyncSessionLocal() as session:
        record = HealthObservation(username=current_user.username, **item.record_values())
        session.add(record)
        await session.commit()
        await session.refresh(record)
        return observation_payload(record)


@router.get("/health/observations")
async def list_observations(
    current_user: User = Depends(get_current_user),
    kind: Optional[Literal["weight", "blood_pressure", "sleep", "symptom"]] = Query(None),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    start_dt, end_dt = optional_date_range(start, end, max_days=366)
    conditions = [HealthObservation.username == current_user.username]
    if kind:
        conditions.append(HealthObservation.kind == kind)
    if start_dt:
        conditions.append(HealthObservation.observed_at >= start_dt)
    if end_dt:
        conditions.append(HealthObservation.observed_at < end_dt)
    async with AsyncSessionLocal() as session:
        total = await session.scalar(
            select(func.count()).select_from(HealthObservation).where(*conditions)
        )
        result = await session.execute(
            select(HealthObservation)
            .where(*conditions)
            .order_by(HealthObservation.observed_at.desc(), HealthObservation.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = [observation_payload(item) for item in result.scalars().all()]
    return page_payload(PageResult(rows, int(total or 0), page, page_size))


@router.get("/health/observations/trend")
async def observation_trend(
    current_user: User = Depends(get_current_user),
    kind: Literal["weight", "blood_pressure", "sleep"] = Query(...),
    days: int = Query(30, ge=1, le=90),
):
    end = date.today() + timedelta(days=1)
    start = end - timedelta(days=days)
    start_dt = datetime.combine(start, time.min)
    end_dt = datetime.combine(end, time.min)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(HealthObservation)
            .where(
                HealthObservation.username == current_user.username,
                HealthObservation.kind == kind,
                HealthObservation.observed_at >= start_dt,
                HealthObservation.observed_at < end_dt,
            )
            .order_by(HealthObservation.observed_at.asc(), HealthObservation.id.asc())
            .limit(5000)
        )
        rows = [observation_payload(item) for item in result.scalars().all()]
    # 趋势仅返回原始测量值，不做诊断阈值判断或插值。
    return {
        "kind": kind,
        "start": start,
        "end": end - timedelta(days=1),
        "count": len(rows),
        "items": rows,
        "disclaimer": "仅展示记录，不构成诊断或治疗建议。",
    }


@router.delete("/health/observations/{observation_id}")
async def delete_observation(
    observation_id: int,
    current_user: User = Depends(get_current_user),
):
    async with AsyncSessionLocal() as session:
        record = await session.scalar(
            select(HealthObservation).where(
                HealthObservation.id == observation_id,
                HealthObservation.username == current_user.username,
            )
        )
        if record is None:
            raise HTTPException(status_code=404, detail="记录不存在或无权删除")
        await session.delete(record)
        await session.commit()
    return {"msg": "健康观察记录已删除"}
