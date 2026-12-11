"""Pure analysis functions for the Korean market dashboard.

All functions take pandas objects and return plain dicts/lists so they can be
unit-tested with synthetic data and serialized to JSON.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def _pct(a: float, b: float) -> float | None:
    if b is None or a is None or b == 0 or math.isnan(a) or math.isnan(b):
        return None
    return round((a / b - 1.0) * 100.0, 2)


def _ma(s: pd.Series, n: int) -> float | None:
    if len(s) < n:
        return None
    return float(s.iloc[-n:].mean())


def _ago(s: pd.Series, n: int) -> float | None:
    return float(s.iloc[-1 - n]) if len(s) > n else None


# ---------------------------------------------------------------------------
# Index trend
# ---------------------------------------------------------------------------


def index_trend(close: pd.Series) -> dict[str, Any]:
    """Summarize an index close series: returns, MAs and a 0-5 trend score."""
    s = close.dropna().astype(float)
    last = float(s.iloc[-1])
    ma20, ma50, ma200 = _ma(s, 20), _ma(s, 50), _ma(s, 200)
    window = s.iloc[-252:]
    high_52w, low_52w = float(window.max()), float(window.min())
    chg_20d = _pct(last, _ago(s, 20))

    checks = [
        ma20 is not None and last > ma20,
        ma50 is not None and last > ma50,
        ma200 is not None and last > ma200,
        ma50 is not None and ma200 is not None and ma50 > ma200,
        chg_20d is not None and chg_20d > 0,
    ]
    score = int(sum(checks))
    regime = "bullish" if score >= 4 else ("neutral" if score >= 2 else "bearish")

    return {
        "last": round(last, 2),
        "chg_1d": _pct(last, _ago(s, 1)),
        "chg_5d": _pct(last, _ago(s, 5)),
        "chg_20d": chg_20d,
        "ma20": None if ma20 is None else round(ma20, 2),
        "ma50": None if ma50 is None else round(ma50, 2),
        "ma200": None if ma200 is None else round(ma200, 2),
        "high_52w": round(high_52w, 2),
        "low_52w": round(low_52w, 2),
        "dist_52w_high": _pct(last, high_52w),
        "score": score,
        "regime": regime,
    }


def simple_change(close: pd.Series) -> dict[str, Any]:
    """Last value with 1D/20D change (for FX, US indices, commodities)."""
    s = close.dropna().astype(float)
    last = float(s.iloc[-1])
    return {
        "last": round(last, 2),
        "chg_1d": _pct(last, _ago(s, 1)),
        "chg_20d": _pct(last, _ago(s, 20)),
    }


# ---------------------------------------------------------------------------
# Breadth
# ---------------------------------------------------------------------------


def breadth_zone(score: float) -> str:
    if score >= 80:
        return "strong"
    if score >= 60:
        return "healthy"
    if score >= 40:
        return "neutral"
    if score >= 20:
        return "weak"
    return "weak_extreme"


def breadth_metrics(closes: pd.DataFrame) -> dict[str, Any]:
    """Participation metrics across the universe and a 0-100 composite."""
    closes = closes.dropna(axis=1, how="all").ffill()
    last = closes.iloc[-1]

    def pct_above(n: int) -> float:
        valid = closes.columns[closes.notna().sum() >= n]
        if len(valid) == 0:
            return float("nan")
        ma = closes[valid].iloc[-n:].mean()
        return round(float((last[valid] > ma).mean() * 100.0), 1)

    p20, p50, p200 = pct_above(20), pct_above(50), pct_above(200)

    prev = closes.iloc[-2]
    diff = (last - prev).dropna()
    adv, dec = int((diff > 0).sum()), int((diff < 0).sum())
    adv_ratio = adv / (adv + dec) * 100.0 if adv + dec else 50.0

    window = closes.iloc[-252:]
    new_highs = int((last >= window.max() * 0.999).sum())
    new_lows = int((last <= window.min() * 1.001).sum())
    hl_ratio = new_highs / (new_highs + new_lows) * 100.0 if new_highs + new_lows else 50.0

    parts = [(p50, 0.30), (p200, 0.25), (p20, 0.15), (adv_ratio, 0.15), (hl_ratio, 0.15)]
    usable = [(v, w) for v, w in parts if not math.isnan(v)]
    composite = sum(v * w for v, w in usable) / sum(w for _, w in usable) if usable else 50.0
    composite = round(composite, 1)

    return {
        "universe_size": int(closes.shape[1]),
        "pct_above_ma20": p20,
        "pct_above_ma50": p50,
        "pct_above_ma200": p200,
        "advancers": adv,
        "decliners": dec,
        "new_highs": new_highs,
        "new_lows": new_lows,
        "composite": composite,
        "zone": breadth_zone(composite),
    }


# ---------------------------------------------------------------------------
# Sector strength
# ---------------------------------------------------------------------------


def sector_strength(closes: pd.DataFrame, sectors: dict[str, str]) -> list[dict[str, Any]]:
    """Equal-weight sector returns (5D/20D) and % of members above MA50.

    Sorted by 20D return, strongest first.
    """
    closes = closes.ffill()
    rows: list[dict[str, Any]] = []
    groups: dict[str, list[str]] = {}
    for t, sec in sectors.items():
        if t in closes.columns and closes[t].notna().sum() > 21:
            groups.setdefault(sec, []).append(t)

    for sec, members in groups.items():
        sub = closes[members]
        r5 = (sub.iloc[-1] / sub.iloc[-6] - 1.0) * 100.0
        r20 = (sub.iloc[-1] / sub.iloc[-21] - 1.0) * 100.0
        n = min(50, len(sub))
        above = (sub.iloc[-1] > sub.iloc[-n:].mean()).mean() * 100.0
        rows.append(
            {
                "sector": sec,
                "count": len(members),
                "ret_5d": round(float(r5.mean()), 2),
                "ret_20d": round(float(r20.mean()), 2),
                "pct_above_ma50": round(float(above), 1),
            }
        )
    rows.sort(key=lambda r: r["ret_20d"], reverse=True)
    return rows


# ---------------------------------------------------------------------------
# VCP-lite screener
# ---------------------------------------------------------------------------


MIN_DAILY_VOL = 0.004  # 10-day stdev of daily returns below 0.4% = pinned price
# Average (High - Low) / Close over the last 15 sessions below 0.8% = pinned price.
# Catches event-pinned names (tender offer / merger) whose closes still drift a little.
MIN_INTRADAY_RANGE = 0.008
INTRADAY_WINDOW = 15


def _vcp_one(df: pd.DataFrame) -> dict[str, Any] | None:
    df = df.dropna(subset=["Close"])
    if len(df) < 210:
        return None
    close, high, low = df["Close"].astype(float), df["High"].astype(float), df["Low"].astype(float)
    vol = df["Volume"].astype(float) if "Volume" in df else pd.Series(np.nan, index=df.index)

    last = float(close.iloc[-1])
    ma50, ma150, ma200 = close.iloc[-50:].mean(), close.iloc[-150:].mean(), close.iloc[-200:].mean()
    ma200_prev = close.iloc[-220:-20].mean() if len(close) >= 220 else close.iloc[:-20].iloc[-200:].mean()
    hi52, lo52 = float(high.iloc[-252:].max()), float(low.iloc[-252:].min())

    # Minervini trend template (simplified)
    template = (
        last > ma50 > ma150 > ma200
        and ma200 >= ma200_prev
        and last >= lo52 * 1.30
        and last >= hi52 * 0.75
    )
    if not template:
        return None

    rets = close.pct_change().dropna()
    vol_recent = float(rets.iloc[-10:].std())
    vol_base = float(rets.iloc[-60:].std())
    contraction = vol_recent / vol_base if vol_base > 0 else 1.0

    pivot = float(high.iloc[-16:-1].max())
    base_low = float(low.iloc[-15:].min())
    base_depth = (pivot - base_low) / pivot * 100.0
    dist_pivot = (last / pivot - 1.0) * 100.0

    vol_ratio = float(vol.iloc[-10:].mean() / vol.iloc[-50:].mean()) if vol.notna().sum() >= 50 else 1.0

    if contraction > 0.9 or base_depth > 15 or not (-8.0 <= dist_pivot <= 3.0):
        return None
    # A price pinned flat (tender offer / merger arbitrage) is not a VCP base.
    if vol_recent < MIN_DAILY_VOL:
        return None
    intraday = float(((high - low) / close).iloc[-INTRADAY_WINDOW:].mean())
    if intraday < MIN_INTRADAY_RANGE:
        return None

    # 0-100 score: tightness, base depth, pivot proximity, volume dry-up, 52w-high proximity
    s_contr = max(0.0, min(1.0, (0.9 - contraction) / 0.6)) * 30
    s_depth = max(0.0, min(1.0, (15 - base_depth) / 12)) * 20
    s_pivot = max(0.0, 1 - abs(dist_pivot) / 8) * 20
    s_vol = max(0.0, min(1.0, (1.2 - vol_ratio) / 0.7)) * 15
    s_high = max(0.0, min(1.0, (last / hi52 - 0.75) / 0.25)) * 15
    score = round(s_contr + s_depth + s_pivot + s_vol + s_high, 1)

    return {
        "score": score,
        "close": round(last, 2),
        "pivot": round(pivot, 2),
        "dist_pivot_pct": round(dist_pivot, 2),
        "base_depth_pct": round(base_depth, 2),
        "contraction": round(contraction, 2),
        "vol_ratio": round(vol_ratio, 2),
        "pct_of_52w_high": round(last / hi52 * 100.0, 1),
    }


def vcp_candidates(
    ohlcv: dict[str, pd.DataFrame],
    meta: dict[str, dict[str, str]] | None = None,
    top: int = 15,
) -> list[dict[str, Any]]:
    """Screen each ticker's OHLCV for a trend-template + volatility-contraction setup."""
    meta = meta or {}
    out: list[dict[str, Any]] = []
    for ticker, df in ohlcv.items():
        try:
            res = _vcp_one(df)
        except (KeyError, ValueError, ZeroDivisionError):
            res = None
        if res:
            info = meta.get(ticker, {})
            out.append({"ticker": ticker, "name": info.get("name", ticker), "sector": info.get("sector", ""), **res})
    out.sort(key=lambda r: r["score"], reverse=True)
    return out[:top]


