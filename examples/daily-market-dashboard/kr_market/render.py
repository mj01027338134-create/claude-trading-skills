"""Markdown rendering for the Korean market dashboard (ko / en)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

_L: dict[str, dict[str, str]] = {
    "ko": {
        "title": "한국 시장 데일리 대시보드",
        "as_of": "기준일(최근 거래일)",
        "summary": "한눈에 보기",
        "item": "항목",
        "value": "값",
        "state": "상태",
        "kospi_regime": "KOSPI 추세",
        "kosdaq_regime": "KOSDAQ 추세",
        "breadth": "시장 폭 종합",
        "exposure": "권장 주식 비중(참고)",
        "indices": "지수 추세",
        "col_index": "지수",
        "col_last": "종가",
        "col_trend": "추세 점수",
        "col_52w": "52주 고점 대비",
        "macro": "환율 · 해외 지표",
        "col_asset": "지표",
        "breadth_title": "시장 폭 (유니버스 {n}종목)",
        "above20": "20일선 위 비율",
        "above50": "50일선 위 비율",
        "above200": "200일선 위 비율",
        "advdec": "상승 / 하락 종목",
        "hilo": "52주 신고가 / 신저가",
        "sectors": "업종 강도 (20일 수익률 순)",
        "col_sector": "업종",
        "col_n": "종목수",
        "col_above50": "50일선 위",
        "top": "강세 업종",
        "bottom": "약세 업종",
        "no_sectors": "업종 데이터가 없습니다.",
        "vcp": "VCP 후보 종목 (추세 템플릿 + 변동성 수축)",
        "col_name": "종목",
        "col_score": "점수",
        "col_pivot": "피벗",
        "col_dist": "피벗 거리",
        "col_contr": "변동성 수축비",
        "no_vcp": "VCP 후보 종목이 없습니다.",
        "missing": "데이터 미수신 종목",
        "bullish": "강세",
        "neutral": "중립",
        "bearish": "약세",
        "strong": "과열권(Strong)",
        "healthy": "건강(Healthy)",
        "neutral_z": "중립(Neutral)",
        "weak": "약세(Weak)",
        "weak_extreme": "극단적 약세(Weak Extreme)",
        "note": (
            "데이터: Yahoo Finance(yfinance), 지연·누락 가능. 유니버스는 대형·중형주 샘플이며 "
            "공식 지수 구성종목이 아닙니다. 권장 비중은 지수 추세와 시장 폭으로 계산한 기계적 "
            "참고치이며 투자 권유가 아닙니다."
        ),
        "generated_at": "생성 시각",
        "note_krx": (
            "데이터: KRX Open API(전 종목 보통주, 우선주·스팩·관리종목 제외, 액면분할 등 수정주가 반영), "
            "익영업일 공개라 당일 데이터는 다음 날 반영됩니다. 업종 강도는 큐레이션한 샘플 종목 기준입니다. "
            "권장 비중은 지수 추세와 시장 폭으로 계산한 기계적 참고치이며 투자 권유가 아닙니다."
        ),
        "tiers": "시가총액 규모별 (중앙값)",
        "col_tier": "구분",
        "deriv_title": "선물·프로그램 수급",
        "fut_title": "외국인 KOSPI200 선물 순매수 (정규장)",
        "col_unit": "단위",
        "contracts": "계약",
        "amount_eok": "금액(억원)",
        "prog_title": "프로그램 비차익 순매수 (억원)",
        "col_arb_today": "차익 당일",
        "deriv_note": "출처: KRX 정보데이터시스템 · 기준일 {d} · 선물은 주간 정규장 기준(야간 제외), 프로그램은 KOSPI=유가증권·KOSDAQ=코스닥 시장.",
        "ad_title": "상승·하락 종목 수와 20일 ADR (보통주 기준)",
        "col_market": "시장",
        "col_adv": "상승",
        "col_dec": "하락",
        "col_unch": "보합",
        "col_adr": "ADR(20일)",
        "col_adr_zone": "판정",
        "overheated": "🔴 과열 (≥120)",
        "oversold": "🟢 침체 (≤75)",
        "ad_note": "ADR = 최근 20거래일 상승 종목 수 합 ÷ 하락 종목 수 합 × 100.",
        "large": "대형주 (상위 100)",
        "mid": "중형주 (101~300위)",
        "small": "소형주 (300위 밖)",
        "source_krx": "데이터: KRX Open API (전 종목, 익영업일 공개) · 환율/해외: Yahoo Finance",
        "source_yahoo": "데이터: Yahoo Finance (대형·중형주 샘플)",
        "index_fallback": "⚠️ KRX 지수 서비스 차단으로 지수는 Yahoo 사용",
        "ftd": "FTD (팔로스루 데이) 판정",
        "ftd_summary": "FTD 상태",
        "col_state": "상태",
        "col_status": "시장 상태",
        "col_low": "스윙 저점",
        "col_day1": "반등 1일차",
        "col_rally_day": "반등 일차",
        "col_ftd": "FTD",
        "quality": "FTD 품질 점수",
        "post_dd": "FTD 이후 분배일",
        "dual": "KOSPI·KOSDAQ 동시 확인",
        "ftd_note": (
            "ftd-detector 스킬의 O'Neil식 상태 기계를 KOSPI(주)·KOSDAQ(보조)에 그대로 적용. "
            "품질 점수는 검증되지 않은 기술적 휴리스틱이며 성공 확률이 아닙니다."
        ),
        "ftd_error": "FTD 판정 불가",
        "flows": "투자자별 수급 (순매수, 억원)",
        "col_investor": "투자자",
        "col_today": "당일",
        "col_5d": "5일 누적",
        "col_20d": "20일 누적",
        "col_streak": "연속",
        "foreign": "외국인",
        "institution": "기관",
        "individual": "개인",
        "buy_days": "{n}일 순매수",
        "sell_days": "{n}일 순매도",
        "flows_as_of": "수급 기준일",
        "flows_stale": "⚠️ 수급 기준일이 지수 기준일({d})과 다릅니다.",
        "smart_money_buying": "🟢 외국인·기관 5일 동반 순매수",
        "smart_money_selling": "🔴 외국인·기관 5일 동반 순매도",
        "mixed": "🟡 외국인·기관 엇갈림",
        "flows_src_pykrx": "출처: KRX 정보데이터시스템 (pykrx)",
        "flows_src_csv": "출처: CSV",
        "no_flows": (
            "수급 데이터 없음. `pip install pykrx` 후 `.env`에 KRX 정보데이터시스템 계정"
            "(`KRX_ID`, `KRX_PW`)을 넣으면 자동 수집됩니다. 또는 투자자별 거래실적(일별추이) CSV를 "
            "`flows/kospi.csv`, `flows/kosdaq.csv`로 저장하세요."
        ),
    },
    "en": {
        "title": "Korea Market Daily Dashboard",
        "as_of": "As of (last trading day)",
        "summary": "At a Glance",
        "item": "Item",
        "value": "Value",
        "state": "State",
        "kospi_regime": "KOSPI trend",
        "kosdaq_regime": "KOSDAQ trend",
        "breadth": "Breadth composite",
        "exposure": "Suggested equity exposure (reference)",
        "indices": "Index Trend",
        "col_index": "Index",
        "col_last": "Close",
        "col_trend": "Trend score",
        "col_52w": "vs 52w high",
        "macro": "FX & Global",
        "col_asset": "Asset",
        "breadth_title": "Market Breadth (universe of {n})",
        "above20": "% above 20DMA",
        "above50": "% above 50DMA",
        "above200": "% above 200DMA",
        "advdec": "Advancers / Decliners",
        "hilo": "52w highs / lows",
        "sectors": "Sector Strength (by 20D return)",
        "col_sector": "Sector",
        "col_n": "N",
        "col_above50": "> 50DMA",
        "top": "Leading",
        "bottom": "Lagging",
        "no_sectors": "No sector data.",
        "vcp": "VCP Candidates (trend template + contraction)",
        "col_name": "Name",
        "col_score": "Score",
        "col_pivot": "Pivot",
        "col_dist": "Pivot dist",
        "col_contr": "Contraction",
        "no_vcp": "No VCP candidates found.",
        "missing": "Tickers without data",
        "bullish": "Bullish",
        "neutral": "Neutral",
        "bearish": "Bearish",
        "strong": "Strong",
        "healthy": "Healthy",
        "neutral_z": "Neutral",
        "weak": "Weak",
        "weak_extreme": "Weak Extreme",
        "note": (
            "Data: Yahoo Finance (yfinance); may be delayed or incomplete. The universe is a sample of "
            "large/mid caps, not an official index. Exposure is a mechanical reference from trend and "
            "breadth, not investment advice."
        ),
        "generated_at": "Generated at",
        "note_krx": (
            "Data: KRX Open API (all listed common stocks; preferreds/SPACs/administrative issues excluded; "
            "split-adjusted), published the next business day. Sector strength uses the curated sample. "
            "Exposure is a mechanical reference from trend and breadth, not investment advice."
        ),
        "tiers": "By Market-Cap Tier (median)",
        "col_tier": "Tier",
        "deriv_title": "Futures and Program Flows",
        "fut_title": "Foreign KOSPI200 futures net buying (regular session)",
        "col_unit": "Unit",
        "contracts": "Contracts",
        "amount_eok": "KRW 100M",
        "prog_title": "Program non-arbitrage net buying (KRW 100M)",
        "col_arb_today": "Arbitrage today",
        "deriv_note": "Source: KRX data system · as of {d} · futures: regular day session (night excluded).",
        "ad_title": "Advancers / Decliners and 20-day ADR (common stocks)",
        "col_market": "Market",
        "col_adv": "Up",
        "col_dec": "Down",
        "col_unch": "Flat",
        "col_adr": "ADR (20D)",
        "col_adr_zone": "Reading",
        "overheated": "🔴 Overheated (≥120)",
        "oversold": "🟢 Oversold (≤75)",
        "ad_note": "ADR = 20-session sum of advancers ÷ sum of decliners × 100.",
        "large": "Large (top 100)",
        "mid": "Mid (101-300)",
        "small": "Small (rest)",
        "source_krx": "Data: KRX Open API (all listed stocks, published next business day) · FX/global: Yahoo Finance",
        "source_yahoo": "Data: Yahoo Finance (large/mid-cap sample)",
        "index_fallback": "⚠️ KRX index service blocked; indices from Yahoo",
        "ftd": "Follow-Through Day",
        "ftd_summary": "FTD state",
        "col_state": "State",
        "col_status": "Market status",
        "col_low": "Swing low",
        "col_day1": "Rally day 1",
        "col_rally_day": "Rally day",
        "col_ftd": "FTD",
        "quality": "FTD quality score",
        "post_dd": "Post-FTD distribution days",
        "dual": "KOSPI + KOSDAQ dual confirmation",
        "ftd_note": (
            "ftd-detector's O'Neil-style state machine applied to KOSPI (primary) and KOSDAQ "
            "(secondary). Quality score is an uncalibrated heuristic, not a probability."
        ),
        "ftd_error": "FTD unavailable",
        "flows": "Investor Flows (net buy, KRW 100M)",
        "col_investor": "Investor",
        "col_today": "Today",
        "col_5d": "5D sum",
        "col_20d": "20D sum",
        "col_streak": "Streak",
        "foreign": "Foreign",
        "institution": "Institution",
        "individual": "Individual",
        "buy_days": "{n}d buying",
        "sell_days": "{n}d selling",
        "flows_as_of": "Flows as of",
        "flows_stale": "⚠️ Flow date differs from index date ({d}).",
        "smart_money_buying": "🟢 Foreign + institutions net buying (5D)",
        "smart_money_selling": "🔴 Foreign + institutions net selling (5D)",
        "mixed": "🟡 Foreign / institutions mixed",
        "flows_src_pykrx": "source: KRX data system (pykrx)",
        "flows_src_csv": "source: CSV",
        "no_flows": (
            "No flow data. Run `pip install pykrx` and set a KRX data-system login "
            "(`KRX_ID`, `KRX_PW`) in `.env` to collect it automatically, or save the KRX "
            "investor-trend daily CSV as `flows/kospi.csv` / `flows/kosdaq.csv`."
        ),
    },
}


def _l(lang: str, key: str) -> str:
    return _L.get(lang, _L["ko"]).get(key, key)


def _streak_text(L, st: int) -> str:
    if st > 0:
        return L("buy_days").format(n=st)
    if st < 0:
        return L("sell_days").format(n=-st)
    return "–"


def _fmt(v: Any, digits: int = 2, signed: bool = False, suffix: str = "") -> str:
    if v is None:
        return "N/A"
    if isinstance(v, (int, float)):
        return f"{v:+,.{digits}f}{suffix}" if signed else f"{v:,.{digits}f}{suffix}"
    return str(v)


def _regime(lang: str, regime: str) -> str:
    icon = {"bullish": "🟢", "neutral": "🟡", "bearish": "🔴"}.get(regime, "")
    return f"{icon} {_l(lang, regime)}"


_FTD_STATE = {
    "ko": {
        "NO_SIGNAL": "⚪ 신호 없음",
        "CORRECTION": "🔴 조정 중",
        "RALLY_ATTEMPT": "🟠 반등 시도",
        "FTD_WINDOW": "🟡 FTD 대기(4~10일차)",
        "FTD_CONFIRMED": "🟢 FTD 확인",
        "UPTREND_RESUMED": "🟢 신고가 회복(상승 복귀)",
        "RALLY_FAILED": "🔴 반등 실패",
        "FTD_INVALIDATED": "🔴 FTD 무효화",
        "confirmed_uptrend": "상승 추세 확인",
        "uptrend_under_pressure": "압력받는 상승 추세",
        "market_in_correction": "조정장",
        "Strong FTD": "강한 FTD",
        "Moderate FTD": "보통 FTD",
        "Weak FTD": "약한 FTD",
        "Very weak FTD": "매우 약한 FTD",
        "FTD under pressure": "압력받는 FTD",
        "Failed/Invalidated": "실패/무효화",
        "No FTD": "FTD 없음",
    },
    "en": {
        "NO_SIGNAL": "⚪ No signal",
        "CORRECTION": "🔴 Correction",
        "RALLY_ATTEMPT": "🟠 Rally attempt",
        "FTD_WINDOW": "🟡 FTD window (day 4-10)",
        "FTD_CONFIRMED": "🟢 FTD confirmed",
        "UPTREND_RESUMED": "🟢 Uptrend resumed (new high)",
        "RALLY_FAILED": "🔴 Rally failed",
        "FTD_INVALIDATED": "🔴 FTD invalidated",
        "confirmed_uptrend": "Confirmed uptrend",
        "uptrend_under_pressure": "Uptrend under pressure",
        "market_in_correction": "Market in correction",
    },
}


def _fs(lang: str, key: Any) -> str:
    if key is None:
        return "–"
    return _FTD_STATE.get(lang, {}).get(key, str(key))


def _zone(lang: str, zone: str) -> str:
    key = "neutral_z" if zone == "neutral" else zone
    return _l(lang, key)


def render_markdown(p: dict[str, Any], lang: str = "ko") -> str:
    L = lambda k: _l(lang, k)  # noqa: E731
    out: list[str] = [f"# {L('title')}  {p['as_of']}", ""]
    if p.get("source") in ("krx", "yahoo"):
        src = L("source_" + p["source"])
        if p["source"] == "krx" and p.get("index_source") == "yahoo":
            src += " · " + L("index_fallback")
        out += [f"<sub>{src}</sub>", ""]
    idx = p.get("indices", {})
    br = p.get("breadth") or {}

    # --- Summary ---
    out += [f"## {L('summary')}", "", f"| {L('item')} | {L('value')} | {L('state')} |", "|---|---:|---|"]
    for key, name in (("kospi_regime", "KOSPI"), ("kosdaq_regime", "KOSDAQ")):
        t = idx.get(name)
        if t:
            out.append(f"| {L(key)} | {t['score']}/5 | {_regime(lang, t['regime'])} |")
    if br:
        out.append(f"| {L('breadth')} | {_fmt(br['composite'], 1)} | {_zone(lang, br['zone'])} |")
    ftd = p.get("ftd") or {}
    if ftd and not ftd.get("error"):
        q = ftd.get("quality_score")
        q_txt = q if q is not None else "–"
        out.append(f"| {L('ftd_summary')} | {q_txt}/100 | {_fs(lang, ftd.get('combined_state'))} |")
    fl = (p.get("flows") or {}).get("KOSPI")
    if fl:
        out.append(f"| KOSPI {L('foreign')} 5D | {_fmt(fl['foreign']['sum_5d'], 0, True)} | {L(fl['bias'])} |")
    if p.get("exposure"):
        lo, hi = p["exposure"]
        out.append(f"| {L('exposure')} | {lo}–{hi}% | |")
    out.append("")

    # --- Indices ---
    out += [
        f"## {L('indices')}",
        "",
        f"| {L('col_index')} | {L('col_last')} | 1D | 5D | 20D | {L('col_52w')} | MA50 | MA200 | {L('col_trend')} |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, t in idx.items():
        out.append(
            f"| {name} | {_fmt(t['last'])} | {_fmt(t['chg_1d'], signed=True, suffix='%')} "
            f"| {_fmt(t['chg_5d'], signed=True, suffix='%')} | {_fmt(t['chg_20d'], signed=True, suffix='%')} "
            f"| {_fmt(t['dist_52w_high'], signed=True, suffix='%')} | {_fmt(t['ma50'])} | {_fmt(t['ma200'])} "
            f"| {t['score']}/5 {_regime(lang, t['regime'])} |"
        )
    out.append("")

    # --- Macro ---
    macro = p.get("macro") or {}
    if macro:
        out += [f"## {L('macro')}", "", f"| {L('col_asset')} | {L('col_last')} | 1D | 20D |", "|---|---:|---:|---:|"]
        for name, m in macro.items():
            out.append(
                f"| {name} | {_fmt(m['last'])} | {_fmt(m['chg_1d'], signed=True, suffix='%')} "
                f"| {_fmt(m['chg_20d'], signed=True, suffix='%')} |"
            )
        out.append("")

    # --- FTD ---
    out += [f"## {L('ftd')}", ""]
    if ftd.get("error"):
        out += [f"*{L('ftd_error')}: {ftd['error']}*", ""]
    elif ftd:
        status = f" — {_fs(lang, ftd.get('market_status'))}" if ftd.get("market_status") else ""
        out += [
            f"- **{L('ftd_summary')}**: {_fs(lang, ftd.get('combined_state'))}{status}",
            f"- **{L('quality')}**: {ftd.get('quality_score', '–')}/100 ({_fs(lang, ftd.get('signal'))})",
        ]
        if ftd.get("dual_confirmation"):
            out.append(f"- **{L('dual')}** ✅")
        if ftd.get("post_ftd_distribution") is not None and ftd.get("combined_state") == "FTD_CONFIRMED":
            out.append(f"- **{L('post_dd')}**: {ftd['post_ftd_distribution']}")
        out += [
            "",
            f"| {L('col_index')} | {L('col_state')} | {L('col_status')} | {L('col_low')} | {L('col_day1')} "
            f"| {L('col_rally_day')} | {L('col_ftd')} |",
            "|---|---|---|---|---|--:|---|",
        ]
        for name, key in (("KOSPI", "kospi"), ("KOSDAQ", "kosdaq")):
            a = ftd.get(key) or {}
            if a.get("swing_low_price"):
                low = (
                    f"{_fmt(a['swing_low_price'])} ({a['swing_low_date']}, "
                    f"{_fmt(a['swing_decline_pct'], 1, True, '%')})"
                )
            else:
                low = "–"
            if a.get("ftd_date"):
                ftd_cell = f"{a['ftd_date']} ({_fmt(a['ftd_gain_pct'], 2, True, '%')}, D{a['ftd_day']})"
            else:
                ftd_cell = "–"
            out.append(
                f"| {name} | {_fs(lang, a.get('state'))} | {_fs(lang, a.get('market_status'))} | {low} "
                f"| {a.get('day1_date') or '–'} | {a.get('rally_day') or '–'} | {ftd_cell} |"
            )
        out += ["", f"<sub>{L('ftd_note')}</sub>", ""]

    # --- Flows ---
    flows = p.get("flows") or {}
    out += [f"## {L('flows')}", ""]
    if flows:
        for market, f in flows.items():
            out += [
                f"**{market}** — {L(f['bias'])} · {L('flows_as_of')} {f['as_of']}"
                + (f" · {L('flows_src_' + f['source'])}" if f.get("source") in ("pykrx", "csv") else ""),
                "",
                f"| {L('col_investor')} | {L('col_today')} | {L('col_5d')} | {L('col_20d')} | {L('col_streak')} |",
                "|---|--:|--:|--:|---|",
            ]
            for key in ("foreign", "institution", "individual"):
                v = f[key]
                st = v["streak"]
                if st > 0:
                    streak = L("buy_days").format(n=st)
                elif st < 0:
                    streak = L("sell_days").format(n=-st)
                else:
                    streak = "–"
                out.append(
                    f"| {L(key)} | {_fmt(v['today'], 0, True)} | {_fmt(v['sum_5d'], 0, True)} "
                    f"| {_fmt(v['sum_20d'], 0, True)} | {streak} |"
                )
            out.append("")
            if f["as_of"] != p["as_of"]:
                out += [L("flows_stale").format(d=p["as_of"]), ""]
    else:
        out += [f"*{L('no_flows')}*", ""]

    # --- Futures + program flows ---
    der = p.get("derivatives") or {}
    if der:
        out += [f"## {L('deriv_title')}", ""]
        fut = der.get("futures")
        if fut:
            out += [
                f"**{L('fut_title')}**",
                "",
                f"| {L('col_unit')} | {L('col_today')} | {L('col_5d')} | {L('col_20d')} | {L('col_streak')} |",
                "|---|--:|--:|--:|---|",
            ]
            for key, label in (("qty", L("contracts")), ("amt", L("amount_eok"))):
                v = fut[key]
                out.append(
                    f"| {label} | {_fmt(v['today'], 0, True)} | {_fmt(v['sum_5d'], 0, True)} "
                    f"| {_fmt(v['sum_20d'], 0, True)} | {_streak_text(L, v['streak'])} |"
                )
            out.append("")
        prog = der.get("program") or {}
        if prog:
            out += [
                f"**{L('prog_title')}**",
                "",
                f"| {L('col_market')} | {L('col_today')} | {L('col_5d')} | {L('col_20d')} "
                f"| {L('col_streak')} | {L('col_arb_today')} |",
                "|---|--:|--:|--:|---|--:|",
            ]
            for market, v in prog.items():
                n = v["nonarb"]
                out.append(
                    f"| {market} | {_fmt(n['today'], 0, True)} | {_fmt(n['sum_5d'], 0, True)} "
                    f"| {_fmt(n['sum_20d'], 0, True)} | {_streak_text(L, n['streak'])} "
                    f"| {_fmt(v['arb_today'], 0, True)} |"
                )
            out.append("")
        d = (fut or {}).get("as_of") or next(iter(prog.values()), {}).get("as_of", "")
        out += [f"<sub>{L('deriv_note').format(d=d)}</sub>", ""]
        if d and d != p["as_of"]:
            out += [L("flows_stale").format(d=p["as_of"]), ""]

    # --- Breadth ---
    if br:
        out += [
            f"## {L('breadth_title').format(n=br['universe_size'])}",
            "",
            f"- **{L('breadth')}**: {_fmt(br['composite'], 1)} — {_zone(lang, br['zone'])}",
            f"- **{L('above20')}**: {_fmt(br['pct_above_ma20'], 1, suffix='%')}",
            f"- **{L('above50')}**: {_fmt(br['pct_above_ma50'], 1, suffix='%')}",
            f"- **{L('above200')}**: {_fmt(br['pct_above_ma200'], 1, suffix='%')}",
            f"- **{L('advdec')}**: {br['advancers']} / {br['decliners']}",
            f"- **{L('hilo')}**: {br['new_highs']} / {br['new_lows']}",
            "",
        ]

    # --- Advance/decline + ADR ---
    ad = p.get("advance_decline") or {}
    if ad:
        out += [
            f"## {L('ad_title')}",
            "",
            f"| {L('col_market')} | {L('col_adv')} | {L('col_dec')} | {L('col_unch')} "
            f"| {L('col_adr')} | {L('col_adr_zone')} |",
            "|---|--:|--:|--:|--:|---|",
        ]
        for market, a in ad.items():
            zone = L(a["zone"]) if a.get("zone") in ("overheated", "oversold") else ("–" if a.get("zone") is None else L("neutral"))
            out.append(
                f"| {market} | {a['advancers']} | {a['decliners']} | {a['unchanged']} "
                f"| {_fmt(a['adr_20'], 1)} | {zone} |"
            )
        out += ["", f"<sub>{L('ad_note')}</sub>", ""]

    # --- Market-cap tiers ---
    tiers = p.get("tiers") or []
    if tiers:
        out += [
            f"## {L('tiers')}",
            "",
            f"| {L('col_tier')} | {L('col_n')} | 5D | 20D | {L('col_above50')} |",
            "|---|--:|---:|---:|---:|",
        ]
        for t in tiers:
            out.append(
                f"| {L(t['tier'])} | {t['count']} | {_fmt(t['ret_5d'], signed=True, suffix='%')} "
                f"| {_fmt(t['ret_20d'], signed=True, suffix='%')} | {_fmt(t['pct_above_ma50'], 0, suffix='%')} |"
            )
        out.append("")

    # --- Sectors ---
    sectors = p.get("sectors") or []
    out += [f"## {L('sectors')}", ""]
    if sectors:
        out += [
            f"| # | {L('col_sector')} | {L('col_n')} | 5D | 20D | {L('col_above50')} |",
            "|--:|---|--:|---:|---:|---:|",
        ]
        for i, r in enumerate(sectors, 1):
            out.append(
                f"| {i} | {r['sector']} | {r['count']} | {_fmt(r['ret_5d'], signed=True, suffix='%')} "
                f"| {_fmt(r['ret_20d'], signed=True, suffix='%')} | {_fmt(r['pct_above_ma50'], 0, suffix='%')} |"
            )
        out.append("")
        if len(sectors) >= 2:
            k = min(3, len(sectors) // 2) or 1
            out.append(f"- **{L('top')}**: " + ", ".join(r["sector"] for r in sectors[:k]))
            out.append(f"- **{L('bottom')}**: " + ", ".join(r["sector"] for r in sectors[-k:][::-1]))
            out.append("")
    else:
        out += [f"*{L('no_sectors')}*", ""]

    # --- VCP ---
    vcp = p.get("vcp") or []
    out += [f"## {L('vcp')}", ""]
    if vcp:
        out += [
            f"| {L('col_name')} | {L('col_sector')} | {L('col_score')} | {L('col_last')} | {L('col_pivot')} "
            f"| {L('col_dist')} | {L('col_contr')} |",
            "|---|---|--:|--:|--:|--:|--:|",
        ]
        for r in vcp:
            out.append(
                f"| {r['name']} ({r['ticker'].split('.')[0]}) | {r['sector']} | {_fmt(r['score'], 1)} "
                f"| {_fmt(r['close'], 0)} | {_fmt(r['pivot'], 0)} | {_fmt(r['dist_pivot_pct'], 1, True, '%')} "
                f"| {_fmt(r['contraction'])} |"
            )
        out.append("")
    else:
        out += [f"*{L('no_vcp')}*", ""]

    if p.get("missing"):
        out += [f"<sub>{L('missing')}: {', '.join(p['missing'])}</sub>", ""]

    out += [
        "---",
        "",
        f"> {L('note_' + p.get('source', 'yahoo')) if p.get('source') == 'krx' else L('note')}",
        "",
        f"*{L('generated_at')} {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*",
    ]
    return "\n".join(out)
