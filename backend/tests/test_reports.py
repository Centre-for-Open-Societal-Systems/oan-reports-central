"""Report API: custom report sources and lookups."""

import importlib
import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/t.db")
    monkeypatch.delenv("AUTH_API_BASE_URL", raising=False)
    monkeypatch.setenv("HIDDEN_SECTIONS", "")
    get_settings.cache_clear()
    import app.api.routes as routes
    import app.core.db as db
    import app.main as main
    import app.models.entities as entities
    import app.services.reports as reports

    for module in (db, entities, reports, routes, main):
        importlib.reload(module)
    with TestClient(main.app) as c:
        yield c
    get_settings.cache_clear()


def test_json_report_renders_its_saved_sample(client):
    sample = {"data": [{"crop": "Teff", "area": 12}, {"crop": "Maize", "area": 30}]}
    client.post("/api/reports", json={
        "id": "cr-json", "title": "From JSON", "source_type": "json",
        "field_mapping": {"sample_json": json.dumps(sample)},
        "widgets": [{"id": "w1", "type": "chart", "chart_type": "bar", "label_field": "crop", "value_fields": ["area"]}],
    }).raise_for_status()

    body = client.get("/api/reports/cr-json/data").json()
    assert body["upstream"]["upstream_ok"]
    spec = body["widgets"][0]["spec"]
    assert spec["labels"] == ["Teff", "Maize"]
    assert spec["datasets"][0]["data"] == [12, 30]
    assert client.get("/api/reports/cr-json").json()["field_mapping"]["sample_json"] == json.dumps(sample)


def test_json_report_with_broken_sample_reports_the_problem(client):
    client.post("/api/reports", json={"id": "bad", "title": "Bad", "source_type": "json",
                                      "field_mapping": {"sample_json": "{oops"}}).raise_for_status()
    body = client.get("/api/reports/bad/data").json()
    assert not body["upstream"]["upstream_ok"]
    assert body["upstream"]["errors"][0].startswith("Sample JSON")


def test_get_report_includes_hidden_system_reports(client):
    client.delete("/api/reports/grievance-summary").raise_for_status()
    assert client.get("/api/reports/grievance-summary").json()["is_active"] is False
    assert client.get("/api/reports/grievance-summary/data").status_code == 404
    assert client.get("/api/reports/nope").status_code == 404


def test_reports_dropped_from_the_catalogue_are_hidden(client):
    from app.core import db
    from app.models.entities import Report
    from app.services.reports import seed_database

    with db.SessionLocal() as s:
        s.add(Report(id="retired", category="grievance", title="Retired", is_system=True, is_active=True))
        s.commit()
        seed_database(s)
        assert s.get(Report, "retired").is_active is False
        assert s.get(Report, "grievance-summary").is_active is True


def test_categories_count_active_reports(client):
    before = {c["id"]: c["report_count"] for c in client.get("/api/categories").json()}
    client.delete("/api/reports/grievance-summary").raise_for_status()
    after = {c["id"]: c["report_count"] for c in client.get("/api/categories").json()}
    assert after["grievance"] == before["grievance"] - 1
    assert after["livestock"] == before["livestock"]


def test_hidden_sections_refuse_their_api(client, monkeypatch):
    monkeypatch.setenv("HIDDEN_SECTIONS", "custom,schedule")
    get_settings.cache_clear()
    assert client.post("/api/reports", json={"name": "x"}).status_code == 404
    assert client.delete("/api/reports/grievance-summary").status_code == 404
    assert client.get("/api/schedules").status_code == 404
    assert client.get("/api/reports/grievance-summary/data").status_code == 200


def test_settings_round_trip(client):
    client.put("/api/settings", json={"ui": {"name": "A"}, "map": {"zone": {"classes": 3}}}).raise_for_status()
    assert client.get("/api/settings").json() == {"ui": {"name": "A"}, "map": {"zone": {"classes": 3}}}
