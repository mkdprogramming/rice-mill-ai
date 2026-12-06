"""Vercel serverless entrypoint: wraps the FastAPI app with Mangum.

On Vercel the filesystem is read-only except /tmp, so SQLite-backed apps
point their DB at /tmp when VERCEL=1 (seed data is recreated on first use).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if os.environ.get("VERCEL"):
    os.environ.setdefault("DB_PATH", "/tmp/app.db")
    os.environ.setdefault("ITOPS_DB", "/tmp/itops.db")
    os.environ.setdefault("PM_DB", "/tmp/pm.db")
    os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/ship.db")

from mangum import Mangum  # noqa: E402
from src.main import app  # noqa: E402

handler = Mangum(app)
