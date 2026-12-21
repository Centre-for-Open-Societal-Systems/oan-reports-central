from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.auth_routes import viewer_token
from app.core.config import get_settings
from app.core.db import get_db
from app.services import reports as report_svc
from app.services.upstream import fetch_chart

router = APIRouter()


def _section(name: str):
    """404 for a section this deployment hides (HIDDEN_SECTIONS)."""

    def check():
        if name in get_settings().hidden_section_list:
            raise HTTPException(404, "Not available")

    return Depends(check)


CUSTOM, SCHEDULE = [_section("custom")], [_section("schedule")]


@router.get("/health")
def health():
    settings = get_settings()
    db_url = settings.database_url.lower()
    services = (
        "a2c", "grievance", "farmer", "livestock", "crop", "gateway", "da", "messaging", "partner", "consent", "sandbox",
    )
    return {
        "status": "ok",
        "env": settings.app_env,
        "database": "sqlite" if db_url.startswith("sqlite") else "postgres" if "postgres" in db_url else "other",
        "upstreams": {s: bool(getattr(settings, f"upstream_{s}_base_url")) for s in services},
    }


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    return report_svc.list_categories(db)


@router.get("/categories/{category_id}/summary")
async def category_summary(category_id: str, db: Session = Depends(get_db), token: str = Depends(viewer_token)):
    try:
        return await report_svc.category_summary(db, category_id, token)
    except KeyError:
        raise HTTPException(404, f"Unknown category: {category_id}") from None


@router.get("/reports")
def reports(
    category: str | None = None,
    q: str | None = None,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
):
    return report_svc.list_reports(db, category=category, q=q, include_inactive=include_inactive)


@router.get("/reports/{report_id}")
def get_report(report_id: str, db: Session = Depends(get_db)):
    try:
        return report_svc.serialize_report(report_svc.get_report(db, report_id))
    except KeyError:
        raise HTTPException(404, f"Report not found: {report_id}") from None


@router.get("/reports/{report_id}/data")
async def report_data(
    report_id: str,
    calendar: Literal["ethiopian", "gregorian"] = "ethiopian",
    db: Session = Depends(get_db),
    token: str = Depends(viewer_token),
):
    try:
        return await report_svc.build_report_data(db, report_id, {"calendar": calendar}, token)
    except KeyError:
        raise HTTPException(404, f"Report not found: {report_id}") from None


@router.post("/reports", status_code=201, dependencies=CUSTOM)
def create_report(payload: dict[str, Any], db: Session = Depends(get_db)):
    try:
        row = report_svc.create_report(db, payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return report_svc.serialize_report(row)


@router.patch("/reports/{report_id}", dependencies=CUSTOM)
def patch_report(report_id: str, payload: dict[str, Any], db: Session = Depends(get_db)):
    try:
        row = report_svc.update_report(db, report_id, payload)
    except KeyError:
        raise HTTPException(404, f"Report not found: {report_id}") from None
    return report_svc.serialize_report(row)


@router.delete("/reports/{report_id}", dependencies=CUSTOM)
def remove_report(report_id: str, db: Session = Depends(get_db)):
    try:
        report_svc.delete_report(db, report_id)
    except KeyError:
        raise HTTPException(404, f"Report not found: {report_id}") from None
    return {"ok": True}


@router.post("/reports/{report_id}/reset", dependencies=CUSTOM)
def reset_report(report_id: str, db: Session = Depends(get_db)):
    try:
        row = report_svc.reset_report(db, report_id)
    except KeyError:
        raise HTTPException(404, f"Report not found: {report_id}") from None
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return report_svc.serialize_report(row)


@router.get("/settings")
def get_settings_route(db: Session = Depends(get_db)):
    return report_svc.get_settings_bundle(db)


@router.put("/settings")
def put_settings_route(payload: dict[str, Any], db: Session = Depends(get_db)):
    return report_svc.put_settings_bundle(db, payload)


@router.get("/schedules", dependencies=SCHEDULE)
def get_schedules(db: Session = Depends(get_db)):
    return report_svc.list_schedules(db)


@router.put("/schedules", dependencies=SCHEDULE)
def put_schedules(payload: list[dict[str, Any]], db: Session = Depends(get_db)):
    return report_svc.replace_schedules(db, payload)


@router.get("/v1/charts/{chart_key}")
async def proxy_chart(
    chart_key: str,
    service: str = Query(default="gateway"),
    token: str = Depends(viewer_token),
):
    data, meta = await fetch_chart(service=service, chart_key=chart_key, token=token)
    if not meta.get("upstream_ok"):
        raise HTTPException(502, meta.get("error") or "Upstream chart fetch failed")
    return {"status": "success", "data": data, "meta": meta}
