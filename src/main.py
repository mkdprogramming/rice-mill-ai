"""rice-mill-ai — FastAPI + SQLite API for a rice mill in Bangladesh.
Tracks paddy intake, milling batches, yield/grade, stock and a local
moving-average forecast. The database path is read from the DB_PATH
environment variable on *every* request (default ``app.db``), so tests
can point it at a temporary file without re-importing the app.
"""

from __future__ import annotations

import os
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .ai import forecast as ai_forecast
from .ai import grade_yield

app = FastAPI(title="rice-mill-ai", version="0.1.0")


class PaddyCreate(BaseModel):
    farmer: str
    variety: str
    quantity_kg: float = Field(gt=0)
    moisture_pct: float = Field(ge=0, le=100)
    price_per_kg_bdt: float = Field(ge=0)
    date: str  # YYYY-MM-DD


class BatchCreate(BaseModel):
    paddy_id: int
    input_kg: float = Field(gt=0)
    output_kg: float = Field(ge=0)
    broken_pct: float = Field(ge=0, le=100)
    date: str  # YYYY-MM-DD


def db_path() -> str:
    return os.environ.get("DB_PATH", "/tmp/app.db")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS paddy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            farmer TEXT NOT NULL, variety TEXT NOT NULL,
            quantity_kg REAL NOT NULL, moisture_pct REAL NOT NULL,
            price_per_kg_bdt REAL NOT NULL, date TEXT NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paddy_id INTEGER NOT NULL REFERENCES paddy(id),
            input_kg REAL NOT NULL, output_kg REAL NOT NULL,
            broken_pct REAL NOT NULL, date TEXT NOT NULL)"""
    )
    if conn.execute("SELECT COUNT(*) FROM paddy").fetchone()[0] == 0:
        seed = [
            ("Abdul Karim", "BRRI-28", 5000, 13.5, 32, "2026-12-01"),
            ("Salma Begum", "BRRI-29", 3000, 14.0, 34, "2026-12-02"),
            ("Rafiq Islam", "Miniket", 2000, 12.8, 38, "2026-12-03"),
        ]
        conn.executemany(
            "INSERT INTO paddy (farmer, variety, quantity_kg, moisture_pct,"
            " price_per_kg_bdt, date) VALUES (?,?,?,?,?,?)", seed)
        batches = [(1, 1000, 660, 5.0, "2026-12-02"), (2, 800, 520, 6.0, "2026-12-03"),
                   (3, 1200, 780, 4.5, "2026-12-04")]
        conn.executemany("INSERT INTO batches (paddy_id, input_kg, output_kg, broken_pct, date)"
                         " VALUES (?,?,?,?,?)", batches)
    conn.commit()


def get_conn() -> sqlite3.Connection:
    conn = connect()
    init_db(conn)
    return conn


def row_dict(row: sqlite3.Row) -> dict:
    return dict(row)


def yield_for(b: dict) -> dict:
    pct = round(b["output_kg"] / b["input_kg"] * 100, 2) if b["input_kg"] else 0.0
    return {"batch_id": b["id"], "input_kg": b["input_kg"], "output_kg": b["output_kg"],
            "yield_pct": pct, "grade": grade_yield(pct)}


@app.get("/")
def root():
    return {"name": "rice-mill-ai", "status": "ok", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/paddy")
def list_paddy():
    with get_conn() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM paddy ORDER BY id")]


@app.post("/paddy", status_code=201)
def create_paddy(payload: PaddyCreate):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO paddy (farmer, variety, quantity_kg, moisture_pct,"
            " price_per_kg_bdt, date) VALUES (?,?,?,?,?,?)",
            (payload.farmer, payload.variety, payload.quantity_kg,
             payload.moisture_pct, payload.price_per_kg_bdt, payload.date))
        conn.commit()
        row = conn.execute("SELECT * FROM paddy WHERE id=?",
                           (cur.lastrowid,)).fetchone()
        return row_dict(row)


@app.get("/batches")
def list_batches():
    with get_conn() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM batches ORDER BY id")]


@app.post("/batches", status_code=201)
def create_batch(payload: BatchCreate):
    with get_conn() as conn:
        exists = conn.execute("SELECT id FROM paddy WHERE id=?",
                              (payload.paddy_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="paddy_id not found")
        if payload.input_kg <= 0:
            raise HTTPException(status_code=422, detail="input_kg must be > 0")
        cur = conn.execute(
            "INSERT INTO batches (paddy_id, input_kg, output_kg, broken_pct, date)"
            " VALUES (?,?,?,?,?)",
            (payload.paddy_id, payload.input_kg, payload.output_kg,
             payload.broken_pct, payload.date))
        conn.commit()
        row = conn.execute("SELECT * FROM batches WHERE id=?",
                           (cur.lastrowid,)).fetchone()
        return row_dict(row)


@app.get("/yield")
def list_yield():
    with get_conn() as conn:
        batches = [row_dict(r) for r in
                   conn.execute("SELECT * FROM batches ORDER BY id")]
        return [yield_for(b) for b in batches]


@app.get("/yield/{batch_id}")
def get_yield(batch_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM batches WHERE id=?",
                           (batch_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="batch not found")
        return yield_for(row_dict(row))


@app.get("/stock")
def stock():
    with get_conn() as conn:
        total_paddy = conn.execute("SELECT COALESCE(SUM(quantity_kg),0) FROM paddy").fetchone()[0]
        milled = conn.execute("SELECT COALESCE(SUM(input_kg),0) FROM batches").fetchone()[0]
        rice = conn.execute("SELECT COALESCE(SUM(output_kg),0) FROM batches").fetchone()[0]
        by_variety = {}
        for r in conn.execute(
                "SELECT variety, SUM(quantity_kg) AS kg, COUNT(*) AS lots"
                " FROM paddy GROUP BY variety ORDER BY variety"):
            by_variety[r["variety"]] = {"total_kg": r["kg"], "lots": r["lots"]}
        return {"total_paddy_kg": total_paddy,
                "total_milled_input_kg": milled,
                "total_rice_output_kg": rice,
                "paddy_in_stock_kg": total_paddy - milled,
                "rice_in_stock_kg": rice,
                "by_variety": by_variety}


@app.get("/forecast")
def get_forecast():
    with get_conn() as conn:
        batches = [row_dict(r) for r in
                   conn.execute("SELECT * FROM batches ORDER BY id")]
        prices = [r["price_per_kg_bdt"] for r in
                  conn.execute("SELECT price_per_kg_bdt FROM paddy ORDER BY id")]
        yields = [yield_for(b)["yield_pct"] for b in batches]
        return ai_forecast(yields, prices)

@app.get("/ui")
def ui():
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "static", "index.html"))
