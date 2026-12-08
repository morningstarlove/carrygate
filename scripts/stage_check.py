"""스테이지 1→2 전환 매수(제안함 P46) 실데이터 측정. 트랙 아님, 주문 없음, 표준 라이브러리만, 인터넷 불필요.
자료: data/bb_reentry/*.csv (TradingView 일봉 15종목, 2010-01~2026-11-03 — P27·P42 와 같은 자료. 거래량 열 없음 → retest_vol 은 0건).
재현: python scripts/stage_check.py   (표)   /   --json out.json
규칙은 stage.py 머리말에 결과를 보기 전에 고정(RULE_FIXED 2026-12-08). 이 스크립트는 규칙을 바꾸지 않는다.
비용(왕복, P27·P42 와 동일): 암호화폐 0.20%, 한국 개별주 0.25%, 나머지 0.05%.
기준선: 같은 종목 매수보유 하루 평균 수익 × 보유일수. 아직 열린 포지션은 집계에서 뺀다. 앞·뒤 절반은 2018-01-01.
"""
import os, sys, math, glob, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import stage as S

D = os.path.join(HERE, "..", "data", "bb_reentry")
GROUPS = {"미국 ETF": ["AMEX_SPY", "NASDAQ_QQQ", "AMEX_IWM"],
          "한국": ["KRX_KOSPI", "KRX_KOSDAQ", "KRX_069500", "KRX_005930", "KRX_000660"],
          "암호화폐": ["BINANCE_BTCUSDT", "BINANCE_ETHUSDT", "BINANCE_XRPUSDT", "BINANCE_SOLUSDT", "BINANCE_DOGEUSDT"],
          "금·환율": ["TVC_GOLD", "FX_EURUSD"]}
HALF = "2018-01-01"


def cost(sym):
    if sym.startswith("BINANCE"): return 0.20
    if sym in ("KRX_005930", "KRX_000660"): return 0.25
    return 0.05


def stat(rows):
    """rows = [(매매, 그 종목 매수보유 하루 평균 %)]"""
    rows = [(t, bh) for t, bh in rows if t["why"] != "open"]
    if not rows: return None
    nets = [t["net_pct"] for t, _ in rows]; n = len(nets); m = sum(nets) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in nets) / (n - 1)) if n > 1 else 0
    gp = sum(x for x in nets if x > 0); gl = -sum(x for x in nets if x < 0)
    days = sum(t["days"] for t, _ in rows)
    return {"n": n, "mean": m, "median": sorted(nets)[n // 2], "t": m / (sd / math.sqrt(n)) if sd else 0.0,
            "win": sum(1 for x in nets if x > 0) / n * 100, "pf": gp / gl if gl else 99.0,
            "edge": (sum(nets) - sum(bh * t["days"] for t, bh in rows)) / n, "days": days / n,
            "fail": sum(1 for t, _ in rows if t["why"] == "fail"), "ma": sum(1 for t, _ in rows if t["why"] == "ma"),
            "best": max(nets), "worst": min(nets), "sum_wo_best": sum(nets) - max(nets)}


def fmt(s):
    return "   0건" if s is None else "%3d건 평균%+7.2f%% 중앙%+6.2f%% t%+5.2f 승%3.0f%% PF%5.2f 초과/건%+7.2f%% %6.1f일 (실패%d·추세끝%d)" % (
        s["n"], s["mean"], s["median"], s["t"], s["win"], s["pf"], s["edge"], s["days"], s["fail"], s["ma"])


def main():
    data = {}
    for f in sorted(glob.glob(os.path.join(D, "*.csv"))):
        sym = os.path.basename(f)[:-4]; bars = S.load_csv(f); c = [b["c"] for b in bars]
        bh = sum(c[i] / c[i - 1] - 1 for i in range(1, len(c))) / (len(c) - 1) * 100
        data[sym] = {"bars": bars, "bh": bh, "tr": {m: S.backtest(bars, m, cost(sym)) for m in S.MODES}}
    rows = lambda m, syms=None, f=None: [(t, d["bh"]) for s, d in data.items() if syms is None or s in syms
                                          for t in d["tr"][m] if f is None or f(t)]
    out = {"rule_fixed": S.RULE_FIXED, "all": {}, "groups": {}, "halves": {}, "symbols": {}, "open": [], "today": {}}
    print("## 전체 15종목 합산 (수수료 뺀 뒤, 닫힌 매매만)")
    for m in S.MODES:
        s = stat(rows(m)); out["all"][m] = s
        print("  %-10s %s%s" % (m, fmt(s), " ★주 규칙" if m == S.PRIMARY else ""))
    m = S.PRIMARY
    s = out["all"][m]
    print("  주 규칙: 최고 %+.1f%% · 최악 %+.1f%% · 최고 1건을 빼면 합 %+.1f%%" % (s["best"], s["worst"], s["sum_wo_best"]))
    print("\n## 주 규칙 앞·뒤 절반 (%s 기준)" % HALF)
    for k, f in (("앞", lambda t: t["date_in"] < HALF), ("뒤", lambda t: t["date_in"] >= HALF)):
        out["halves"][k] = stat(rows(m, None, f)); print("  %s %s" % (k, fmt(out["halves"][k])))
    print("\n## 주 규칙 시장 묶음")
    for g, ss in GROUPS.items():
        out["groups"][g] = stat(rows(m, ss)); print("  %-6s %s" % (g, fmt(out["groups"][g])))
    print("\n## 주 규칙 매매 전부")
    for sym, d in data.items():
        out["symbols"][sym] = [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in t.items()} for t in d["tr"][m]]
        for t in d["tr"][m]:
            print("  %-17s %s → %s %-4s %+8.2f%% %4d봉 윗선 %.6g" % (sym, t["date_in"], t["date_out"], t["why"], t["net_pct"], t["days"], t["R"]))
            if t["why"] == "open": out["open"].append(sym)
    print("\n## 오늘 상태 (자료 마지막 날)")
    for sym, d in data.items():
        td = S.today(d["bars"]); out["today"][sym] = td
        if td["state"] != "none":
            print("  %-17s %s %s" % (sym, td["date"], {k: (round(v, 4) if isinstance(v, float) else v) for k, v in td.items() if k != "date"}))
    if "--json" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
