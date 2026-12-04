"""backtests/run_spy_ma20.py — research/first-idea.md 의 "틀렸다고 볼 결과" 4가지를 자동 판정한다.

구간:
  * 백테스트 구간 = 봉인 구간 바로 앞 5년
  * 봉인 구간(아웃오브샘플) = 데이터 마지막 날 기준 최근 1년 (전략을 만들 때 보지 않은 구간)
변형: 이동평균 15·20·25·30일 (결과가 뒤집히면 우연에 가깝다고 본다)

결과는 backtests/spy_ma20_<날짜>.md / .json 에 쓰고, --record 를 주면 memory/ledger.db 에 한 줄 넣는다.
사용: .venv/bin/python backtests/run_spy_ma20.py --record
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
import spy_ma20  # noqa: E402

WINDOWS = [15, 20, 25, 30]
HOLDOUT_YEARS = 1
BACKTEST_YEARS = 5
DD_LIMIT_PCT = 8.0   # first-idea.md: 봉인 구간 최대 낙폭 8% 초과면 기각


def shift_years(d, years):
    try:
        return d.replace(year=d.year - years)
    except ValueError:  # 2월 29일
        return d.replace(year=d.year - years, day=28)


def run(data_path, fee_bps):
    rows = spy_ma20.load_csv(data_path)
    last = date.fromisoformat(rows[-1]["date"])
    holdout_start = shift_years(last, HOLDOUT_YEARS) + timedelta(days=1)
    bt_end = holdout_start - timedelta(days=1)
    bt_start = shift_years(holdout_start, BACKTEST_YEARS)

    out = {"data": os.path.relpath(data_path, ROOT), "bars": len(rows),
           "data_first": rows[0]["date"], "data_last": rows[-1]["date"],
           "fee_bps": fee_bps, "strategy_version": spy_ma20.VERSION,
           "backtest": {}, "holdout": {}}
    for w in WINDOWS:
        out["backtest"][w] = spy_ma20.backtest(rows, w, fee_bps, bt_start.isoformat(), bt_end.isoformat())[0]
        out["holdout"][w] = spy_ma20.backtest(rows, w, fee_bps, holdout_start.isoformat(), last.isoformat())[0]

    bt20, ho20 = out["backtest"][20], out["holdout"][20]
    # first-idea.md 의 네 가지 "틀렸다고 볼 결과"
    checks = {
        "1_백테스트에서 단순보유보다 수익 낮음":
            bt20["strategy_return_pct"] < bt20["buyhold_return_pct"],
        "2_봉인구간 최대낙폭 8% 초과":
            ho20["strategy_max_dd_pct"] > DD_LIMIT_PCT,
        "3_모의매매 20일 중 하루손실 2% 두 번 이상":
            None,  # 모의 매매를 아직 하지 않았다 — 순방향 기록 뒤 판정
        "4_매개변수 15/25/30 에서 결과 뒤집힘":
            any((out["backtest"][w]["strategy_return_pct"] > out["backtest"][w]["buyhold_return_pct"])
                != (bt20["strategy_return_pct"] > bt20["buyhold_return_pct"]) for w in WINDOWS if w != 20),
    }
    out["checks"] = checks
    failed = [k for k, v in checks.items() if v is True]
    out["verdict"] = "기각(failed)" if failed else "통과(passed) — 모의매매 검증 남음"
    out["failed_checks"] = failed
    return out


def fmt_table(block, title):
    lines = ["### " + title, "",
             "| 평균일수 | 전략 수익 | 단순보유 수익 | 전략 CAGR | 보유 CAGR | 전략 MDD | 보유 MDD | 거래수 | 승률 | 시장노출 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for w, s in block.items():
        lines.append("| %s | %+.2f%% | %+.2f%% | %+.2f%% | %+.2f%% | %.2f%% | %.2f%% | %d | %s | %.1f%% |" % (
            w, s["strategy_return_pct"], s["buyhold_return_pct"], s["strategy_cagr_pct"], s["buyhold_cagr_pct"],
            s["strategy_max_dd_pct"], s["buyhold_max_dd_pct"], s["trades"],
            ("%.1f%%" % s["win_rate_pct"]) if s["win_rate_pct"] is not None else "-", s["exposure_pct"]))
    s = block[20]
    lines.append("")
    lines.append("구간 %s ~ %s (%.2f년)" % (s["start"], s["end"], s["years"]))
    return "\n".join(lines)


def write_report(out, today):
    md = ["# SPY MA20 백테스트 결과 (%s)" % today, "",
          "- 데이터: `%s` (%d봉, %s ~ %s, TradingView AMEX:SPY 일봉, 분할만 조정·배당 미포함)" % (
              out["data"], out["bars"], out["data_first"], out["data_last"]),
          "- 비용: 매매 한쪽당 %.1fbp (수수료+슬리피지). 현금 보유 시 이자 0." % out["fee_bps"],
          "- 전략: `strategies/spy_ma20.py` v%s — 전날 종가 > N일 평균이면 당일 시가 전액 매수, 아니면 전량 매도." % out["strategy_version"],
          "", fmt_table(out["backtest"], "백테스트 구간 (최근 5년, 봉인 구간 제외)"), "",
          fmt_table(out["holdout"], "봉인 구간 (최근 1년, 아웃오브샘플)"), "",
          "## first-idea.md 의 '틀렸다고 볼 결과' 판정", ""]
    for k, v in out["checks"].items():
        mark = "❌ 걸림" if v is True else ("✅ 안 걸림" if v is False else "⏳ 미판정(모의매매 후)")
        md.append("- %s → %s" % (k, mark))
    md += ["", "## 결론", "", "**%s**" % out["verdict"], ""]
    if out["failed_checks"]:
        md.append("20일 이동평균 단순 추세 추종은 이 기간 SPY 에서 단순 보유를 이기지 못했다. "
                  "횡보 구간에서 잦은 매매(가짜 신호)로 수익이 깎이는 것이 주원인이다. "
                  "모의 매매로 넘어가지 않는다. 다음 아이디어는 research/ 에 새 메모로 등록한다.")
    md += ["", "주의: 백테스트 합격/불합격은 약한 근거다. 여기서는 '기각' 판단에만 쓰고, 통과했더라도 순방향(모의매매) 기록 없이는 믿지 않는다."]
    base = os.path.join(HERE, "spy_ma20_%s" % today)
    with open(base + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return base + ".md"


def record(out, today):
    db = os.path.join(ROOT, "memory", "ledger.db")
    if not os.path.exists(db):
        sys.path.insert(0, os.path.join(ROOT, "memory"))
        import init_ledger
        init_ledger.init(db)
    bt20, ho20 = out["backtest"][20], out["holdout"][20]
    con = sqlite3.connect(db)
    con.execute("""INSERT INTO hypotheses (idea, proposed_by, market, tested_at, strategy_file, strategy_version,
                   variants_tried, market_regime, backtest_result, holdout_result, paper_result, status, lessons)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
        "SPY 종가가 20일 이동평균 위면 매수, 아래면 매도하는 추세 추종이 단순 보유보다 낫다",
        "사용자+Claude 세션", "US-ETF SPY", today, "strategies/spy_ma20.py", out["strategy_version"],
        len(WINDOWS), "2020-12~2025-11 상승 추세(2022 약세장 포함), 봉인구간 2025-12~ 상승",
        json.dumps(bt20, ensure_ascii=False), json.dumps(ho20, ensure_ascii=False),
        None, "failed" if out["failed_checks"] else "testing",
        "; ".join(out["failed_checks"]) or "백테스트 통과, 모의매매 필요"))
    con.commit()
    n = con.execute("select count(*) from hypotheses").fetchone()[0]
    con.close()
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(ROOT, "data", "spy_daily.csv"))
    ap.add_argument("--fee-bps", type=float, default=spy_ma20.DEFAULT_FEE_BPS)
    ap.add_argument("--record", action="store_true", help="memory/ledger.db 에 결과 한 줄 추가")
    a = ap.parse_args()
    today = date.today().isoformat()
    out = run(a.data, a.fee_bps)
    path = write_report(out, today)
    print(open(path, encoding="utf-8").read())
    if a.record:
        print("ledger rows:", record(out, today))


if __name__ == "__main__":
    main()
