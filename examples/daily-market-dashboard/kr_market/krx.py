"""KRX Open API client with a per-day local cache.

The KRX Open API (openapi.krx.co.kr) serves one trading day per call
(``basDd=YYYYMMDD``) and authenticates with an ``AUTH_KEY`` request header.
Data for day D is published on the following business day, so today's bar is
normally unavailable.

Cache layout: ``cache/krx/<service>/<YYYYMMDD>.json`` holding the raw
``OutBlock_1`` rows. Empty days (weekends/holidays) are cached only once they
are old enough to be final.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://data-dbg.krx.co.kr/svc/apis"
SERVICES = {
    "kospi_idx": "idx/kospi_dd_trd",
    "kosdaq_idx": "idx/kosdaq_dd_trd",
    "kospi_stk": "sto/stk_bydd_trd",
    "kosdaq_stk": "sto/ksq_bydd_trd",
}
INDEX_NAMES = {"KOSPI": ("kospi_idx", "코스피"), "KOSDAQ": ("kosdaq_idx", "코스닥"),
               "KOSPI200": ("kospi_idx", "코스피 200")}
EXCLUDED_SECTIONS = ("SPAC", "관리종목", "투자주의환기")
EMPTY_FINAL_AFTER_DAYS = 4
DEFAULT_CACHE = Path(__file__).resolve().parent.parent / "cache" / "krx"

Fetcher = Callable[[str, str], list[dict[str, Any]]]


class KrxError(RuntimeError):
    pass


def api_key() -> str | None:
    return os.environ.get("KRX_API_KEY") or os.environ.get("KRX_AUTH_KEY")


MIN_INTERVAL = 0.35  # seconds between request starts, across all threads
THROTTLE_BACKOFF = (5, 20, 60)  # waits after HTTP 403 (CDN rate block)


def make_fetcher(key: str, timeout: float = 30.0, retries: int = 3) -> Fetcher:
    """Return fetch(service_path, basDd) -> rows.

    HTTP 401 (bad key / service not approved) raises KrxError at once. HTTP 403
    is the CDN's burst block and is retried with backoff before giving up.
    Requests are globally spaced by MIN_INTERVAL to stay under the burst limit.
    """
    session = requests.Session()
    session.headers.update({"AUTH_KEY": key, "Accept": "application/json"})
    lock = threading.Lock()
    last_start = [0.0]

    def _pace() -> None:
        with lock:
            wait = last_start[0] + MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            last_start[0] = time.monotonic()

    def fetch(path: str, bas_dd: str) -> list[dict[str, Any]]:
        last: Exception | None = None
        throttles = 0
        attempt = 0
        while attempt < retries:
            _pace()
            try:
                r = session.get(f"{BASE_URL}/{path}", params={"basDd": bas_dd}, timeout=timeout)
            except requests.RequestException as exc:
                last = exc
                attempt += 1
                time.sleep(1.5 * attempt)
                continue
            if r.status_code == 401:
                raise KrxError(f"KRX Open API refused {path} (HTTP 401); check the key/service approval")
            if r.status_code == 403:
                if throttles >= len(THROTTLE_BACKOFF):
                    raise KrxError(f"KRX blocked {path} (HTTP 403) after backoff; try again later")
                logger.warning("KRX 403 on %s; backing off %ss", path, THROTTLE_BACKOFF[throttles])
                time.sleep(THROTTLE_BACKOFF[throttles])
                throttles += 1
                continue
            try:
                r.raise_for_status()
                return r.json().get("OutBlock_1", []) or []
            except (requests.RequestException, ValueError) as exc:
                last = exc
                attempt += 1
                time.sleep(1.5 * attempt)
        raise KrxError(f"KRX request failed for {path} {bas_dd}: {last}")

    return fetch


def weekdays_back(end: date, n: int) -> list[date]:
    """The last ``n`` weekdays up to and including ``end`` (oldest first)."""
    out: list[date] = []
    d = end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


class KrxStore:
    """Fetch-through cache of daily KRX rows per service."""

    def __init__(self, fetch: Fetcher, cache_dir: Path = DEFAULT_CACHE, today: date | None = None):
        self.fetch = fetch
        self.cache_dir = Path(cache_dir)
        self.today = today or date.today()

    def _path(self, service: str, d: date) -> Path:
        return self.cache_dir / service / f"{d:%Y%m%d}.json"

    def rows(self, service: str, d: date) -> list[dict[str, Any]]:
        p = self._path(service, d)
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
        rows = self.fetch(SERVICES[service], f"{d:%Y%m%d}")
        if rows or (self.today - d).days >= EMPTY_FINAL_AFTER_DAYS:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        return rows

    def missing(self, services: Iterable[str], days: Iterable[date]) -> list[tuple[str, date]]:
        return [(s, d) for s in services for d in days if not self._path(s, d).is_file()]

    def load(self, services: list[str], days: list[date], workers: int = 2) -> dict[str, dict[date, list]]:
        """Load all (service, day) pairs, fetching uncached ones in parallel."""
        todo = self.missing(services, days)
        if todo:
            logger.info("KRX: fetching %d uncached service-days (%d workers)", len(todo), workers)
            done = 0

            def job(item):
                return item, self.rows(*item)

            with ThreadPoolExecutor(max_workers=workers) as ex:
                for _ in ex.map(job, todo):
                    done += 1
                    if done % 100 == 0:
                        logger.info("KRX: %d/%d", done, len(todo))
        return {s: {d: self.rows(s, d) for d in days} for s in services}


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def _num(v: Any) -> float:
    if v is None:
        return np.nan
    s = str(v).replace(",", "").strip()
    if s in ("", "-"):
        return np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


def index_frame(daily: dict[date, list[dict]], name: str) -> pd.DataFrame:
    """OHLCV DataFrame for one index name (e.g. '코스피') from daily index rows."""
    recs = []
    for d, rows in sorted(daily.items()):
        for r in rows:
            if r.get("IDX_NM") == name:
                recs.append({
                    "Date": pd.Timestamp(d),
                    "Open": _num(r.get("OPNPRC_IDX")),
                    "High": _num(r.get("HGPRC_IDX")),
                    "Low": _num(r.get("LWPRC_IDX")),
                    "Close": _num(r.get("CLSPRC_IDX")),
                    "Volume": _num(r.get("ACC_TRDVOL")),
                })
                break
    if not recs:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])
    return pd.DataFrame(recs).set_index("Date").dropna(subset=["Close"])


def is_common_stock(row: dict[str, Any]) -> bool:
    code = str(row.get("ISU_CD", ""))
    sect = str(row.get("SECT_TP_NM", "") or "")
    name = str(row.get("ISU_NM", "") or "")
    return (
        len(code) == 6
        and code.endswith("0")
        and not any(x in sect for x in EXCLUDED_SECTIONS)
        and "스팩" not in name
    )


_STOCK_FIELDS = {
    "Open": "TDD_OPNPRC", "High": "TDD_HGPRC", "Low": "TDD_LWPRC", "Close": "TDD_CLSPRC",
    "Volume": "ACC_TRDVOL", "Value": "ACC_TRDVAL", "MktCap": "MKTCAP", "Chg": "CMPPREVDD_PRC",
}


def stock_panel(daily_by_market: dict[str, dict[date, list[dict]]]) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    """Build field panels (date x code) and latest metadata from daily stock rows.

    Returns (panels, meta) where panels[field] is a DataFrame and meta[code] has
    name/market/section from the most recent day the code traded.
    """
    recs: list[dict[str, Any]] = []
    meta: dict[str, dict] = {}
    for market, daily in daily_by_market.items():
        for d, rows in sorted(daily.items()):
            ts = pd.Timestamp(d)
            for r in rows:
                if not is_common_stock(r):
                    continue
                code = r["ISU_CD"]
                rec = {"Date": ts, "code": code}
                for f, k in _STOCK_FIELDS.items():
                    rec[f] = _num(r.get(k))
                recs.append(rec)
                meta[code] = {"name": r.get("ISU_NM", code), "market": market, "section": r.get("SECT_TP_NM", "")}
    if not recs:
        return {}, {}
    long = pd.DataFrame(recs)
    panels = {f: long.pivot_table(index="Date", columns="code", values=f, aggfunc="last").sort_index()
              for f in _STOCK_FIELDS}
    # Halted days report 0 OHLC; treat as missing so they don't distort MAs.
    for f in ("Open", "High", "Low", "Close"):
        panels[f] = panels[f].where(panels[f] > 0)
    return panels, meta


def adjust_prices(panels: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Back-adjust OHLC for splits/rights using KRX's change-vs-base-price field.

    KRX reports CMPPREVDD_PRC against the adjusted base price, so the implied
    previous close is ``close - change``. When it differs from the actual prior
    close by more than 2%, all earlier prices are scaled by implied/actual.
    """
    close, chg = panels["Close"], panels["Chg"]
    prev_actual = close.ffill().shift(1)
    implied_prev = close - chg
    ratio = (implied_prev / prev_actual).where(lambda r: (r - 1).abs() > 0.02).fillna(1.0)
    ratio = ratio.where(close.notna() & prev_actual.notna(), 1.0)
    # factor applied to bars strictly before each event: reverse cumulative product
    factor = ratio[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    out = dict(panels)
    for f in ("Open", "High", "Low", "Close"):
        out[f] = panels[f] * factor
    out["Volume"] = panels["Volume"] / factor
    return out


def ohlcv_by_code(panels: dict[str, pd.DataFrame], codes: Iterable[str]) -> dict[str, pd.DataFrame]:
    out = {}
    for c in codes:
        df = pd.DataFrame({f: panels[f][c] for f in ("Open", "High", "Low", "Close", "Volume") if c in panels[f]})
        df = df.dropna(subset=["Close"])
        if not df.empty:
            out[c] = df
    return out
