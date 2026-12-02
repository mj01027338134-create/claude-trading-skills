"""Investor flow (외국인 / 기관 / 개인 순매수) analysis for KOSPI/KOSDAQ.

Input is a daily investor-trend table, e.g. the CSV exported from the KRX data
system (정보데이터시스템 → 투자자별 거래실적, 일별추이). Column names are matched
loosely (``일자``/``date``, ``외국인``, ``기관``, ``개인``), so other exports
with the same meaning also work. Values are normalized to 억원.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

KEYS = ("foreign", "institution", "individual")
_MATCH = {
    "date": ("일자", "날짜", "date"),
    "foreign": ("외국인", "foreign"),
    "institution": ("기관", "institution"),
    "individual": ("개인", "individual"),
}
EOK = 100_000_000  # 1억원


def _find_col(columns: list[str], keys: tuple[str, ...]) -> str | None:
    for c in columns:
        low = str(c).strip().lower()
        if any(k in low for k in keys):
            return c
    return None


def normalize_flows(raw: pd.DataFrame, unit: str = "auto") -> pd.DataFrame:
    """Map a raw investor table to columns foreign/institution/individual in 억원.

    ``unit``: "won", "million" (백만원), "eok" (억원) or "auto". Auto uses the
    median absolute value: > 1e8 → 원, > 3e4 → 백만원, else 억원. Pass the unit
    explicitly when the export setting is known.
    """
    cols = list(raw.columns)
    date_col = _find_col(cols, _MATCH["date"])
    if date_col is None:
        raise ValueError("No date column (일자/date) in flow table")
    out = pd.DataFrame(index=pd.to_datetime(raw[date_col].astype(str).str.strip(), errors="coerce"))
    for key in KEYS:
        col = _find_col(cols, _MATCH[key])
        if col is None:
            raise ValueError(f"No '{_MATCH[key][0]}' column in flow table")
        vals = pd.to_numeric(raw[col].astype(str).str.replace(",", "").str.strip(), errors="coerce")
        out[key] = vals.to_numpy()
    out = out[out.index.notna()].dropna(how="all").sort_index()
    out = out[~out.index.duplicated(keep="last")]

    if unit == "auto":
        med = float(out[list(KEYS)].abs().median().median()) if not out.empty else 0.0
        unit = "won" if med > 1e8 else ("million" if med > 3e4 else "eok")
    factor = {"won": 1 / EOK, "million": 1e6 / EOK, "eok": 1.0}[unit]
    return (out[list(KEYS)] * factor).round(1)


def load_flows_csv(path: Path, unit: str = "auto") -> pd.DataFrame:
    """Read a KRX-style CSV (cp949 or UTF-8) and normalize it."""
    last_exc: Exception | None = None
    for enc in ("utf-8-sig", "cp949"):
        try:
            return normalize_flows(pd.read_csv(path, encoding=enc), unit=unit)
        except UnicodeDecodeError as exc:
            last_exc = exc
    raise ValueError(f"Cannot decode {path}: {last_exc}")


def _streak(s: pd.Series) -> int:
    """Consecutive days with the same sign as the last value (+ buy / - sell)."""
    vals = s.dropna().to_numpy()
    if len(vals) == 0 or vals[-1] == 0:
        return 0
    sign = 1 if vals[-1] > 0 else -1
    n = 0
    for v in vals[::-1]:
        if v * sign > 0:
            n += 1
        else:
            break
    return n * sign


def clip_flows(df: pd.DataFrame, as_of: date | None) -> pd.DataFrame:
    """Drop flow rows after ``as_of`` so flows share the index/breadth date."""
    if as_of is None or df is None or df.empty:
        return df
    return df[df.index <= pd.Timestamp(as_of)]


def flow_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Latest day, 5D/20D cumulative net buying (억원) and streaks per investor."""
    if df is None or df.empty:
        return {}
    out: dict[str, Any] = {"as_of": df.index[-1].date().isoformat(), "days": int(len(df))}
    for key in KEYS:
        s = df[key]
        out[key] = {
            "today": float(s.iloc[-1]),
            "sum_5d": float(s.iloc[-5:].sum()),
            "sum_20d": float(s.iloc[-20:].sum()),
            "streak": _streak(s),
        }
    f5, i5 = out["foreign"]["sum_5d"], out["institution"]["sum_5d"]
    if f5 > 0 and i5 > 0:
        bias = "smart_money_buying"
    elif f5 < 0 and i5 < 0:
        bias = "smart_money_selling"
    else:
        bias = "mixed"
    out["bias"] = bias
    return out
