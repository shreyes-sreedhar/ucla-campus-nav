"""Tests for the HTTP API, using FastAPI's in-process TestClient (no server)."""

import pytest
from fastapi.testclient import TestClient

from campus_nav.api import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_buildings():
    r = client.get("/api/buildings")
    names = {b["name"] for b in r.json()}
    assert "Royce Hall" in names and len(names) > 200


def test_route_geometry_and_text():
    r = client.get("/api/route", params={"origin": "Royce Hall", "destination": "Boelter Hall"})
    assert r.status_code == 200
    body = r.json()
    assert body["origin"]["name"] == "Royce Hall"
    assert len(body["line"]) >= 2
    assert all(len(p) == 2 for p in body["line"])          # [lat, lon] pairs
    lat, lon = body["line"][0]
    assert 34.05 < lat < 34.09 and -118.46 < lon < -118.43  # on campus
    assert body["distance_text"].endswith("ft)")            # imperial default
    assert body["staircases"] >= 1 and body["stairs"]       # stair sections to highlight


def test_accessible_route_has_no_stairs_and_notes_limit():
    r = client.get("/api/route", params={"origin": "Royce Hall", "destination": "Boelter Hall",
                                         "accessible": "true", "units": "metric"})
    body = r.json()
    assert body["accessible"] and body["stairs"] == [] and body["staircases"] == 0
    assert body["destination_limited"] is True
    assert body["distance_text"].endswith(" m")


def test_unknown_building_returns_404_with_suggestions():
    r = client.get("/api/route", params={"origin": "young", "destination": "Royce Hall"})
    assert r.status_code == 404
    assert "Young Hall" in r.json()["detail"]["suggestions"]


@pytest.mark.parametrize("params", [
    {"origin": "Royce Hall"},                                            # missing destination
    {"origin": "Royce Hall", "destination": "Boelter", "units": "furlongs"},
])
def test_bad_request_is_422(params):
    assert client.get("/api/route", params=params).status_code == 422


def test_schedule_endpoint():
    csv_text = open("examples/schedule.csv").read()
    r = client.post("/api/schedule", json={"csv": csv_text})
    assert r.status_code == 200
    days = r.json()["days"]
    statuses = [t["status"] for d in days for t in d["transitions"]]
    assert len(statuses) == 15 and "TIGHT" in statuses and "LATE" in statuses


def test_schedule_endpoint_bad_row():
    r = client.post("/api/schedule", json={"csv": "course,building,days,start,end\nX,Hogwarts,M,9:00,9:50"})
    assert r.status_code == 400 and "row 2" in r.json()["detail"]["message"]
