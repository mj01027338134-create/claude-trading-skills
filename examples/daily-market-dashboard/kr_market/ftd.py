"""Follow-Through Day detection for KOSPI/KOSDAQ.

Reuses the repository's ``skills/ftd-detector`` state machine (rally attempt ->
FTD window -> confirmation -> post-FTD health, distribution days, quality score)
unchanged. KOSPI takes the primary ("S&P 500") slot and KOSDAQ the secondary
("NASDAQ") slot.

The only US-specific dependency is the NYSE early-close calendar used to pick the
volume-comparison session. KRX has no half-day sessions in this model, so that
lookup is replaced with the immediately previous bar while the analysis runs.
"""

from __future__ import annotations

import contextlib
import math
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

_FTD_SCRIPTS = Path(__file__).resolve().parents[3] / "skills" / "ftd-detector" / "scripts"

PRIMARY = "KOSPI"
SECONDARY = "KOSDAQ"


def _krx_previous_session(
    venue: str, session_values: Sequence[Any], index: int, *, order: str = "most_recent_first"
) -> tuple[int | None, str]:
    """KRX stand-in for ``previous_full_session_index``: always the adjacent bar."""
    step = 1 if order == "most_recent_first" else -1
    prev = index + step
    if 0 <= prev < len(session_values):
        return prev, "previous_session"
    return None, "unavailable"


def _load_modules():
    if not _FTD_SCRIPTS.is_dir():
        raise ImportError(f"ftd-detector scripts not found at {_FTD_SCRIPTS}")
    if str(_FTD_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_FTD_SCRIPTS))
    import post_ftd_monitor  # type: ignore[import-not-found]
    import rally_tracker  # type: ignore[import-not-found]

    return rally_tracker, post_ftd_monitor


@contextlib.contextmanager
def _krx_calendar(*modules) -> Iterator[None]:
    saved = [(m, m.previous_full_session_index) for m in modules]
    try:
        for m in modules:
            m.previous_full_session_index = _krx_previous_session
        yield
    finally:
        for m, fn in saved:
            m.previous_full_session_index = fn


def to_history(df: pd.DataFrame | None) -> list[dict[str, Any]]:
    """OHLCV DataFrame -> chronological list of bar dicts (ftd-detector format).

    Missing/non-finite values become None so the detector's gap handling applies.
    """
    if df is None or df.empty:
        return []
    bars = []
    for ts, row in df.sort_index().iterrows():
        bar: dict[str, Any] = {"date": pd.Timestamp(ts).date().isoformat()}
        for src, dst in (("Open", "open"), ("High", "high"), ("Low", "low"), ("Close", "close"), ("Volume", "volume")):
            v = row.get(src)
            bar[dst] = float(v) if v is not None and not (isinstance(v, float) and math.isnan(v)) else None
        bars.append(bar)
    return bars


def _relabel(text: Any) -> Any:
    if isinstance(text, str):
        return text.replace("S&P 500", PRIMARY).replace("NASDAQ", SECONDARY)
    return text


def detect_ftd(kospi: pd.DataFrame | None, kosdaq: pd.DataFrame | None) -> dict[str, Any]:
    """Run the ftd-detector pipeline on KOSPI/KOSDAQ daily OHLCV.

    Returns a compact dict: combined state, per-index state/rally/FTD details,
    quality score and signal. On failure returns ``{"error": ...}``.
    """
    try:
        rally_tracker, post_ftd_monitor = _load_modules()
    except ImportError as exc:
        return {"error": str(exc)}

    kospi_h, kosdaq_h = to_history(kospi), to_history(kosdaq)
    if len(kospi_h) < 60:
        return {"error": "Insufficient KOSPI history"}

    with _krx_calendar(rally_tracker, post_ftd_monitor):
        state = rally_tracker.get_market_state(
            list(reversed(kospi_h)), list(reversed(kosdaq_h)), nasdaq_label=SECONDARY
        )
        state["sp500"]["index"] = PRIMARY
        state["nasdaq"]["index"] = SECONDARY
        state = post_ftd_monitor.assess_post_ftd_health(state, kospi_h, kosdaq_h)

    def per_index(key: str) -> dict[str, Any]:
        a = state.get(key) or {}
        rally = a.get("rally_attempt") or {}
        ftd = a.get("ftd") or {}
        swing = a.get("swing_low") or {}
        return {
            "state": a.get("state"),
            "market_status": a.get("market_status"),
            "correction_depth_pct": a.get("correction_depth_pct"),
            "swing_low_date": swing.get("swing_low_date"),
            "swing_low_price": swing.get("swing_low_price"),
            "swing_decline_pct": swing.get("decline_pct"),
            "day1_date": rally.get("day1_date"),
            "rally_day": rally.get("current_day_count"),
            "ftd_date": ftd.get("ftd_date"),
            "ftd_gain_pct": ftd.get("gain_pct"),
            "ftd_day": ftd.get("ftd_day_number"),
            "error": a.get("error"),
        }

    q = state.get("quality_score") or {}
    return {
        "combined_state": state.get("combined_state"),
        "market_status": state.get("market_status"),
        "dual_confirmation": state.get("dual_confirmation"),
        "ftd_index": _relabel(state.get("ftd_index")),
        "data_gap": state.get("data_gap"),
        "kospi": per_index("sp500"),
        "kosdaq": per_index("nasdaq"),
        "quality_score": q.get("total_score"),
        "signal": q.get("signal"),
        "guidance": _relabel(q.get("guidance")),
        "post_ftd_distribution": (state.get("post_ftd_distribution") or {}).get("distribution_count"),
    }
