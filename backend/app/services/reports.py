from __future__ import annotations

import copy
import json
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.entities import AppSetting, Report, Schedule
from app.seed.catalog import CATEGORIES, SYSTEM_REPORTS
from app.services.spec_builder import (
    _get,
    build_spec_from_rows,
    category_kpis_from_payload,
    normalize_rows,
    tally,
)
from app.services.upstream import fetch_report_charts


def seed_database(db: Session) -> dict[str, int]:
    created = 0
    updated = 0
    for raw in SYSTEM_REPORTS:
        snap = copy.deepcopy(raw)
        existing = db.get(Report, raw["id"])
        if existing is None:
            row = Report(**raw, seed_snapshot=snap, version=1)
            db.add(row)
            created += 1
        else:
            # Keep edits to customised system reports; only refresh what /reset restores to.
            existing.seed_snapshot = snap
            if existing.is_system and not existing.is_customized:
                for k, v in raw.items():
                    setattr(existing, k, v)
                updated += 1
    # System reports taken out of the catalogue stay in the database (schedules may point at them), hidden.
    ids = [r["id"] for r in SYSTEM_REPORTS]
    for old in db.scalars(select(Report).where(Report.is_system.is_(True), Report.id.not_in(ids))):
        old.is_active = False

    if not db.get(AppSetting, "ui"):
        db.add(
            AppSetting(
                key="ui",
                value={
                    "name": "ATI Director",
                    "initials": "DR",
                    "email": "director@ati.example",
                    "role": "Director, Agricultural Transformation Institute",
                    "language": "en",
                    "defaultCategory": "grievance",
                    "areaUnit": "ha",
                    "currency": "ETB",
                    "dateFormat": "DD MMM YYYY",
                    "apiBaseUrl": "/api",
                    "notifyDigest": True,
                    "notifySla": True,
                    "notifyDataShare": False,
                },
            )
        )
    if not db.get(AppSetting, "map"):
        db.add(
            AppSetting(
                key="map",
                value={
                    "zone": {"metric": "farmers", "palette": "green", "classes": 5, "labels": True, "codes": False},
                    "woreda": {"metric": "farmers", "palette": "green", "classes": 5, "labels": True, "codes": False},
                },
            )
        )

    if db.scalar(select(Schedule.id).limit(1)) is None:
        for item in [
            {
                "id": "sc-seed-1",
                "report_id": "grievance-summary",
                "frequency": "Weekly",
                "day": "Monday",
                "time": "08:00",
                "format": "PDF",
                "recipients": "director@ati.example, programme@ati.example",
                "active": True,
            },
            {
                "id": "sc-seed-2",
                "report_id": "credit-programme-summary",
                "frequency": "Monthly",
                "day": "1st",
                "time": "07:30",
                "format": "XLSX",
                "recipients": "credit-team@ati.example",
                "active": True,
            },
        ]:
            db.add(Schedule(**item))

    db.commit()
    return {"created": created, "updated": updated}


def list_categories(db: Session) -> list[dict]:
    counts = Counter(db.scalars(select(Report.category).where(Report.is_active.is_(True))))
    return [{**c, "report_count": counts[c["id"]]} for c in CATEGORIES]


