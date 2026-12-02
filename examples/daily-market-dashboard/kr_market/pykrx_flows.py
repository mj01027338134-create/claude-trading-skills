"""Market-wide investor flows (외국인 / 기관 / 개인 순매수) via pykrx.

pykrx scrapes the KRX data system (data.krx.co.kr), which now requires a KRX
website login for investor statistics. Set ``KRX_ID`` / ``KRX_PW`` in ``.env``
(never committed); pykrx logs in lazily on the first request.

pykrx is optional: when it is not installed or credentials are missing,
``available()`` is False and the dashboard falls back to the CSV path.

Lockout safety: KRX locks an account after repeated wrong passwords, and pykrx
retries the login on every request once a login fails. So the login result is
checked once before any request, and a failure writes a marker file; automatic
login is then skipped until ``.env`` is modified (credentials fixed).
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from kr_market.flows import normalize_flows

logger = logging.getLogger(__name__)

LOOKBACK_CALENDAR_DAYS = 45  # covers the 20 trading days flow_summary needs
MARKETS = ("KOSPI", "KOSDAQ")

# fetch(fromdate YYYYMMDD, todate YYYYMMDD, market) -> raw pykrx DataFrame
Fetch = Callable[[str, str, str], pd.DataFrame]


class PykrxError(RuntimeError):
    pass


class PykrxLoginError(PykrxError):
    pass


def login_blocked(marker: Path, env_file: Path) -> bool:
    """True when a previous login failed and .env has not changed since."""
    if not marker.is_file():
        return False
    env_mtime = env_file.stat().st_mtime if env_file.is_file() else 0.0
    return marker.stat().st_mtime >= env_mtime


def record_login_failure(marker: Path) -> None:
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("KRX login failed; edit .env (KRX_ID/KRX_PW) to retry.\n", encoding="utf-8")


def has_credentials() -> bool:
    return bool(os.environ.get("KRX_ID") and os.environ.get("KRX_PW"))


def _pykrx_fetch() -> Fetch | None:
    try:
        # pykrx prints login status (including the login ID) to stdout; keep it quiet.
        with contextlib.redirect_stdout(io.StringIO()):
            from pykrx import stock
    except ImportError:
        return None

    def fetch(start: str, end: str, market: str) -> pd.DataFrame:
        from pykrx.website.comm import auth

        # pykrx tries the login at import; with a failed login it would retry on
        # every request, so stop here instead of adding to KRX's failure count.
        if getattr(auth, "_auth_session", None) is None:
            raise PykrxLoginError(
                "KRX login failed; check KRX_ID/KRX_PW or unlock the account at data.krx.co.kr"
            )
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            df = stock.get_market_trading_value_by_date(start, end, market)
        for line in buf.getvalue().splitlines():
            if "실패" in line or "Error" in line:
                logger.debug("pykrx: %s", line)
        return df

    return fetch


def available() -> bool:
    return has_credentials() and _pykrx_fetch() is not None


def market_flows(market: str, end: date | None = None, fetch: Fetch | None = None) -> pd.DataFrame:
    """Daily net buying (억원) for one market, columns foreign/institution/individual."""
    fetch = fetch or _pykrx_fetch()
    if fetch is None:
        raise PykrxError("pykrx is not installed (pip install pykrx)")
    end = end or date.today()
    start = end - timedelta(days=LOOKBACK_CALENDAR_DAYS)
    raw = fetch(f"{start:%Y%m%d}", f"{end:%Y%m%d}", market)
    if raw is None or raw.empty:
        raise PykrxError(
            f"pykrx returned no {market} flows; check KRX_ID/KRX_PW (KRX login required)"
        )
    raw = raw.reset_index()
    if "날짜" not in raw.columns:
        raw = raw.rename(columns={raw.columns[0]: "날짜"})
    return normalize_flows(raw, unit="won")
