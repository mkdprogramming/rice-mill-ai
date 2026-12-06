# rice-mill-ai

[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED)](https://www.docker.com/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI-green)](https://github.com/features/actions)

A small, real FastAPI + SQLite service for a rice mill in Bangladesh — track paddy intake, milling batches, yield and grade, stock, and a local moving-average forecast. No fake AI keys: the forecast is a transparent rule-based local heuristic.

## What

Rice mills buy paddy from farmers, mill it into rice, and need to know: how much paddy is in stock, what each batch yielded, and what the next batch is likely to yield. This API answers those questions with a handful of endpoints and a SQLite database — no cloud, no API keys, no setup beyond Python.

## Features

- Paddy intake records (farmer, variety, quantity, moisture, price, date)
- Milling batches linked to a paddy lot, with validation (paddy must exist, `input_kg > 0`)
- Yield per batch (`output / input × 100`, 2 dp) with grade: **premium ≥ 68%**, **standard ≥ 60%**, otherwise **low**
- Stock summary: total paddy, milled input, rice output, paddy/rice in stock, breakdown by variety
- Forecast: 3-batch moving average of yield and paddy price, with trend (rising / falling / stable)
- Auto-seeded demo data (3 paddy lots, 3 batches at ~65% yield) on first run
- `DB_PATH` env var read per request (default `app.db`); tables created on demand

## Architecture

```text
Client / curl / browser
        │  HTTP (JSON)
        ▼
FastAPI app  (src/main.py) ── routes, validation, stock & yield logic
        │                         │
        │  calls                  │  sqlite3 (stdlib)
        ▼                         ▼
src/ai.py ── moving-average   SQLite file (DB_PATH, default app.db)
forecast + grading            tables: paddy, batches (seeded if empty)
```

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| API framework | FastAPI |
| Server | Uvicorn |
| Database | SQLite (stdlib `sqlite3`) |
| AI / forecast | Rule-based local heuristic — 3-batch moving average (`src/ai.py`) |
| Tests | pytest + FastAPI TestClient + httpx |
| Containers | Docker, Docker Compose |
| CI | GitHub Actions (Python 3.12, pytest) |

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API docs.

Seeded data is created automatically on the first request. Try:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/yield/1     # 66.0%, grade standard
curl http://127.0.0.1:8000/stock
curl http://127.0.0.1:8000/forecast
```

Set a custom database location with `DB_PATH=/path/to/mill.db` (see `.env.example`).

## Docker

```bash
docker build -t rice-mill-ai .
docker run -p 8000:8000 rice-mill-ai
# or
docker compose up --build
```

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Service info |
| GET | `/health` | Health check — `{"status": "healthy"}` |
| GET | `/paddy` | List paddy lots |
| POST | `/paddy` | Create a paddy lot (201) |
| GET | `/batches` | List milling batches |
| POST | `/batches` | Create a batch (201; 404 if `paddy_id` unknown) |
| GET | `/yield` | Yield + grade for all batches |
| GET | `/yield/{batch_id}` | Yield + grade for one batch (404 if unknown) |
| GET | `/stock` | Stock totals and by-variety breakdown |
| GET | `/forecast` | Moving-average yield/price forecast + trend |

Example — create a paddy lot:

```bash
curl -X POST http://127.0.0.1:8000/paddy -H "Content-Type: application/json" \
  -d '{"farmer":"Abdul Karim","variety":"BRRI-28","quantity_kg":5000,
       "moisture_pct":13.5,"price_per_kg_bdt":32,"date":"2026-12-01"}'
```

## Project Structure

```text
rice-mill-ai/
├── src/
│   ├── __init__.py
│   ├── main.py          # FastAPI app, routes, SQLite (DB_PATH per request)
│   └── ai.py            # Local heuristic: moving-average forecast + grading
├── tests/
│   └── test_app.py      # pytest + TestClient (8 tests)
├── .github/workflows/ci.yml
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── LICENSE
├── README.md
└── requirements.txt
```

## Roadmap

- [ ] Sales / dispatch tracking so `rice_in_stock_kg` decreases on sale
- [ ] Moisture-adjusted yield prediction
- [ ] Optional LLM explanation layer behind `OPENAI_API_KEY` (never required)
- [ ] Simple dashboard UI for mill operators
- [ ] Export stock / yield reports as CSV

## License

MIT — see [LICENSE](LICENSE).

---

Built by Md Muktadir Rahman — AI Software Engineer | DevOps

## Demo UI

A static demo page is included at `static/index.html`, served by the app at **GET `/ui`**
(e.g. `http://localhost:8000/ui`). It calls only the endpoints already defined in `src/main.py`
and needs no build step or CDN. Full API docs remain at `/docs`.
