"""Tests for the Korean market dashboard (kr_market package + generator)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from generate_dashboard import _t
from kr_market.analysis import (
    breadth_metrics,
    breadth_zone,
    exposure_guidance,
    index_trend,
    sector_strength,
    vcp_candidates,
)
from kr_market.render import render_markdown
from kr_market.universe import UNIVERSE, yahoo_symbol


def _dates(n: int) -> pd.DatetimeIndex:
    return pd.bdate_range("2025-01-01", periods=n)


def _series(values) -> pd.Series:
    values = np.asarray(values, dtype=float)
    return pd.Series(values, index=_dates(len(values)))


class TestUniverse(unittest.TestCase):
    def test_codes_are_unique_six_digits(self):
        codes = [u["code"] for u in UNIVERSE]
        assert len(codes) == len(set(codes))
        assert all(len(c) == 6 and c.isdigit() for c in codes)

    def test_yahoo_symbol_suffix(self):
        assert yahoo_symbol({"code": "005930", "market": "KOSPI"}) == "005930.KS"
        assert yahoo_symbol({"code": "247540", "market": "KOSDAQ"}) == "247540.KQ"


class TestIndexTrend(unittest.TestCase):
    def test_steady_uptrend_is_bullish(self):
        res = index_trend(_series(np.linspace(2000, 3000, 260)))
        assert res["regime"] == "bullish"
        assert res["score"] == 5
        assert res["chg_1d"] > 0
        assert res["dist_52w_high"] == 0.0

    def test_steady_downtrend_is_bearish(self):
        res = index_trend(_series(np.linspace(3000, 2000, 260)))
        assert res["regime"] == "bearish"
        assert res["score"] == 0
        assert res["dist_52w_high"] < -30

    def test_short_history_returns_none_mas(self):
        res = index_trend(_series(np.linspace(100, 110, 30)))
        assert res["ma200"] is None
        assert res["regime"] in {"bullish", "neutral", "bearish"}


class TestBreadth(unittest.TestCase):
    def test_all_rising_gives_high_score(self):
        idx = _dates(260)
        closes = pd.DataFrame({f"T{i}": np.linspace(100, 200 + i, 260) for i in range(10)}, index=idx)
        res = breadth_metrics(closes)
        assert res["pct_above_ma50"] == 100.0
        assert res["advancers"] == 10 and res["decliners"] == 0
        assert res["composite"] >= 90
        assert res["zone"] == "strong"

    def test_all_falling_gives_low_score(self):
        idx = _dates(260)
        closes = pd.DataFrame({f"T{i}": np.linspace(200, 100 - i, 260) for i in range(10)}, index=idx)
        res = breadth_metrics(closes)
        assert res["pct_above_ma200"] == 0.0
        assert res["composite"] <= 10
        assert res["zone"] == "weak_extreme"

    def test_zone_boundaries(self):
        assert breadth_zone(85) == "strong"
        assert breadth_zone(65) == "healthy"
        assert breadth_zone(50) == "neutral"
        assert breadth_zone(30) == "weak"
        assert breadth_zone(10) == "weak_extreme"


class TestSectorStrength(unittest.TestCase):
    def test_ranks_rising_sector_first(self):
        idx = _dates(60)
        closes = pd.DataFrame(
            {
                "A1": np.linspace(100, 150, 60),
                "A2": np.linspace(100, 140, 60),
                "B1": np.linspace(100, 80, 60),
            },
            index=idx,
        )
        res = sector_strength(closes, {"A1": "반도체", "A2": "반도체", "B1": "화학"})
        assert res[0]["sector"] == "반도체"
        assert res[0]["count"] == 2
        assert res[-1]["sector"] == "화학"
        assert res[0]["ret_20d"] > 0 > res[-1]["ret_20d"]


def _vcp_like_ohlcv(n: int = 260) -> pd.DataFrame:
    """Uptrend followed by a tight 20-day base just under the high."""
    rng = np.random.default_rng(0)
    trend = np.linspace(50, 100, n - 20)
    base = 99 + rng.uniform(-1.0, 1.0, 20)
    close = np.concatenate([trend + rng.normal(0, 1.5, n - 20), base])
    high = close * 1.01
    low = close * 0.99
    vol = np.concatenate([np.full(n - 20, 1_000_000.0), np.full(20, 500_000.0)])
    return pd.DataFrame(
        {"Open": close, "High": high, "Low": low, "Close": close, "Volume": vol},
        index=_dates(n),
    )


class TestVcp(unittest.TestCase):
    def test_detects_tight_base_in_uptrend(self):
        data = {"GOOD": _vcp_like_ohlcv()}
        down = _vcp_like_ohlcv()
        down[["Open", "High", "Low", "Close"]] = down[["Open", "High", "Low", "Close"]].values[::-1]
        data["DOWN"] = down
        res = vcp_candidates(data)
        tickers = [r["ticker"] for r in res]
        assert "GOOD" in tickers
        assert "DOWN" not in tickers
        good = res[tickers.index("GOOD")]
        assert 0 <= good["score"] <= 100
        assert good["dist_pivot_pct"] <= 0

    def test_short_history_skipped(self):
        assert vcp_candidates({"X": _vcp_like_ohlcv(100)}) == []


class TestExposure(unittest.TestCase):
    def test_bullish_and_strong_is_high(self):
        lo, hi = exposure_guidance("bullish", 85)
        assert hi == 100 and lo >= 70

    def test_bearish_and_weak_is_low(self):
        lo, hi = exposure_guidance("bearish", 15)
        assert hi <= 30


class TestRender(unittest.TestCase):
    def _payload(self):
        trend = index_trend(_series(np.linspace(2000, 3000, 260)))
        return {
            "as_of": "2026-11-27",
            "indices": {"KOSPI": trend, "KOSDAQ": trend},
            "macro": {"USD/KRW": {"last": 1400.0, "chg_1d": 0.2, "chg_20d": -1.0}},
            "breadth": {
                "universe_size": 100,
                "pct_above_ma20": 55.0,
                "pct_above_ma50": 60.0,
                "pct_above_ma200": 70.0,
                "advancers": 60,
                "decliners": 40,
                "new_highs": 5,
                "new_lows": 1,
                "composite": 64.0,
                "zone": "healthy",
            },
            "sectors": [
                {"sector": "반도체", "count": 5, "ret_5d": 3.0, "ret_20d": 8.0, "pct_above_ma50": 80.0},
                {"sector": "화학", "count": 3, "ret_5d": -2.0, "ret_20d": -5.0, "pct_above_ma50": 20.0},
            ],
            "vcp": [
                {"ticker": "005930.KS", "name": "삼성전자", "sector": "반도체", "score": 72.5,
                 "close": 100000.0, "pivot": 102000.0, "dist_pivot_pct": -2.0, "contraction": 0.6},
            ],
            "exposure": (60, 80),
            "missing": ["999999.KS"],
        }

    def test_korean_render(self):
        md = render_markdown(self._payload(), lang="ko")
        assert "한국 시장 데일리 대시보드" in md
        assert "2026-11-27" in md
        assert "KOSPI" in md and "KOSDAQ" in md
        assert "삼성전자" in md
        assert "반도체" in md
        assert "60–80%" in md
        assert "강세" in md

    def test_english_render(self):
        md = render_markdown(self._payload(), lang="en")
        assert "Korea Market Daily Dashboard" in md
        assert "Healthy" in md

    def test_empty_sections(self):
        p = self._payload()
        p["vcp"] = []
        p["sectors"] = []
        md = render_markdown(p, lang="ko")
        assert "VCP 후보 종목이 없습니다" in md


class TestUsDashboardKorean(unittest.TestCase):
    def test_ko_labels_exist(self):
        assert _t("ko", "title") == "데일리 마켓 대시보드"

    def test_generate_markdown_in_korean(self):
        from generate_dashboard import generate_markdown

        results = {k: {"data": None} for k in
                   ["FTD Detector", "Uptrend Analyzer", "Market Breadth", "Theme Detector", "VCP Screener"]}
        md = generate_markdown(results, date(2026, 11, 30), lang="ko")
        assert "데일리 마켓 대시보드" in md
        assert "VCP 후보 종목" in md


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------
# FTD (reuses skills/ftd-detector)
# ---------------------------------------------------------------------------

from kr_market.flows import _streak, flow_summary, load_flows_csv, normalize_flows  # noqa: E402
from kr_market.ftd import _krx_previous_session, detect_ftd, to_history  # noqa: E402


def _ftd_frame(ftd_gain: float = 0.02, ftd_volume: float = 2000.0) -> pd.DataFrame:
    """120-bar uptrend, 10-day ~12% correction, rally day 1-3, then the day-4 candidate."""
    up = list(np.linspace(80, 100, 120))
    down = [100 * (1 - 0.0125 * i) for i in range(1, 11)]  # 98.75 .. 87.5
    rally = [down[-1] * 1.005, down[-1] * 1.008, down[-1] * 1.010]
    closes = up + down + rally + [rally[-1] * (1 + ftd_gain)]
    vols = [1000.0] * (len(closes) - 1) + [ftd_volume]
    c = np.array(closes)
    return pd.DataFrame(
        {"Open": c, "High": c * 1.003, "Low": c * 0.997, "Close": c, "Volume": vols},
        index=_dates(len(c)),
    )


class TestKrFtd(unittest.TestCase):
    def test_to_history_format(self):
        h = to_history(_ftd_frame())
        assert h[0]["date"] == "2025-01-01"
        assert set(h[0]) == {"date", "open", "high", "low", "close", "volume"}

    def test_to_history_nan_becomes_none(self):
        df = _ftd_frame()
        df.iloc[5, df.columns.get_loc("Low")] = np.nan
        assert to_history(df)[5]["low"] is None

    def test_krx_previous_session(self):
        assert _krx_previous_session("XKRX", ["a", "b", "c"], 2, order="chronological") == (1, "previous_session")
        assert _krx_previous_session("XKRX", ["a", "b"], 0, order="chronological") == (None, "unavailable")

    def test_ftd_confirmed_on_day4_volume_gain(self):
        res = detect_ftd(_ftd_frame(), _ftd_frame())
        assert res["kospi"]["state"] == "FTD_CONFIRMED", res
        assert res["combined_state"] == "FTD_CONFIRMED"
        assert res["dual_confirmation"] is True
        assert res["kospi"]["ftd_day"] == 4
        assert res["ftd_index"] == "Both"
        assert isinstance(res["quality_score"], (int, float))

    def test_no_ftd_without_volume(self):
        res = detect_ftd(_ftd_frame(ftd_volume=500.0), _ftd_frame(ftd_volume=500.0))
        assert res["kospi"]["state"] != "FTD_CONFIRMED"

    def test_calendar_patch_is_restored(self):
        from kr_market.ftd import _load_modules

        rally_tracker, _ = _load_modules()
        before = rally_tracker.previous_full_session_index
        detect_ftd(_ftd_frame(), _ftd_frame())
        assert rally_tracker.previous_full_session_index is before

    def test_short_history_error(self):
        assert "error" in detect_ftd(_ftd_frame().iloc[:30], None)


# ---------------------------------------------------------------------------
# Investor flows
# ---------------------------------------------------------------------------


def _krx_raw(n: int = 25) -> pd.DataFrame:
    dates = [d.strftime("%Y/%m/%d") for d in _dates(n)][::-1]  # KRX exports newest first
    return pd.DataFrame(
        {
            "일자": dates,
            "기관 합계": [f"{v:,}" for v in [200_000_000_000] * n],
            "기타법인": ["0"] * n,
            "개인": [f"{v:,}" for v in [-500_000_000_000] * n],
            "외국인 합계": [f"{v:,}" for v in [300_000_000_000] * n],
            "전체": ["0"] * n,
        }
    )


class TestFlows(unittest.TestCase):
    def test_normalize_krx_won_to_eok(self):
        df = normalize_flows(_krx_raw())
        assert list(df.columns) == ["foreign", "institution", "individual"]
        assert df.index.is_monotonic_increasing
        assert df["foreign"].iloc[-1] == 3000.0  # 3,000억
        assert df["individual"].iloc[-1] == -5000.0

    def test_explicit_unit(self):
        raw = pd.DataFrame({"date": ["2026-11-27"], "foreign": [1500], "institution": [-200], "individual": [-1300]})
        assert normalize_flows(raw, unit="eok")["foreign"].iloc[0] == 1500.0
        assert normalize_flows(raw, unit="million")["foreign"].iloc[0] == 15.0

    def test_missing_column_raises(self):
        with self.assertRaises(ValueError):
            normalize_flows(pd.DataFrame({"일자": ["2026-11-27"], "개인": [1]}))

    def test_streak(self):
        assert _streak(pd.Series([-1, 2, 3, 4])) == 3
        assert _streak(pd.Series([5, -1, -2])) == -2
        assert _streak(pd.Series([1, 0])) == 0

    def test_summary_and_bias(self):
        s = flow_summary(normalize_flows(_krx_raw()))
        assert s["foreign"]["sum_5d"] == 15000.0
        assert s["foreign"]["streak"] == 25
        assert s["bias"] == "smart_money_buying"

    def test_load_cp949_csv(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "kospi.csv"
            _krx_raw().to_csv(path, index=False, encoding="cp949")
            assert load_flows_csv(path)["institution"].iloc[0] == 2000.0


class TestRenderFtdFlows(unittest.TestCase):
    def test_sections_render(self):
        payload = TestRender()._payload()
        payload["ftd"] = detect_ftd(_ftd_frame(), _ftd_frame())
        payload["flows"] = {"KOSPI": flow_summary(normalize_flows(_krx_raw()))}
        md = render_markdown(payload, lang="ko")
        assert "FTD (팔로스루 데이) 판정" in md
        assert "🟢 FTD 확인" in md
        assert "외국인·기관 5일 동반 순매수" in md
        assert "25일 순매수" in md
        assert "수급 기준일이 지수 기준일" in md  # synthetic flow date != as_of

    def test_no_flows_hint(self):
        md = render_markdown(TestRender()._payload(), lang="ko")
        assert "수급 데이터 없음" in md

    def test_ftd_error_render(self):
        payload = TestRender()._payload()
        payload["ftd"] = {"error": "Insufficient KOSPI history"}
        assert "FTD 판정 불가" in render_markdown(payload, lang="ko")


# ---------------------------------------------------------------------------
# KRX Open API client (offline, fake fetcher)
# ---------------------------------------------------------------------------

import tempfile  # noqa: E402
from datetime import date as _date  # noqa: E402

from kr_market import krx  # noqa: E402
from kr_market.analysis import size_tiers  # noqa: E402


def _stk(code, close, chg="0", name="테스트", sect="", value="1000"):
    return {"ISU_CD": code, "ISU_NM": name, "SECT_TP_NM": sect, "TDD_OPNPRC": str(close),
            "TDD_HGPRC": str(close), "TDD_LWPRC": str(close), "TDD_CLSPRC": str(close),
            "ACC_TRDVOL": "100", "ACC_TRDVAL": value, "MKTCAP": "1,000", "CMPPREVDD_PRC": chg}


class TestKrx(unittest.TestCase):
    def test_weekdays_back(self):
        days = krx.weekdays_back(_date(2026, 11, 30), 3)  # Monday
        assert days == [_date(2026, 11, 26), _date(2026, 11, 27), _date(2026, 11, 30)]

    def test_store_caches_and_skips_recent_empty(self):
        calls = []

        def fake(path, d):
            calls.append((path, d))
            return [] if d in ("20261130", "20261003") else [{"x": d}]

        with tempfile.TemporaryDirectory() as tmp:
            store = krx.KrxStore(fake, Path(tmp), today=_date(2026, 11, 30))
            assert store.rows("kospi_stk", _date(2026, 11, 27)) == [{"x": "20261127"}]
            store.rows("kospi_stk", _date(2026, 11, 27))
            assert len(calls) == 1  # second read from cache
            store.rows("kospi_stk", _date(2026, 11, 30))  # today, empty: not cached
            store.rows("kospi_stk", _date(2026, 11, 30))
            assert len(calls) == 3
            store.rows("kospi_stk", _date(2026, 10, 3))  # old holiday: cached as empty
            store.rows("kospi_stk", _date(2026, 10, 3))
            assert len(calls) == 4

    def test_common_stock_filter(self):
        assert krx.is_common_stock(_stk("005930", 1))
        assert not krx.is_common_stock(_stk("005935", 1))  # preferred
        assert not krx.is_common_stock(_stk("12345K", 1))
        assert not krx.is_common_stock(_stk("123450", 1, sect="SPAC(소속부없음)"))
        assert not krx.is_common_stock(_stk("123450", 1, sect="관리종목(소속부없음)"))
        assert not krx.is_common_stock(_stk("123450", 1, name="하나스팩10호"))

    def test_index_frame(self):
        daily = {_date(2026, 11, 27): [
            {"IDX_NM": "코스피 (외국주포함)", "CLSPRC_IDX": ""},
            {"IDX_NM": "코스피", "OPNPRC_IDX": "4728.80", "HGPRC_IDX": "4922.94", "LWPRC_IDX": "4682.43",
             "CLSPRC_IDX": "4915.68", "ACC_TRDVOL": "187555842"},
        ], _date(2026, 11, 29): []}
        df = krx.index_frame(daily, "코스피")
        assert len(df) == 1 and df["Close"].iloc[0] == 4915.68 and df["Volume"].iloc[0] == 187555842

    def test_split_back_adjustment(self):
        # 1:10 split on day 3: close 100000 -> 10500, change vs adjusted base +500
        days = [_date(2026, 11, d) for d in (24, 25, 26, 27)]
        rows = [[_stk("000010", 99000)], [_stk("000010", 100000, "1000")],
                [_stk("000010", 10500, "500")], [_stk("000010", 10600, "100")]]
        panels, meta = krx.stock_panel({"KOSPI": dict(zip(days, rows))})
        adj = krx.adjust_prices(panels)["Close"]["000010"].tolist()
        assert adj == [9900.0, 10000.0, 10500.0, 10600.0]
        assert meta["000010"]["market"] == "KOSPI"

    def test_no_adjustment_without_event(self):
        days = [_date(2026, 11, d) for d in (26, 27)]
        rows = [[_stk("000020", 1000)], [_stk("000020", 1100, "100")]]
        panels, _ = krx.stock_panel({"KOSDAQ": dict(zip(days, rows))})
        assert krx.adjust_prices(panels)["Close"]["000020"].tolist() == [1000.0, 1100.0]

    def test_halted_zero_price_is_missing(self):
        days = [_date(2026, 11, d) for d in (26, 27)]
        rows = [[_stk("000030", 1000)], [_stk("000030", 0)]]
        panels, _ = krx.stock_panel({"KOSPI": dict(zip(days, rows))})
        assert np.isnan(panels["Close"]["000030"].iloc[-1])

    def test_auth_error_raises(self):
        class Resp:
            status_code = 401

        class Sess:
            headers: dict = {}

            def get(self, *a, **k):
                return Resp()

        import requests as _rq
        orig = _rq.Session
        _rq.Session = Sess
        try:
            with self.assertRaises(krx.KrxError):
                krx.make_fetcher("k")("idx/kospi_dd_trd", "20261127")
        finally:
            _rq.Session = orig


class TestSizeTiers(unittest.TestCase):
    def test_tiers_split_by_mktcap(self):
        idx = _dates(60)
        cols = {f"C{i:03d}": np.linspace(100, 110 if i < 100 else 90, 60) for i in range(350)}
        closes = pd.DataFrame(cols, index=idx)
        mktcap = pd.Series({c: 1e12 - i for i, c in enumerate(cols)})
        res = {r["tier"]: r for r in size_tiers(closes, mktcap)}
        assert res["large"]["count"] == 100 and res["mid"]["count"] == 200 and res["small"]["count"] == 50
        assert res["large"]["ret_20d"] > 0 > res["small"]["ret_20d"]

    def test_render_tiers_and_source(self):
        payload = TestRender()._payload()
        payload["source"] = "krx"
        payload["tiers"] = [{"tier": "large", "count": 100, "ret_5d": 1.0, "ret_20d": 2.0, "pct_above_ma50": 40.0}]
        md = render_markdown(payload, lang="ko")
        assert "시가총액 규모별" in md and "대형주 (상위 100)" in md and "KRX Open API" in md


class TestVcpPinned(unittest.TestCase):
    def test_pinned_price_excluded(self):
        df = _vcp_like_ohlcv()
        flat = df.copy()
        flat.iloc[-20:, flat.columns.get_loc("Close")] = 99.0
        flat.iloc[-20:, flat.columns.get_loc("High")] = 99.0
        flat.iloc[-20:, flat.columns.get_loc("Low")] = 98.9
        assert vcp_candidates({"PIN": flat}) == []
        assert [r["ticker"] for r in vcp_candidates({"GOOD": df})] == ["GOOD"]

    def test_krx_note_render(self):
        payload = TestRender()._payload()
        payload["source"] = "krx"
        md = render_markdown(payload, lang="ko")
        assert "우선주·스팩·관리종목 제외" in md and "대형·중형주 샘플이며" not in md


# ---------------------------------------------------------------------------
# pykrx investor flows (offline, fake fetch)
# ---------------------------------------------------------------------------

import argparse  # noqa: E402
import os  # noqa: E402
from unittest import mock  # noqa: E402

from kr_market import pykrx_flows  # noqa: E402


def _pykrx_frame(n: int = 25, foreign: int = 300_000_000_000) -> pd.DataFrame:
    """Shape of pykrx get_market_trading_value_by_date(..., 'KOSPI'): 원, index 날짜."""
    idx = pd.Index(_dates(n), name="날짜")
    return pd.DataFrame(
        {
            "기관합계": [-100_000_000_000] * n,
            "기타법인": [0] * n,
            "개인": [-200_000_000_000] * n,
            "외국인합계": [foreign] * n,
            "전체": [0] * n,
        },
        index=idx,
    )


class TestPykrxFlows(unittest.TestCase):
    def test_market_flows_normalizes_won(self):
        calls = []

        def fetch(start, end, market):
            calls.append((start, end, market))
            return _pykrx_frame()

        df = pykrx_flows.market_flows("KOSPI", end=date(2026, 11, 30), fetch=fetch)
        assert calls == [("20261016", "20261130", "KOSPI")]
        assert df["foreign"].iloc[-1] == 3000.0
        assert df["institution"].iloc[-1] == -1000.0
        assert df["individual"].iloc[-1] == -2000.0

    def test_empty_response_raises(self):
        with self.assertRaises(pykrx_flows.PykrxError):
            pykrx_flows.market_flows("KOSPI", fetch=lambda *a: pd.DataFrame())

    def test_has_credentials(self):
        with mock.patch.dict(os.environ, {"KRX_ID": "", "KRX_PW": ""}):
            assert not pykrx_flows.has_credentials()
        with mock.patch.dict(os.environ, {"KRX_ID": "u", "KRX_PW": "p"}):
            assert pykrx_flows.has_credentials()

    def test_generator_loads_both_markets(self):
        import generate_kr_dashboard as gen

        def fetch(start, end, market):
            return _pykrx_frame(foreign=300_000_000_000 if market == "KOSPI" else -50_000_000_000)

        with tempfile.TemporaryDirectory() as d:
            flows = gen.load_flows_pykrx(fetch=fetch, marker=Path(d) / "m", env_file=Path(d) / ".env")
        assert set(flows) == {"KOSPI", "KOSDAQ"}
        assert flows["KOSPI"]["source"] == "pykrx"
        assert flows["KOSDAQ"]["foreign"]["today"] == -500.0

    def test_generator_skips_failed_market(self):
        import generate_kr_dashboard as gen

        def fetch(start, end, market):
            return _pykrx_frame() if market == "KOSPI" else pd.DataFrame()

        with tempfile.TemporaryDirectory() as d:
            flows = gen.load_flows_pykrx(fetch=fetch, marker=Path(d) / "m", env_file=Path(d) / ".env")
        assert set(flows) == {"KOSPI"}

    def test_csv_fills_markets_without_credentials(self):
        import generate_kr_dashboard as gen

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "kospi.csv"
            _krx_raw().to_csv(path, index=False, encoding="utf-8-sig")
            args = argparse.Namespace(flows_source="auto", flows_kospi=path,
                                      flows_kosdaq=Path(d) / "none.csv", flows_unit="auto")
            with mock.patch.dict(os.environ, {"KRX_ID": "", "KRX_PW": ""}):
                flows = gen.load_flows(args)
        assert set(flows) == {"KOSPI"}
        assert flows["KOSPI"]["source"] == "csv"

    def test_render_shows_source(self):
        payload = TestRender()._payload()
        payload["flows"] = {"KOSPI": {**flow_summary(normalize_flows(_krx_raw())), "source": "pykrx"}}
        assert "출처: KRX 정보데이터시스템 (pykrx)" in render_markdown(payload, lang="ko")
        assert "source: KRX data system (pykrx)" in render_markdown(payload, lang="en")

    def test_login_failure_stops_and_blocks_until_env_changes(self):
        import time

        import generate_kr_dashboard as gen

        calls = []

        def fetch(start, end, market):
            calls.append(market)
            raise pykrx_flows.PykrxLoginError("login failed")

        with tempfile.TemporaryDirectory() as d:
            marker, env = Path(d) / "cache" / "m", Path(d) / ".env"
            env.write_text("KRX_ID=x\n", encoding="utf-8")
            old = time.time() - 60
            os.utime(env, (old, old))
            assert gen.load_flows_pykrx(fetch=fetch, marker=marker, env_file=env) == {}
            assert calls == ["KOSPI"]  # no second market after a login failure
            assert marker.is_file()
            assert pykrx_flows.login_blocked(marker, env)
            assert gen.load_flows_pykrx(fetch=fetch, marker=marker, env_file=env) == {}
            assert calls == ["KOSPI"]  # blocked: no new attempt
            os.utime(env, (time.time() + 5, time.time() + 5))  # credentials edited
            assert not pykrx_flows.login_blocked(marker, env)


# ---------------------------------------------------------------------------
# Flow date synced to the index as-of date
# ---------------------------------------------------------------------------


def _pykrx_frame_until(end: str, n: int = 25) -> pd.DataFrame:
    idx = pd.Index(pd.bdate_range(end=end, periods=n), name="날짜")
    vals = np.arange(1, n + 1, dtype=float) * 1e9  # day k -> k * 10억원
    return pd.DataFrame(
        {"기관합계": -vals, "기타법인": 0.0, "개인": -vals, "외국인합계": vals, "전체": 0.0}, index=idx
    )


class TestFlowAsOfSync(unittest.TestCase):
    def test_clip_flows_drops_rows_after_as_of(self):
        from kr_market.flows import clip_flows

        df = normalize_flows(_pykrx_frame_until("2026-12-02").reset_index(), unit="won")
        clipped = clip_flows(df, date(2026, 12, 1))
        assert clipped.index[-1] == pd.Timestamp("2026-12-01")
        assert len(clipped) == len(df) - 1
        assert clip_flows(df, None).equals(df)

    def test_market_as_of_uses_kospi_last_date(self):
        import generate_kr_dashboard as gen

        kospi = pd.DataFrame({"Close": [1.0, 2.0]}, index=pd.to_datetime(["2026-11-30", "2026-12-01"]))
        closes = pd.DataFrame({"A": [1.0]}, index=pd.to_datetime(["2026-12-02"]))
        assert gen.market_as_of({"indices": {"KOSPI": kospi}, "closes": closes}) == date(2026, 12, 1)
        assert gen.market_as_of({"indices": {}, "closes": closes}) == date(2026, 12, 2)

    def test_pykrx_flows_end_at_index_date(self):
        import generate_kr_dashboard as gen

        ends = []

        def fetch(start, end, market):
            ends.append(end)
            return _pykrx_frame_until("2026-12-02")  # source already has the newer day

        with tempfile.TemporaryDirectory() as d:
            flows = gen.load_flows_pykrx(
                fetch=fetch, marker=Path(d) / "m", env_file=Path(d) / ".env", as_of=date(2026, 12, 1)
            )
        assert ends == ["20261201", "20261201"]
        assert flows["KOSPI"]["as_of"] == "2026-12-01"
        assert flows["KOSPI"]["foreign"]["today"] == 240.0  # day 24 of 25 -> 240억원

    def test_csv_flows_clipped_to_index_date(self):
        import generate_kr_dashboard as gen

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "kospi.csv"
            _pykrx_frame_until("2026-12-02").reset_index().to_csv(path, index=False, encoding="utf-8-sig")
            args = argparse.Namespace(flows_source="csv", flows_kospi=path,
                                      flows_kosdaq=Path(d) / "none.csv", flows_unit="won")
            flows = gen.load_flows(args, as_of=date(2026, 12, 1))
        assert flows["KOSPI"]["as_of"] == "2026-12-01"

    def test_payload_has_no_stale_warning_after_sync(self):
        payload = TestRender()._payload()
        df = normalize_flows(_pykrx_frame_until(payload["as_of"]).reset_index(), unit="won")
        payload["flows"] = {"KOSPI": flow_summary(df)}
        assert "수급 기준일이 지수 기준일" not in render_markdown(payload, lang="ko")


# ---------------------------------------------------------------------------
# Advance/decline counts and 20-day ADR (등락비율)
# ---------------------------------------------------------------------------


class TestAdvanceDecline(unittest.TestCase):
    def _chg(self, n=25, adv=3, dec=2, unch=1):
        cols = [f"{i:06d}" for i in range(adv + dec + unch)]
        row = [1.0] * adv + [-1.0] * dec + [0.0] * unch
        return pd.DataFrame([row] * n, index=_dates(n), columns=cols)

    def test_counts_and_adr(self):
        from kr_market.analysis import advance_decline

        ad = advance_decline(self._chg())
        assert (ad["advancers"], ad["decliners"], ad["unchanged"]) == (3, 2, 1)
        assert ad["adr_20"] == 150.0  # 60 / 40 * 100
        assert ad["adv_20"] == 60 and ad["dec_20"] == 40
        assert ad["zone"] == "overheated"

    def test_halted_names_not_counted(self):
        from kr_market.analysis import advance_decline

        chg = self._chg(adv=1, dec=1, unch=0)
        chg.iloc[-1, 0] = np.nan  # halted on the last day
        ad = advance_decline(chg)
        assert (ad["advancers"], ad["decliners"]) == (0, 1)

    def test_zones(self):
        from kr_market.analysis import adr_zone

        assert adr_zone(130) == "overheated"
        assert adr_zone(100) == "neutral"
        assert adr_zone(70) == "oversold"
        assert adr_zone(None) is None

    def test_short_history_returns_none_adr(self):
        from kr_market.analysis import advance_decline

        ad = advance_decline(self._chg(n=10))
        assert ad["adr_20"] is None
        assert ad["advancers"] == 3

    def test_render_ad_table(self):
        from kr_market.analysis import advance_decline

        payload = TestRender()._payload()
        payload["advance_decline"] = {"KOSPI": advance_decline(self._chg()), "KOSDAQ": advance_decline(self._chg())}
        md = render_markdown(payload, lang="ko")
        assert "상승·하락 종목 수와 20일 ADR" in md
        assert "| KOSPI | 3 | 2 | 1 | 150.0 |" in md
        assert "과열" in md


class TestPykrxImportFailure(unittest.TestCase):
    def test_network_error_at_import_disables_pykrx(self):
        def boom():
            raise TimeoutError("KRX login timed out")

        with mock.patch.object(pykrx_flows, "_import_stock", boom):
            assert pykrx_flows._pykrx_fetch() is None


# ---------------------------------------------------------------------------
# KRX data system: foreign KOSPI200 futures + program (non-arbitrage) flows
# ---------------------------------------------------------------------------

from kr_market import krx_mdc  # noqa: E402


def _fut_rows(kind: str, days: list[str]) -> list[dict]:
    """MDCSTAT13102 daily rows, newest first; foreign (A12) = +100 contracts / +10억원 per day."""
    out = []
    for i, d in enumerate(reversed(days)):
        f = 100 if kind == "QTY" else 1_000_000_000
        out.append({"TRD_DD": d.replace("-", "/"), "A07": f"{-f:,}", "A08": "0", "A09": "0",
                    "A12": f"{f:,}", "AMT_OR_QTY": "0"})
    return out


def _prog_rows(nonarb_eok: float) -> list[dict]:
    v = int(nonarb_eok * 1e8)
    return [
        {"ITM_TP_NM": "차익", "NETBID_TRDVAL": "-1,000,000,000"},
        {"ITM_TP_NM": "비차익", "NETBID_TRDVAL": f"{v:,}"},
        {"ITM_TP_NM": "전체", "NETBID_TRDVAL": f"{v - 1_000_000_000:,}"},
    ]


class TestKrxMdc(unittest.TestCase):
    days = [d.date().isoformat() for d in pd.bdate_range(end="2026-12-02", periods=25)]

    def test_futures_frame_parses_units_and_order(self):
        df = krx_mdc.futures_frame(_fut_rows("QTY", self.days), _fut_rows("AMT", self.days))
        assert df.index.is_monotonic_increasing
        assert df.index[-1] == pd.Timestamp("2026-12-02")
        assert df["foreign_qty"].iloc[-1] == 100
        assert df["foreign_amt"].iloc[-1] == 10.0  # 억원

    def test_futures_summary(self):
        df = krx_mdc.futures_frame(_fut_rows("QTY", self.days), _fut_rows("AMT", self.days))
        s = krx_mdc.futures_summary(df)
        assert s["as_of"] == "2026-12-02"
        assert s["qty"] == {"today": 100.0, "sum_5d": 500.0, "sum_20d": 2000.0, "streak": 25}
        assert s["amt"]["sum_5d"] == 50.0

    def test_fetch_futures_requests_regular_session_range(self):
        calls = []

        def post(params):
            calls.append(params)
            return {"output": _fut_rows(params["prtType"], self.days)}

        df = krx_mdc.fetch_futures(post, date(2026, 12, 2))
        assert {c["prtType"] for c in calls} == {"QTY", "AMT"}
        assert all(c["isuCd"] == krx_mdc.KOSPI200_FUTURES for c in calls)
        assert all(c["aggBasTpCd"] == "0" and c["endDd"] == "20261202" for c in calls)
        assert len(df) == 25

    def test_program_cache_skips_cached_days_but_not_today(self):
        calls = []

        def post(params):
            calls.append((params["mktId"], params["strtDd"]))
            return {"output": _prog_rows(100.0)}

        with tempfile.TemporaryDirectory() as d:
            days = [date(2026, 12, 1), date(2026, 12, 2)]
            krx_mdc.fetch_program(post, "STK", days, cache_dir=Path(d), today=date(2026, 12, 2))
            assert len(calls) == 2
            df = krx_mdc.fetch_program(post, "STK", days, cache_dir=Path(d), today=date(2026, 12, 2))
            assert len(calls) == 3  # only 12-02 (today, not final) is fetched again
        assert df["nonarb"].iloc[-1] == 100.0
        assert df["arb"].iloc[-1] == -10.0

    def test_program_empty_day_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            df = krx_mdc.fetch_program(lambda p: {"output": []}, "KSQ", [date(2026, 11, 29)],
                                       cache_dir=Path(d), today=date(2026, 12, 2))
        assert df.empty

    def test_program_summary(self):
        idx = pd.bdate_range(end="2026-12-02", periods=25)
        df = pd.DataFrame({"nonarb": [-50.0] * 20 + [100.0] * 5, "arb": 0.0, "total": 0.0}, index=idx)
        s = krx_mdc.program_summary(df)
        assert s["nonarb"] == {"today": 100.0, "sum_5d": 500.0, "sum_20d": -250.0, "streak": 5}

    def test_generator_derivatives_synced_and_safe(self):
        import generate_kr_dashboard as gen

        def post(params):
            if params["bld"].endswith("13102"):
                return {"output": _fut_rows(params["prtType"], self.days)}
            return {"output": _prog_rows(10.0)}

        with tempfile.TemporaryDirectory() as d:
            out = gen.load_derivative_flows(post, as_of=date(2026, 12, 1), cache_dir=Path(d))
            assert out["futures"]["as_of"] == "2026-12-01"
            assert set(out["program"]) == {"KOSPI", "KOSDAQ"}
            assert out["program"]["KOSPI"]["as_of"] == "2026-12-01"

            def boom(params):
                raise krx_mdc.MdcError("down")

        with tempfile.TemporaryDirectory() as d2:  # fresh cache: nothing to fall back on
            assert gen.load_derivative_flows(boom, as_of=date(2026, 12, 1), cache_dir=Path(d2)) == {}

    def test_render_derivative_tables(self):
        df = krx_mdc.futures_frame(_fut_rows("QTY", self.days), _fut_rows("AMT", self.days))
        idx = pd.bdate_range(end="2026-12-02", periods=25)
        prog = pd.DataFrame({"nonarb": 100.0, "arb": -10.0, "total": 90.0}, index=idx)
        payload = TestRender()._payload()
        payload["derivatives"] = {
            "futures": krx_mdc.futures_summary(df),
            "program": {"KOSPI": krx_mdc.program_summary(prog), "KOSDAQ": krx_mdc.program_summary(prog)},
        }
        md = render_markdown(payload, lang="ko")
        assert "외국인 KOSPI200 선물 순매수 (정규장)" in md
        assert "| 계약 | +100 | +500 | +2,000 | 25일 순매수 |" in md
        assert "프로그램 비차익 순매수 (억원)" in md
        assert "| KOSPI | +100 | +500 | +2,000 | 25일 순매수 | -10 |" in md


class TestVcpPinnedIntraday(unittest.TestCase):
    """A stock pinned near an event price (tender offer / merger) after a gap."""

    def _pinned(self) -> pd.DataFrame:
        df = _vcp_like_ohlcv()
        rng = np.random.default_rng(1)
        close = 99 * (1 + rng.normal(0, 0.006, 20))  # closes still drift ~0.6%/day
        df.iloc[-20:, df.columns.get_loc("Close")] = close
        df.iloc[-20:, df.columns.get_loc("Open")] = close
        df.iloc[-20:, df.columns.get_loc("High")] = close * 1.0015  # but intraday range ~0.3%
        df.iloc[-20:, df.columns.get_loc("Low")] = close * 0.9985
        return df

    def test_close_volatility_alone_does_not_catch_it(self):
        from kr_market.analysis import MIN_DAILY_VOL

        rets = self._pinned()["Close"].pct_change().iloc[-10:]
        assert rets.std() >= MIN_DAILY_VOL

    def test_tiny_intraday_range_excluded(self):
        res = vcp_candidates({"PINNED": self._pinned(), "GOOD": _vcp_like_ohlcv()})
        tickers = [r["ticker"] for r in res]
        assert "PINNED" not in tickers
        assert "GOOD" in tickers
