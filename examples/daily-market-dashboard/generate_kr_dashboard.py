#!/usr/bin/env python3
"""Generate a Korean market (KOSPI/KOSDAQ) daily dashboard.

Data sources (``--source``):
  krx    KRX Open API (needs KRX_API_KEY in .env or the environment). Official
         index OHLCV plus every listed common stock (~2,500 names) for
         full-market breadth, market-cap tiers and VCP screening. Daily rows are
         cached under cache/krx/, so only the first run backfills ~1 year.
         KRX publishes day D on the next business day.
  yahoo  yfinance, no key: indices + the ~120-stock sample in kr_market/universe.py.
  auto   krx when a key is configured, else yahoo (default).

FX / US gauges always come from yfinance.

Outputs:
    knowledge/kr_daily_dashboard_YYYY-MM-DD.md   (rendered dashboard)
    knowledge/kr_daily_dashboard_YYYY-MM-DD.json (raw metrics, with --json)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

try:
    import pandas as pd
    import yfinance as yf
except ImportError as exc:  # pragma: no cover
    print(f"Missing dependency: {exc.name}. Run: pip install -r requirements.txt", file=sys.stderr)
    sys.exit(2)

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from kr_market import krx, krx_mdc, pykrx_flows  # noqa: E402
from kr_market.analysis import (  # noqa: E402
    advance_decline,
    breadth_metrics,
    exposure_guidance,
    index_trend,
    sector_strength,
    simple_change,
    size_tiers,
    vcp_candidates,
)
from kr_market.flows import clip_flows, flow_summary, load_flows_csv  # noqa: E402
from kr_market.ftd import detect_ftd  # noqa: E402
from kr_market.render import render_markdown  # noqa: E402
from kr_market.universe import INDICES, MACRO, UNIVERSE, alternate_symbol, yahoo_symbol  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DASHBOARD_DIR = ROOT / "knowledge"
FLOWS_DIR = ROOT / "flows"
RETENTION_DAYS = 3
PERIOD = "14mo"
INDEX_PERIOD = "2y"  # FTD replay uses ~500 sessions, like skills/ftd-detector
MIN_INDEX_ROWS = 60
KRX_LOOKBACK_WEEKDAYS = 270  # ~1 year of sessions: MA200 + 52-week range
VCP_MIN_VALUE = 5e9  # 20-day average traded value >= 50억원 for VCP screening

SECTOR_BY_CODE = {u["code"]: u["sector"] for u in UNIVERSE}


# ---------------------------------------------------------------------------
# Yahoo source
# ---------------------------------------------------------------------------


def _download(symbols: list[str], period: str = PERIOD) -> dict[str, pd.DataFrame]:
    """Download daily OHLCV for symbols; return only non-empty frames."""
    if not symbols:
        return {}
    raw = yf.download(
        symbols, period=period, interval="1d", group_by="ticker",
        auto_adjust=True, progress=False, threads=True, timeout=30,
    )
    out: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        try:
            df = raw[sym] if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            continue
        df = df.dropna(how="all")
        if not df.empty and df["Close"].notna().sum() > 0:
            out[sym] = df
    return out


def load_yahoo() -> dict[str, Any]:
    idx_raw = _download(list(INDICES.values()), period=INDEX_PERIOD)
    symbols = [yahoo_symbol(u) for u in UNIVERSE]
    stocks = _download(symbols)
    missing = [s for s in symbols if s not in stocks]
    if missing:
        logger.info("Retrying %d symbols with alternate market suffix", len(missing))
        alt = _download([alternate_symbol(s) for s in missing])
        stocks.update(alt)
        missing = [s for s in missing if alternate_symbol(s) not in alt]
    logger.info("Universe: %d/%d symbols with data", len(stocks), len(symbols))

    meta: dict[str, dict[str, str]] = {}
    for u in UNIVERSE:
        for sym in (yahoo_symbol(u), alternate_symbol(yahoo_symbol(u))):
            if sym in stocks:
                meta[sym] = {"name": u["name"], "sector": u["sector"]}
    closes = pd.DataFrame({s: df["Close"] for s, df in stocks.items()}).sort_index()
    if len(closes) > 1 and closes.iloc[-1].notna().mean() < 0.5:  # partial trailing row
        closes = closes.iloc[:-1]
    return {
        "source": "yahoo",
        "indices": {name: idx_raw[sym] for name, sym in INDICES.items() if sym in idx_raw},
        "closes": closes,
        "ohlcv": stocks,
        "meta": meta,
        "mktcap": None,
        "missing": missing,
    }


# ---------------------------------------------------------------------------
# KRX source
# ---------------------------------------------------------------------------


def load_krx(key: str, cache_dir: Path = krx.DEFAULT_CACHE, lookback: int = KRX_LOOKBACK_WEEKDAYS) -> dict[str, Any]:
    store = krx.KrxStore(krx.make_fetcher(key), cache_dir=cache_dir)
    days = krx.weekdays_back(date.today(), lookback)
    # Stocks first (the bulk of the backfill); a blocked index service falls back to Yahoo.
    data = store.load(["kospi_stk", "kosdaq_stk"], days)
    index_source = "krx"
    try:
        data.update(store.load(["kospi_idx", "kosdaq_idx"], days))
    except krx.KrxError as exc:
        logger.warning("KRX index service unavailable (%s); using Yahoo for indices", exc)
        index_source = "yahoo"

    indices = {}
    if index_source == "krx":
        for name, (service, idx_name) in krx.INDEX_NAMES.items():
            df = krx.index_frame(data[service], idx_name)
            if not df.empty:
                indices[name] = df
    else:
        raw = _download(list(INDICES.values()), period=INDEX_PERIOD)
        indices = {name: raw[sym] for name, sym in INDICES.items() if sym in raw}

    panels, raw_meta = krx.stock_panel({"KOSPI": data["kospi_stk"], "KOSDAQ": data["kosdaq_stk"]})
    if not panels:
        raise krx.KrxError("KRX returned no stock rows")
    adj = krx.adjust_prices(panels)
    closes = adj["Close"]
    # Only names still trading on the latest session
    live = closes.columns[closes.iloc[-1].notna()]
    closes = closes[live]

    value20 = panels["Value"][live].iloc[-20:].mean()
    liquid = value20[value20 >= VCP_MIN_VALUE].index
    meta = {
        c: {"name": raw_meta[c]["name"], "sector": SECTOR_BY_CODE.get(c, raw_meta[c]["market"])}
        for c in live
    }
    # Daily up/down counts per market from KRX's change field (traded names only)
    chg = panels["Chg"].where(panels["Close"].notna())
    ad = {}
    for market in ("KOSPI", "KOSDAQ"):
        cols = [c for c in chg.columns if raw_meta[c]["market"] == market]
        if cols:
            ad[market] = advance_decline(chg[cols])
    logger.info("KRX: %d common stocks on %s, %d liquid for VCP",
                len(live), closes.index[-1].date(), len(liquid))
    return {
        "source": "krx",
        "index_source": index_source,
        "indices": indices,
        "closes": closes,
        "ohlcv": krx.ohlcv_by_code(adj, liquid),
        "meta": meta,
        "sector_map": {c: SECTOR_BY_CODE[c] for c in live if c in SECTOR_BY_CODE},
        "mktcap": panels["MktCap"][live].ffill().iloc[-1],
        "advance_decline": ad,
        "missing": [],
    }


# ---------------------------------------------------------------------------
# Payload
# ---------------------------------------------------------------------------


def market_as_of(data: dict[str, Any]) -> date:
    """Latest session of the index/breadth data (KOSPI, else the stock panel)."""
    kospi_df = data["indices"].get("KOSPI")
    last = kospi_df.index[-1] if kospi_df is not None and not kospi_df.empty else data["closes"].index[-1]
    return pd.Timestamp(last).date()


def build_payload(
    data: dict[str, Any],
    macro: dict[str, pd.DataFrame],
    flows: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    missing = list(data.get("missing", []))
    indices = {}
    for name in INDICES:
        df = data["indices"].get(name)
        if df is not None and df["Close"].notna().sum() >= MIN_INDEX_ROWS:
            indices[name] = index_trend(df["Close"])
        else:
            logger.warning("Skipping %s: insufficient history", name)
            missing.append(name)
    macro_out = {name: simple_change(macro[sym]["Close"]) for name, sym in MACRO.items() if sym in macro}

    closes: pd.DataFrame = data["closes"]
    meta = data["meta"]
    sector_map = data.get("sector_map") or {s: m["sector"] for s, m in meta.items()}

    breadth = breadth_metrics(closes) if not closes.empty else None
    sectors = sector_strength(closes, sector_map) if not closes.empty else []
    tiers = size_tiers(closes, data["mktcap"]) if data.get("mktcap") is not None else []
    vcp = vcp_candidates(data["ohlcv"], meta)

    kospi = indices.get("KOSPI")
    exposure = exposure_guidance(kospi["regime"], breadth["composite"]) if kospi and breadth else None

    kospi_df = data["indices"].get("KOSPI")
    as_of = market_as_of(data).isoformat()

    ftd = detect_ftd(kospi_df, data["indices"].get("KOSDAQ"))
    if ftd.get("error"):
        logger.warning("FTD detection unavailable: %s", ftd["error"])

    return {
        "as_of": as_of,
        "source": data["source"],
        "index_source": data.get("index_source", data["source"]),
        "indices": indices,
        "ftd": ftd,
        "flows": flows or {},
        "macro": macro_out,
        "breadth": breadth,
        "advance_decline": data.get("advance_decline") or {},
        "tiers": tiers,
        "sectors": sectors,
        "vcp": vcp,
        "exposure": exposure,
        "missing": missing,
    }


PYKRX_LOGIN_MARKER = ROOT / "cache" / "pykrx_login_failed"


def load_flows_pykrx(
    fetch: pykrx_flows.Fetch | None = None,
    marker: Path = PYKRX_LOGIN_MARKER,
    env_file: Path = ROOT / ".env",
    as_of: date | None = None,
) -> dict[str, dict[str, Any]]:
    """Market-wide KOSPI/KOSDAQ investor flows via pykrx (KRX login), up to ``as_of``.

    The KRX data system publishes flows the same day while the Open API index and
    stock data trail by one session, so flows are fetched and clipped to the
    index/breadth date to keep every section on one date.
    """
    flows: dict[str, dict[str, Any]] = {}
    if pykrx_flows.login_blocked(marker, env_file):
        logger.warning("pykrx skipped: last KRX login failed; edit KRX_ID/KRX_PW in .env to retry")
        return flows
    for market in pykrx_flows.MARKETS:
        try:
            df = pykrx_flows.market_flows(market, end=as_of, fetch=fetch)
            summary = flow_summary(clip_flows(df, as_of))
        except pykrx_flows.PykrxLoginError as exc:
            pykrx_flows.record_login_failure(marker)
            logger.warning("pykrx: %s", exc)
            break
        except (pykrx_flows.PykrxError, ValueError, OSError) as exc:
            logger.warning("pykrx %s flows unavailable: %s", market, exc)
            continue
        except Exception as exc:  # pykrx scraping errors are not typed
            logger.warning("pykrx %s flows failed: %s", market, type(exc).__name__)
            continue
        if summary:
            summary["source"] = "pykrx"
            flows[market] = summary
            logger.info("%s flows loaded via pykrx (as of %s)", market, summary["as_of"])
    return flows


def load_flows(args: argparse.Namespace, as_of: date | None = None) -> dict[str, dict[str, Any]]:
    """Investor flows up to ``as_of``: pykrx when credentials are set (auto), CSV for missing markets."""
    flows: dict[str, dict[str, Any]] = {}
    use_pykrx = args.flows_source == "pykrx" or (
        args.flows_source == "auto" and pykrx_flows.has_credentials()
    )
    if use_pykrx:
        # Check the failed-login marker before importing pykrx: the import itself logs in.
        if pykrx_flows.login_blocked(PYKRX_LOGIN_MARKER, ROOT / ".env"):
            logger.warning("pykrx skipped: last KRX login failed; edit KRX_ID/KRX_PW in .env to retry")
        elif pykrx_flows.available():
            flows.update(load_flows_pykrx(as_of=as_of))
        else:
            logger.warning("pykrx flows unavailable: not installed (`pip install pykrx`) "
                           "or the KRX login failed/timed out")
    if args.flows_source == "pykrx":
        return flows
    for market, path in (("KOSPI", args.flows_kospi), ("KOSDAQ", args.flows_kosdaq)):
        if market not in flows and path.is_file():
            try:
                summary = flow_summary(clip_flows(load_flows_csv(path, unit=args.flows_unit), as_of))
            except (ValueError, OSError) as exc:
                logger.warning("Cannot read %s flows (%s): %s", market, path.name, exc)
                continue
            if summary:
                summary["source"] = "csv"
                flows[market] = summary
                logger.info("%s flows loaded from CSV (as of %s)", market, summary["as_of"])
    return flows


def load_derivative_flows(
    post: krx_mdc.Post,
    as_of: date,
    cache_dir: Path = krx_mdc.DEFAULT_CACHE,
) -> dict[str, Any]:
    """Foreign KOSPI200 futures and program non-arbitrage flows, up to ``as_of``.

    Any failure leaves the section out; the rest of the dashboard is unaffected.
    """
    out: dict[str, Any] = {}
    try:
        fut = clip_flows(krx_mdc.fetch_futures(post, as_of), as_of)
        if summary := krx_mdc.futures_summary(fut):
            out["futures"] = summary
    except (krx_mdc.MdcError, KeyError, ValueError) as exc:
        logger.warning("KOSPI200 futures flows unavailable: %s", exc)
    program = {}
    days = krx.weekdays_back(as_of, 28)
    for market, mkt_id in krx_mdc.PROGRAM_MARKETS.items():
        try:
            df = clip_flows(krx_mdc.fetch_program(post, mkt_id, days, cache_dir=cache_dir), as_of)
        except (krx_mdc.MdcError, KeyError, ValueError, OSError) as exc:
            logger.warning("%s program trading unavailable: %s", market, exc)
            continue
        if summary := krx_mdc.program_summary(df):
            program[market] = summary
    if program:
        out["program"] = program
    if out:
        logger.info("Derivative/program flows loaded (as of %s)", as_of)
    return out


def derivative_flows(args: argparse.Namespace, as_of: date) -> dict[str, Any]:
    """Data-system flows when a pykrx login is usable; never triggers a blocked login."""
    if args.flows_source == "csv" or not pykrx_flows.has_credentials():
        return {}
    if pykrx_flows.login_blocked(PYKRX_LOGIN_MARKER, ROOT / ".env"):
        return {}
    try:
        post = pykrx_flows.mdc_poster()
    except pykrx_flows.PykrxError as exc:
        logger.warning("Futures/program flows skipped: %s", exc)
        return {}
    return load_derivative_flows(post, as_of)


def cleanup_old(retention_days: int = RETENTION_DAYS) -> None:
    cutoff = date.today() - timedelta(days=retention_days)
    for path in DASHBOARD_DIR.glob("kr_daily_dashboard_*.*"):
        try:
            file_date = date.fromisoformat(path.stem.replace("kr_daily_dashboard_", ""))
        except ValueError:
            continue
        if file_date < cutoff:
            logger.info("Removing old dashboard: %s", path.name)
            path.unlink()


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(ROOT / ".env", override=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Korean market daily dashboard")
    parser.add_argument("--lang", choices=["ko", "en"], default="ko")
    parser.add_argument("--source", choices=["auto", "krx", "yahoo"], default="auto")
    parser.add_argument("--json", action="store_true", help="Also write raw metrics JSON")
    parser.add_argument("--output-dir", type=Path, default=DASHBOARD_DIR)
    parser.add_argument("--flows-source", choices=["auto", "pykrx", "csv"], default="auto",
                        help="Investor flows: pykrx (needs KRX_ID/KRX_PW), csv, or auto "
                             "(pykrx when credentials are set, CSV for any market it misses)")
    parser.add_argument("--flows-kospi", type=Path, default=FLOWS_DIR / "kospi.csv",
                        help="KRX investor-trend daily CSV for KOSPI (default: flows/kospi.csv)")
    parser.add_argument("--flows-kosdaq", type=Path, default=FLOWS_DIR / "kosdaq.csv",
                        help="KRX investor-trend daily CSV for KOSDAQ (default: flows/kosdaq.csv)")
    parser.add_argument("--flows-unit", choices=["auto", "won", "million", "eok"], default="auto",
                        help="Unit of the flow CSV values (default: auto-detect)")
    args = parser.parse_args()

    _load_dotenv()
    key = krx.api_key()
    source = args.source if args.source != "auto" else ("krx" if key else "yahoo")
    if source == "krx" and not key:
        print("KRX_API_KEY is not set (.env or environment).", file=sys.stderr)
        return 1

    if source == "krx":
        try:
            data = load_krx(key)
        except krx.KrxError as exc:
            if args.source == "krx":
                print(f"KRX error: {exc}", file=sys.stderr)
                return 1
            logger.warning("KRX failed (%s); falling back to Yahoo", exc)
            data = load_yahoo()
    else:
        data = load_yahoo()

    if not data["indices"] and data["closes"].empty:
        print("No market data received (network issue?).", file=sys.stderr)
        return 1

    # Flows follow the index/breadth date (KRX Open API trails by one session).
    as_of = market_as_of(data)
    flows = load_flows(args, as_of=as_of)
    derivatives = derivative_flows(args, as_of)
    macro = _download(list(MACRO.values()))
    payload = build_payload(data, macro, flows)
    payload["derivatives"] = derivatives
    md = render_markdown(payload, lang=args.lang)

    out_dir: Path = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"kr_daily_dashboard_{payload['as_of']}"
    (out_dir / f"{stem}.md").write_text(md, encoding="utf-8")
    logger.info("Dashboard saved to %s", out_dir / f"{stem}.md")
    if args.json:
        (out_dir / f"{stem}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )

    if out_dir.resolve() == DASHBOARD_DIR.resolve():
        cleanup_old()
    return 0


if __name__ == "__main__":
    sys.exit(main())