# ---------------------------------------------------------------------------
# Exposure guidance
# ---------------------------------------------------------------------------


def exposure_guidance(regime: str, breadth_composite: float) -> tuple[int, int]:
    """Heuristic equity exposure range (%) from index regime + breadth composite."""
    base = {"bullish": 70, "neutral": 40, "bearish": 10}.get(regime, 40)
    adj = (breadth_composite - 50.0) / 50.0 * 20.0  # -20 .. +20
    lo = int(round(max(0, min(90, base + adj)) / 10.0) * 10)
    return lo, min(100, lo + 20 if lo < 80 else 100)


# ---------------------------------------------------------------------------
# Market-cap tiers (full-market mode)
# ---------------------------------------------------------------------------

TIERS = (("large", 0, 100), ("mid", 100, 300), ("small", 300, None))


def size_tiers(closes: pd.DataFrame, mktcap: pd.Series) -> list[dict[str, Any]]:
    """Median 5D/20D return and % above MA50 for large (top 100), mid (101-300), small caps.

    ``mktcap`` is the latest market cap per column of ``closes``.
    """
    closes = closes.ffill()
    ranked = mktcap.dropna().sort_values(ascending=False).index
    rows: list[dict[str, Any]] = []
    for name, lo, hi in TIERS:
        members = [c for c in ranked[lo:hi] if c in closes.columns and closes[c].notna().sum() > 21]
        if not members:
            continue
        sub = closes[members]
        r5 = (sub.iloc[-1] / sub.iloc[-6] - 1.0) * 100.0
        r20 = (sub.iloc[-1] / sub.iloc[-21] - 1.0) * 100.0
        n = min(50, len(sub))
        above = (sub.iloc[-1] > sub.iloc[-n:].mean()).mean() * 100.0
        rows.append({
            "tier": name,
            "count": len(members),
            "ret_5d": round(float(r5.median()), 2),
            "ret_20d": round(float(r20.median()), 2),
            "pct_above_ma50": round(float(above), 1),
        })
    return rows


