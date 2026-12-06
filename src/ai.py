"""Local heuristic forecasting for rice-mill-ai.
No external AI API is required. This module implements a transparent,
rule-based forecast: a moving average over the most recent batches.
An optional OPENAI_API_KEY (see .env.example) is reserved for a future
LLM-backed explanation layer only -- it is never required to run the app.
"""

from __future__ import annotations


def moving_average(values: list[float], window: int = 3) -> float:
    """Mean of the last ``window`` values, rounded to 2 decimals."""
    if not values:
        return 0.0
    recent = values[-window:]
    return round(sum(recent) / len(recent), 2)


def grade_yield(yield_pct: float) -> str:
    """Grade a milling yield: premium >= 68, standard >= 60, else low."""
    if yield_pct >= 68:
        return "premium"
    if yield_pct >= 60:
        return "standard"
    return "low"


def trend_of(values: list[float]) -> str:
    """Rising / falling / stable from the last two observations."""
    if len(values) < 2:
        return "stable"
    diff = values[-1] - values[-2]
    if diff > 0.5:
        return "rising"
    if diff < -0.5:
        return "falling"
    return "stable"


def forecast(yield_pcts: list[float], prices: list[float]) -> dict:
    """Forecast next-batch yield and paddy price.

    Method: 3-batch moving average (local heuristic).
    """
    return {
        "forecast_yield_pct": moving_average(yield_pcts, 3),
        "forecast_price_per_kg_bdt": moving_average(prices, 3),
        "trend": trend_of(yield_pcts),
        "method": "3-batch moving average (local heuristic)",
        "batches_used": min(len(yield_pcts), 3),
    }
