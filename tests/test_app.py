"""Tests for rice-mill-ai. DB_PATH is set to a tmp file BEFORE any request;
the app reads DB_PATH per request, not at import time."""

import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    from src.main import app
    return TestClient(app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_root(client):
    assert client.get("/").status_code == 200


def test_create_and_get_paddy(client):
    r = client.post("/paddy", json={
        "farmer": "Test Farmer", "variety": "BRRI-28", "quantity_kg": 1000,
        "moisture_pct": 13.0, "price_per_kg_bdt": 33, "date": "2026-12-05"})
    assert r.status_code == 201
    assert r.json()["farmer"] == "Test Farmer"
    varieties = [p["variety"] for p in client.get("/paddy").json()]
    assert "BRRI-28" in varieties and "Miniket" in varieties  # seeded rows present


def test_create_batch(client):
    r = client.post("/batches", json={
        "paddy_id": 1, "input_kg": 500, "output_kg": 325,
        "broken_pct": 5.0, "date": "2026-12-05"})
    assert r.status_code == 201
    assert r.json()["input_kg"] == 500
    assert len(client.get("/batches").json()) == 4  # 3 seeded + 1


def test_yield_seeded_batch(client):
    r = client.get("/yield/1")
    assert r.status_code == 200
    data = r.json()
    assert data["batch_id"] == 1
    assert data["input_kg"] == 1000 and data["output_kg"] == 660
    assert abs(data["yield_pct"] - 66.0) < 0.01
    assert data["grade"] == "standard"
    # seeded batch 2: 520/800 = 65%
    assert client.get("/yield/2").json()["yield_pct"] == 65.0


def test_stock_totals_consistent(client):
    s = client.get("/stock").json()
    # seeded: 5000+3000+2000 paddy; milled 1000+800+1200; rice 660+520+780
    assert s["total_paddy_kg"] == 10000
    assert s["total_milled_input_kg"] == 3000
    assert s["total_rice_output_kg"] == 1960
    assert s["paddy_in_stock_kg"] == s["total_paddy_kg"] - s["total_milled_input_kg"]
    assert s["paddy_in_stock_kg"] == 7000
    assert s["rice_in_stock_kg"] == 1960
    assert s["by_variety"]["BRRI-28"]["total_kg"] == 5000


def test_forecast(client):
    f = client.get("/forecast").json()
    # yields 66, 65, 65 -> moving avg 65.33; prices 32, 34, 38 -> 34.67
    assert abs(f["forecast_yield_pct"] - 65.33) < 0.1
    assert abs(f["forecast_price_per_kg_bdt"] - 34.67) < 0.1
    assert f["trend"] in ("rising", "falling", "stable")
    assert f["method"] == "3-batch moving average (local heuristic)"


def test_invalid_batch_returns_404(client):
    r = client.post("/batches", json={
        "paddy_id": 9999, "input_kg": 100, "output_kg": 65,
        "broken_pct": 5.0, "date": "2026-12-05"})
    assert r.status_code == 404
    assert client.get("/yield/9999").status_code == 404
