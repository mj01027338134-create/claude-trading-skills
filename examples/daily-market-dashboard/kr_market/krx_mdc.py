"""Derivatives and program-trading flows from the KRX data system (data.krx.co.kr).

The KRX Open API has no investor or program-trading statistics, and pykrx
does not wrap these two screens, so they are read from the data system's JSON
endpoint (``getJsonData.cmd``) with the logged-in pykrx session:

- 파생상품 > 투자자별 거래실적 (MDCSTAT13102, 일별추이) for KOSPI200 futures
  (``KR___FUK2I``), regular session only. A12 is the foreign total.
- 주식 > 프로그램매매 (MDCSTAT02601) per market and day: 차익 / 비차익 / 전체.

``post`` is any callable taking the form fields and returning the decoded JSON,
so the parsing and caching are tested offline.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from kr_market.flows import _streak

logger = logging.getLogger(__name__)

Post = Callable[[dict[str, str]], dict[str, Any]]

FUTURES_BLD = "dbms/MDC/STAT/standard/MDCSTAT13102"
PROGRAM_BLD = "dbms/MDC/STAT/standard/MDCSTAT02601"
KOSPI200_FUTURES = "KR___FUK2I"
REGULAR_SESSION = "0"  # aggBasTpCd: "" all, "0" regular, "2" night
FOREIGN_COL = "A12"  # 외국인 합계
PROGRAM_MARKETS = {"KOSPI": "STK", "KOSDAQ": "KSQ"}
LOOKBACK_CALENDAR_DAYS = 45
EOK = 100_000_000
DEFAULT_CACHE = Path(__file__).resolve().parent.parent / "cache" / "krx_mdc"


class MdcError(RuntimeError):
    pass


def _num(v: Any) -> float:
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return float("nan")


def _sums(s: pd.Series) -> dict[str, Any]:
    return {
        "today": float(s.iloc[-1]),
        "sum_5d": float(s.iloc[-5:].sum()),
        "sum_20d": float(s.iloc[-20:].sum()),
        "streak": _streak(s),
    }


# ---------------------------------------------------------------------------
# Foreign KOSPI200 futures
# ---------------------------------------------------------------------------


def futures_frame(qty_rows: list[dict], amt_rows: list[dict]) -> pd.DataFrame:
    """Daily foreign net buying: contracts (``foreign_qty``) and 억원 (``foreign_amt``)."""

    def series(rows: list[dict], scale: float) -> pd.Series:
        data = {pd.Timestamp(r["TRD_DD"].replace("/", "-")): _num(r.get(FOREIGN_COL)) / scale for r in rows}
        return pd.Series(data, dtype=float)

    df = pd.DataFrame({"foreign_qty": series(qty_rows, 1.0), "foreign_amt": series(amt_rows, EOK).round(1)})
    return df.sort_index().dropna(how="all")


def fetch_futures(post: Post, end: date, lookback_days: int = LOOKBACK_CALENDAR_DAYS) -> pd.DataFrame:
    start = end - timedelta(days=lookback_days)
    rows = {}
    for kind in ("QTY", "AMT"):
        data = post({
            "bld": FUTURES_BLD, "locale": "ko_KR", "inqTpCd": "2", "prtType": kind, "prtCheck": "SUN",
            "isuCd": KOSPI200_FUTURES, "isuCd2": "", "isuOpt": "ALL", "aggBasTpCd": REGULAR_SESSION,
            "strtDd": f"{start:%Y%m%d}", "endDd": f"{end:%Y%m%d}", "share": "1", "money": "1",
        })
        rows[kind] = data.get("output") or []
    if not rows["QTY"]:
        raise MdcError("KRX returned no KOSPI200 futures investor rows")
    return futures_frame(rows["QTY"], rows["AMT"])


def futures_summary(df: pd.DataFrame) -> dict[str, Any]:
    if df is None or df.empty:
        return {}
    return {
        "as_of": df.index[-1].date().isoformat(),
        "session": "regular",
        "qty": _sums(df["foreign_qty"]),
        "amt": _sums(df["foreign_amt"]),
    }


# ---------------------------------------------------------------------------
# Program trading (차익 / 비차익)
# ---------------------------------------------------------------------------


def _program_row(rows: list[dict]) -> dict[str, float] | None:
    by_type = {r.get("ITM_TP_NM"): _num(r.get("NETBID_TRDVAL")) / EOK for r in rows}
    if "비차익" not in by_type:
        return None
    return {
        "nonarb": round(by_type["비차익"], 1),
        "arb": round(by_type.get("차익", float("nan")), 1),
        "total": round(by_type.get("전체", float("nan")), 1),
    }


def fetch_program(
    post: Post,
    mkt_id: str,
    days: Iterable[date],
    cache_dir: Path = DEFAULT_CACHE,
    today: date | None = None,
) -> pd.DataFrame:
    """Daily program net buying (억원) for one market; past days are cached as final."""
    today = today or date.today()
    recs = {}
    for d in days:
        path = Path(cache_dir) / "program" / mkt_id / f"{d:%Y%m%d}.json"
        if path.is_file():
            rows = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = post({
                "bld": PROGRAM_BLD, "locale": "ko_KR", "mktId": mkt_id,
                "strtDd": f"{d:%Y%m%d}", "endDd": f"{d:%Y%m%d}", "share": "1", "money": "1",
            })
            rows = data.get("output") or []
            if d < today:  # today's numbers may still change
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        row = _program_row(rows)
        if row:
            recs[pd.Timestamp(d)] = row
    if not recs:
        return pd.DataFrame(columns=["nonarb", "arb", "total"])
    return pd.DataFrame.from_dict(recs, orient="index").sort_index()


def program_summary(df: pd.DataFrame) -> dict[str, Any]:
    if df is None or df.empty:
        return {}
    return {
        "as_of": df.index[-1].date().isoformat(),
        "nonarb": _sums(df["nonarb"]),
        "arb_today": float(df["arb"].iloc[-1]),
        "total_today": float(df["total"].iloc[-1]),
    }
