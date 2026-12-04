"""backtests/run_spy_ma_band.py — research/second-idea.md (가설 2) 의 기각 조건 1~4 를 자동 판정한다.

구간: 봉인 = 데이터 마지막 날 기준 최근 1년, 백테스트 = 그 앞 5년.
변형: 150·200·250일 × 완충 0%·2% (6개). 주 가설은 200일·2%.
결과: backtests/spy_ma_band_<날짜>.md/.json, --record 면 memory/ledger.db 에 한 줄.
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
import spy_ma_band  # noqa: E402

WINDOWS = [150, 200, 250]
BANDS = [0.0, 2.0]
MAIN = (200, 2.0)
HOLDOUT_YEARS, BACKTEST_YEARS = 1, 5
DD_LIMIT_PCT = 8.0
CAGR_KEEP_RATIO = 0.70


def shift_years(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:
        return d.replace(year=d.year - years, day=28)


def key(w, b):
    return "%d일/%.0f%%" % (w, b)


def passes_1_2(s):
    """조건 1(낙폭이 보유보다 작거나 같음)·2(CAGR 이 보유의 70% 이상)를 둘 다 넘는가."""
    c1 = s["strategy_max_dd_pct"] <= s["buyhold_max_dd_pct"]
    c2 = s["strategy_cagr_pct"] >= CAGR_KEEP_RATIO * s["buyhold_cagr_pct"]
    return c1, c2


def run(data_path, fee_bps):
    rows = spy_ma_band.load_csv(data_path)
    last = date.fromisoformat(rows[-1]["date"])
    ho_start = shift_years(last, HOLDOUT_YEARS) + timedelta(days=1)
    bt_end = ho_start - timedelta(days=1)
    bt_start = shift_years(ho_start, BACKTEST_YEARS)
    out = {"data": os.path.relpath(data_path, ROOT), "bars": len(rows), "data_first": rows[0]["date"],
           "data_last": rows[-1]["date"], "fee_bps": fee_bps, "strategy_version": spy_ma_band.VERSION,
           "main": key(*MAIN), "backtest": {}, "holdout": {}}
    for w in WINDOWS:
        for b in BANDS:
            out["backtest"][key(w, b)] = spy_ma_band.backtest(rows, w, b, fee_bps, bt_start.isoformat(), bt_end.isoformat())[0]
            out["holdout"][key(w, b)] = spy_ma_band.backtest(rows, w, b, fee_bps, ho_start.isoformat(), last.isoformat())[0]
    m_bt, m_ho = out["backtest"][out["main"]], out["holdout"][out["main"]]
    c1, c2 = passes_1_2(m_bt)
    variant_fail = sum(1 for k, s in out["backtest"].items() if not all(passes_1_2(s)))
    out["checks"] = {
        "1_백테스트 전략 MDD > 보유 MDD": not c1,
        "2_백테스트 전략 CAGR < 보유 CAGR 의 70%%" % (): not c2,
        "3_봉인구간 전략 MDD > 8%%" % (): m_ho["strategy_max_dd_pct"] > DD_LIMIT_PCT,
        "4_변형 6개 중 절반 이상이 1·2 에 걸림 (%d/6 걸림)" % variant_fail: variant_fail * 2 >= len(out["backtest"]),
        "5_모의매매 20일 중 하루손실 2%% 두 번 이상" % (): None,
    }
    out["failed_checks"] = [k for k, v in out["checks"].items() if v is True]
    out["verdict"] = "기각(failed)" if out["failed_checks"] else "통과(passed) — 모의매매 검증 남음"
    return out


def table(block, title):
    L = ["### " + title, "",
         "| 변형 | 전략 수익 | 보유 수익 | 전략 CAGR | 보유 CAGR | 전략 MDD | 보유 MDD | 거래수 | 승률 | 노출 | 조건1 낙폭 | 조건2 CAGR70% |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, s in block.items():
        c1, c2 = passes_1_2(s)
        L.append("| %s | %+.2f%% | %+.2f%% | %+.2f%% | %+.2f%% | %.2f%% | %.2f%% | %d | %s | %.1f%% | %s | %s |" % (
            k, s["strategy_return_pct"], s["buyhold_return_pct"], s["strategy_cagr_pct"], s["buyhold_cagr_pct"],
            s["strategy_max_dd_pct"], s["buyhold_max_dd_pct"], s["trades"],
            ("%.1f%%" % s["win_rate_pct"]) if s["win_rate_pct"] is not None else "-", s["exposure_pct"],
            "✅" if c1 else "❌", "✅" if c2 else "❌"))
    s = next(iter(block.values()))
    L += ["", "구간 %s ~ %s (%.2f년)" % (s["start"], s["end"], s["years"])]
    return "\n".join(L)


def write_report(out, today):
    md = ["# SPY MA200 + 완충 2%% 백테스트 결과 (%s) — 가설 2" % today, "",
          "- 데이터: `%s` (%d봉, %s ~ %s, TradingView AMEX:SPY 일봉, 분할만 조정·배당 미포함)" % (
              out["data"], out["bars"], out["data_first"], out["data_last"]),
          "- 비용: 편당 %.1fbp. 현금 이자 0. 전략: `strategies/spy_ma_band.py` v%s. 주 가설 = %s" % (
              out["fee_bps"], out["strategy_version"], out["main"]),
          "- 기각 조건은 `research/second-idea.md` 에 결과를 보기 전에 적어 두었다.", "",
          table(out["backtest"], "백테스트 구간 (5년, 봉인 제외)"), "",
          table(out["holdout"], "봉인 구간 (최근 1년, 아웃오브샘플)"), "",
          "## second-idea.md 의 '틀렸다고 볼 결과' 판정 (주 가설 %s)" % out["main"], ""]
    for k, v in out["checks"].items():
        md.append("- %s → %s" % (k, "❌ 걸림" if v is True else ("✅ 안 걸림" if v is False else "⏳ 미판정(모의매매 후)")))
    md += ["", "## 결론", "", "**%s**" % out["verdict"], "",
           "주의: 백테스트 통과는 약한 근거다. 순방향(모의매매) 기록이 쌓이기 전에는 '아직 기각되지 않았다' 이상으로 말하지 않는다."]
    base = os.path.join(HERE, "spy_ma_band_%s" % today)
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
        "SPY 200일 평균 ±2% 완충 띠 추세 추종은 보유보다 낙폭을 줄이며 CAGR 70% 이상을 지킨다",
        "Claude 세션(사용자 선택 1번)", "US-ETF SPY", today, "strategies/spy_ma_band.py", out["strategy_version"],
        len(out["backtest"]), "2020-12~2025-12 상승 추세(2022 약세장 포함), 봉인 2025-12~2026-12 상승",
        json.dumps(out["backtest"][out["main"]], ensure_ascii=False),
        json.dumps(out["holdout"][out["main"]], ensure_ascii=False),
        None, "failed" if out["failed_checks"] else "testing",
        "; ".join(out["failed_checks"]) or "백테스트 통과, 모의매매로 조건 5 검증 필요"))
    con.commit()
    rows = con.execute("select id, status from hypotheses order by id").fetchall()
    con.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "spy_daily.csv"))
    ap.add_argument("--fee-bps", type=float, default=spy_ma_band.DEFAULT_FEE_BPS)
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    today = date.today().isoformat()
    out = run(a.data, a.fee_bps)
    print(open(write_report(out, today), encoding="utf-8").read())
    if a.record:
        print("ledger:", record(out, today))


if __name__ == "__main__":
    main()
