import asyncio
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from app.api.common import get_client_ip, parse_date_range
from app.api.dependencies import get_current_user
from app.db.models import User
from app.db.repositories.audit import write_audit
from app.services.visit_report import collect_visit_report_data, render_visit_report


router = APIRouter(tags=["就诊报告"])


@router.get("/reports/visit.pdf")
async def visit_report_pdf(
    request: Request,
    current_user: User = Depends(get_current_user),
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
):
    start_dt, end_dt = parse_date_range(start, end, default_days=30, max_days=366)
    report_data = await collect_visit_report_data(current_user.username, start_dt, end_dt)
    pdf_content = await asyncio.to_thread(render_visit_report, report_data)
    await write_audit(
        actor_username=current_user.username,
        action="export_visit_report",
        resource_type="visit_report",
        owner_username=current_user.username,
        ip_address=get_client_ip(request),
        detail={
            "start": start_dt.date().isoformat(),
            "end": (end_dt - timedelta(days=1)).date().isoformat(),
        },
    )
    filename = (
        f"visit_report_{start_dt.date().strftime('%Y%m%d')}_"
        f"{(end_dt - timedelta(days=1)).date().strftime('%Y%m%d')}.pdf"
    )
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