def serialize_report(r: Report) -> dict:
    return {
        "id": r.id,
        "category": r.category,
        "title": r.title,
        "tag": r.tag,
        "frequency": r.frequency,
        "description": r.description,
        "is_system": r.is_system,
        "is_active": r.is_active,
        "is_customized": r.is_customized,
        "source_type": r.source_type,
        "chart_keys": r.chart_keys or [],
        "upstream_service": r.upstream_service,
        "api_endpoint": r.api_endpoint,
        "api_method": r.api_method,
        "data_path": r.data_path,
        "field_mapping": r.field_mapping or {},
        "widgets": r.widgets or [],
        "category_kpi_chart_key": r.category_kpi_chart_key,
        "owner": r.owner,
        "version": r.version,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def list_reports(
    db: Session,
    *,
    category: str | None = None,
    q: str | None = None,
    include_inactive: bool = False,
) -> list[dict]:
    stmt = select(Report)
    if not include_inactive:
        stmt = stmt.where(Report.is_active.is_(True))
    if category:
        stmt = stmt.where(Report.category == category)
    rows = db.scalars(stmt.order_by(Report.category, Report.title)).all()
    if q:
        q = q.lower()
        rows = [r for r in rows if any(q in (v or "").lower() for v in (r.title, r.tag, r.description, r.id))]
    return [serialize_report(r) for r in rows]


def _widget_rows(widget: dict, charts: dict, primary_key: str | None, rows: list[dict], mode: str) -> list[dict]:
    """Rows for one widget: the primary chart's, unless it names its own chart, a nested list or a grouping."""
    key, path, by, pivot = widget.get("chart_key"), widget.get("rows"), widget.get("group_by"), widget.get("pivot")
    if not (key or path or by or pivot):
        return rows
    data = charts.get(key or primary_key)
    if path:
        data = _get(data, path)
    out = normalize_rows(data, mode=mode)
    if pivot:  # [{name, value}, ...] -> one row {name: value}
        label, value = pivot
        return [{r.get(label): r.get(value) for r in out}]
    return tally(out, by, widget.get("split"), widget.get("value")) if by else out


def _label_disbursed(data):
    """A2C's APPROVED application bucket holds disbursed loans only (consent statuses are left as they are)."""
    if not isinstance(data, list):
        return data
    return [{**r, "status": "DISBURSED"} if isinstance(r, dict) and r.get("status") == "APPROVED" else r for r in data]


def get_report(db: Session, report_id: str) -> Report:
    report = db.get(Report, report_id)
    if not report:
        raise KeyError(report_id)
    return report


async def build_report_data(db: Session, report_id: str, params: dict | None = None) -> dict:
    report = get_report(db, report_id)
    if not report.is_active:
        raise KeyError(report_id)

    mapping = report.field_mapping or {}
    mode = mapping.get("mode", "auto")
    chart_keys = list(report.chart_keys or [])
    primary_key = chart_keys[0] if chart_keys else None
    if report.source_type == "json":
        # Custom report built from pasted JSON: the sample is the data.
        charts = {}
        try:
            primary = json.loads(mapping.get("sample_json") or "null")
            meta = {"upstream_ok": True, "errors": [], "urls": []}
        except ValueError as exc:
            primary = None
            meta = {"upstream_ok": False, "errors": [f"Sample JSON: {exc}"], "urls": []}
    else:
        charts, meta = await fetch_report_charts(
            service=report.upstream_service or "gateway",
            chart_keys=chart_keys,
            endpoint=report.api_endpoint or None,
            params=params,
        )
        if "a2cApplicationStatus" in charts:
            charts["a2cApplicationStatus"] = _label_disbursed(charts["a2cApplicationStatus"])
        primary = charts.get(primary_key) if primary_key else []
    rows = normalize_rows(primary, mode=mode)

    return {
        "report": serialize_report(report),
        "widgets": [
            {
                "id": w.get("id"),
                "title": w.get("title"),
                "type": w.get("type"),
                "chart_type": w.get("chart_type"),
                "widget": w,
                "spec": build_spec_from_rows(_widget_rows(w, charts, primary_key, rows, mode), w),
            }
            for w in report.widgets or []
        ],
        "data": charts,
        "rows": rows,
        "upstream": meta,
        "calendar": meta.get("calendar", "gregorian"),
        "as_of": datetime.now(timezone.utc).isoformat(),
    }


async def category_summary(db: Session, category_id: str) -> dict:
    cat = next((c for c in CATEGORIES if c["id"] == category_id), None)
    if not cat:
        raise KeyError(category_id)
    key = cat.get("kpi_chart_key") or ""
    service = cat.get("upstream_service") or ""
    data, meta = await fetch_report_charts(service=service, chart_keys=[key] if key else [])
    payload = data.get(key)
    if meta["upstream_ok"]:
        kpis = category_kpis_from_payload(category_id, payload)
    else:
        hint = meta["errors"][0] if meta["errors"] else "Configure upstream base URLs"
        kpis = [{"label": "Upstream not connected", "value": "—", "hint": hint, "icon": "info"}]
    return {"category": cat, "kpis": kpis, "upstream": meta, "as_of": datetime.now(timezone.utc).isoformat()}


def create_report(db: Session, payload: dict) -> Report:
    rid = payload.get("id") or f"cr-{uuid.uuid4().hex[:10]}"
    if db.get(Report, rid):
        raise ValueError(f"Report id already exists: {rid}")
    row = Report(
        id=rid,
        category=payload.get("category") or "grievance",
        title=payload.get("title") or payload.get("name") or "Untitled report",
        tag=payload.get("tag") or "Custom",
        frequency=payload.get("frequency") or "Ad hoc",
        description=payload.get("description") or "",
        is_system=False,
        is_active=True,
        is_customized=True,
        source_type=payload.get("source_type") or "api",
        chart_keys=payload.get("chart_keys") or [],
        upstream_service=payload.get("upstream_service") or "",
        api_endpoint=payload.get("api_endpoint") or "",
        api_method=payload.get("api_method") or "GET",
        data_path=payload.get("data_path") or "data",
        field_mapping=payload.get("field_mapping") or {},
        widgets=payload.get("widgets") or [],
        category_kpi_chart_key=payload.get("category_kpi_chart_key") or "",
        owner=payload.get("owner") or "ATI Director",
        version=1,
        seed_snapshot=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


EDITABLE = {
    "title",
    "tag",
    "frequency",
    "description",
    "category",
    "is_active",
    "source_type",
    "chart_keys",
    "upstream_service",
    "api_endpoint",
    "api_method",
    "data_path",
    "field_mapping",
    "widgets",
    "category_kpi_chart_key",
    "owner",
}


def update_report(db: Session, report_id: str, payload: dict) -> Report:
    row = get_report(db, report_id)
    for k, v in payload.items():
        key = "title" if k == "name" else k
        if key in EDITABLE:
            setattr(row, key, v)
    if row.is_system:
        row.is_customized = True
    row.version = (row.version or 1) + 1
    db.commit()
    db.refresh(row)
    return row


def delete_report(db: Session, report_id: str) -> None:
    row = get_report(db, report_id)
    if row.is_system:
        # System reports are hidden, not deleted, so /reset can bring them back.
        row.is_active = False
        row.is_customized = True
        db.commit()
        return
    db.delete(row)
    db.commit()


def reset_report(db: Session, report_id: str) -> Report:
    row = get_report(db, report_id)
    if not row.is_system or not row.seed_snapshot:
        raise ValueError("Only system reports with a seed snapshot can be reset")
    for k, v in copy.deepcopy(row.seed_snapshot).items():
        setattr(row, k, v)
    row.is_customized = False
    row.is_active = True
    row.version = (row.version or 1) + 1
    db.commit()
    db.refresh(row)
    return row


def get_settings_bundle(db: Session) -> dict:
    ui = db.get(AppSetting, "ui")
    mp = db.get(AppSetting, "map")
    return {"ui": ui.value if ui else {}, "map": mp.value if mp else {}}


def put_settings_bundle(db: Session, payload: dict) -> dict:
    for key in ("ui", "map"):
        if key in payload:
            db.merge(AppSetting(key=key, value=payload[key]))
    db.commit()
    return get_settings_bundle(db)


def list_schedules(db: Session) -> list[dict]:
    rows = db.scalars(select(Schedule).order_by(Schedule.created_at.desc())).all()
    return [
        {
            "id": s.id,
            "report_id": s.report_id,
            "frequency": s.frequency,
            "day": s.day,
            "time": s.time,
            "format": s.format,
            "recipients": s.recipients,
            "active": s.active,
        }
        for s in rows
    ]


def replace_schedules(db: Session, items: list[dict]) -> list[dict]:
    db.execute(delete(Schedule))
    for item in items:
        db.add(
            Schedule(
                id=item.get("id") or f"sc-{uuid.uuid4().hex[:8]}",
                report_id=item["report_id"],
                frequency=item.get("frequency") or "Weekly",
                day=item.get("day") or "",
                time=item.get("time") or "08:00",
                format=item.get("format") or "PDF",
                recipients=item.get("recipients") or "",
                active=bool(item.get("active", True)),
            )
        )
    db.commit()
    return list_schedules(db)