# ---------------------------------------------------------------------------
# Advance/decline and ADR (등락비율)
# ---------------------------------------------------------------------------

ADR_WINDOW = 20
ADR_OVERHEATED = 120.0  # common Korean-market reading: >= 120 overheated
ADR_OVERSOLD = 75.0  # <= 75 oversold / near a bottom


def adr_zone(adr: float | None) -> str | None:
    if adr is None:
        return None
    if adr >= ADR_OVERHEATED:
        return "overheated"
    if adr <= ADR_OVERSOLD:
        return "oversold"
    return "neutral"


def advance_decline(chg: pd.DataFrame, window: int = ADR_WINDOW) -> dict[str, Any]:
    """Daily advancers/decliners and the ``window``-day ADR from price changes.

    ``chg`` is date x code of the change vs the previous close (KRX
    CMPPREVDD_PRC); NaN means the name did not trade that day. ADR is the
    window's total advancers divided by total decliners, x100.
    """
    up = (chg > 0).sum(axis=1)
    down = (chg < 0).sum(axis=1)
    flat = (chg == 0).sum(axis=1)
    adv_n = int(up.iloc[-window:].sum()) if len(chg) >= window else None
    dec_n = int(down.iloc[-window:].sum()) if len(chg) >= window else None
    adr = round(adv_n / dec_n * 100.0, 1) if adv_n is not None and dec_n else None
    return {
        "as_of": pd.Timestamp(chg.index[-1]).date().isoformat(),
        "advancers": int(up.iloc[-1]),
        "decliners": int(down.iloc[-1]),
        "unchanged": int(flat.iloc[-1]),
        "adv_20": adv_n,
        "dec_20": dec_n,
        "adr_20": adr,
        "zone": adr_zone(adr),
    }
