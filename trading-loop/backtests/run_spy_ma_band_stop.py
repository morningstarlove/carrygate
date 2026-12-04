"""backtests/run_spy_ma_band_stop.py — research/third-idea.md (가설 3) 의 기각 조건 1~5 를 자동 판정한다.

구간: 봉인 = 데이터 마지막 날 기준 최근 1년, 백테스트 = 그 앞 5년.
변형: 150·200·250일 × 손절 4·5·6·8% (12개), 띠 2% 고정. 주 가설 = 200일/손절 5%.
결과: backtests/spy_ma_band_stop_<날짜>.md/.json, --record 면 memory/ledger.db 에 한 줄.
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "strategies"))
import spy_ma_band_stop as strat  # noqa: E402

WINDOWS = [150, 200, 250]
STOPS = [4.0, 5.0, 6.0, 8.0]
BAND = 2.0
MAIN = (200, 5.0)
HOLDOUT_YEARS, BACKTEST_YEARS = 1, 5
DD_LIMIT_PCT = 8.0
CAGR_KEEP_RATIO = 0.70
H2_BT_MDD_PCT = 22.17   # 가설 2 (200일/2%, 손절 없음) 백테스트 최대낙폭 — 조건 5 기준


def shift_years(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def key(w, s):
    return "%d일/손절%.0f%%" % (w, s)


def passes_1_2(s):
    return (s["strategy_max_dd_pct"] <= s["buyhold_max_dd_pct"],
            s["strategy_cagr_pct"] >= CAGR_KEEP_RATIO * s["buyhold_cagr_pct"])


def run(data_path, fee_bps):
    rows = strat.load_csv(data_path)
    last = date.fromisoformat(rows[-1]["date"])
    ho_start = shift_years(last, HOLDOUT_YEARS) + timedelta(days=1)
    bt_end = ho_start - timedelta(days=1)
    bt_start = shift_years(ho_start, BACKTEST_YEARS)
    out = {"data": os.path.relpath(data_path, ROOT), "bars": len(rows), "data_first": rows[0]["date"],
           "data_last": rows[-1]["date"], "fee_bps": fee_bps, "band_pct": BAND,
           "strategy_version": strat.VERSION, "main": key(*MAIN), "backtest": {}, "holdout": {}}
    for w in WINDOWS:
        for st in STOPS:
            out["backtest"][key(w, st)] = strat.backtest(rows, w, BAND, st, fee_bps, bt_start.isoformat(), bt_end.isoformat())[0]
            out["holdout"][key(w, st)] = strat.backtest(rows, w, BAND, st, fee_bps, ho_start.isoformat(), last.isoformat())[0]
    m_bt, m_ho = out["backtest"][out["main"]], out["holdout"][out["main"]]
    c1, c2 = passes_1_2(m_bt)
    variant_fail = sum(1 for s in out["backtest"].values() if not all(passes_1_2(s)))
    n = len(out["backtest"])
    out["checks"] = {
        "1_백테스트 전략 MDD > 보유 MDD": not c1,
        "2_백테스트 전략 CAGR < 보유 CAGR 의 70%%" % (): not c2,
        "3_봉인구간 전략 MDD > 8%%" % (): m_ho["strategy_max_dd_pct"] > DD_LIMIT_PCT,
        "4_변형 %d개 중 절반 이상이 1·2 에 걸림 (%d/%d 걸림)" % (n, variant_fail, n): variant_fail * 2 >= n,
        "5_백테스트 전략 MDD 가 가설 2(%.2f%%)보다 작지 않음" % H2_BT_MDD_PCT: m_bt["strategy_max_dd_pct"] >= H2_BT_MDD_PCT,
        "6_모의매매 20일 중 하루손실 2%% 두 번 이상" % (): None,
    }
    out["failed_checks"] = [k for k, v in out["checks"].items() if v is True]
    out["verdict"] = "기각(failed)" if out["failed_checks"] else "통과(passed) — 모의매매 검증 남음"
    return out


def table(block, title):
    L = ["### " + title, "",
         "| 변형 | 전략 수익 | 보유 수익 | 전략 CAGR | 보유 CAGR | 전략 MDD | 보유 MDD | 거래 | 손절 | 승률 | 노출 | 조건1 | 조건2 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, s in block.items():
        c1, c2 = passes_1_2(s)
        L.append("| %s | %+.2f%% | %+.2f%% | %+.2f%% | %+.2f%% | %.2f%% | %.2f%% | %d | %d | %s | %.1f%% | %s | %s |" % (
            k, s["strategy_return_pct"], s["buyhold_return_pct"], s["strategy_cagr_pct"], s["buyhold_cagr_pct"],
            s["strategy_max_dd_pct"], s["buyhold_max_dd_pct"], s["trades"], s["stop_exits"],
            ("%.1f%%" % s["win_rate_pct"]) if s["win_rate_pct"] is not None else "-", s["exposure_pct"],
            "✅" if c1 else "❌", "✅" if c2 else "❌"))
    s = next(iter(block.values()))
    L += ["", "구간 %s ~ %s (%.2f년)" % (s["start"], s["end"], s["years"])]
    return "\n".join(L)


def write_report(out, today):
    md = ["# SPY MA200 ±2%% + 추적 손절 5%% 백테스트 결과 (%s) — 가설 3" % today, "",
          "- 데이터: `%s` (%d봉, %s ~ %s, TradingView AMEX:SPY 일봉, 분할만 조정·배당 미포함)" % (
              out["data"], out["bars"], out["data_first"], out["data_last"]),
          "- 비용: 편당 %.1fbp. 현금 이자 0. 띠 %.0f%% 고정. 전략: `strategies/spy_ma_band_stop.py` v%s. 주 가설 = %s" % (
              out["fee_bps"], out["band_pct"], out["strategy_version"], out["main"]),
          "- 기각 조건은 `research/third-idea.md` 에 결과를 보기 전에 적어 두었다.", "",
          table(out["backtest"], "백테스트 구간 (5년, 봉인 제외)"), "",
          table(out["holdout"], "봉인 구간 (최근 1년, 아웃오브샘플)"), "",
          "## third-idea.md 의 '틀렸다고 볼 결과' 판정 (주 가설 %s)" % out["main"], ""]
    for k, v in out["checks"].items():
        md.append("- %s → %s" % (k, "❌ 걸림" if v is True else ("✅ 안 걸림" if v is False else "⏳ 미판정(모의매매 후)")))
    md += ["", "## 결론", "", "**%s**" % out["verdict"], "",
           "주의: 백테스트 통과는 약한 근거다. 순방향(모의매매) 기록이 쌓이기 전에는 '아직 기각되지 않았다' 이상으로 말하지 않는다."]
    base = os.path.join(HERE, "spy_ma_band_stop_%s" % today)
    open(base + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(out, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return base + ".md"


def record(out, today):
    db = os.path.join(ROOT, "memory", "ledger.db")
    if not os.path.exists(db):
        sys.path.insert(0, os.path.join(ROOT, "memory"))
        import init_ledger
        init_ledger.init(db)
    con = sqlite3.connect(db)
    con.execute("""INSERT INTO hypotheses (idea, proposed_by, market, tested_at, strategy_file, strategy_version,
                   variants_tried, market_regime, backtest_result, holdout_result, paper_result, status, lessons)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
        "SPY MA200 ±2% 띠 + 최고가 대비 5% 추적 손절은 봉인 구간 낙폭을 8% 안으로 누르며 CAGR 70% 를 지킨다",
        "Claude 세션(사용자 선택 1번)", "US-ETF SPY", today, "strategies/spy_ma_band_stop.py", out["strategy_version"],
        len(out["backtest"]), "2020-12~2025-12 상승 추세(2022 약세장 포함), 봉인 2025-12~2026-12 상승",
        json.dumps(out["backtest"][out["main"]], ensure_ascii=False),
        json.dumps(out["holdout"][out["main"]], ensure_ascii=False),
        None, "failed" if out["failed_checks"] else "testing",
        "; ".join(out["failed_checks"]) or "백테스트 통과, 모의매매로 조건 6 검증 필요"))
    con.commit()
    rows = con.execute("select id, status from hypotheses order by id").fetchall()
    con.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "spy_daily.csv"))
    ap.add_argument("--fee-bps", type=float, default=strat.DEFAULT_FEE_BPS)
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    today = date.today().isoformat()
    out = run(a.data, a.fee_bps)
    print(open(write_report(out, today), encoding="utf-8").read())
    if a.record:
        print("ledger:", record(out, today))


if __name__ == "__main__":
    main()
