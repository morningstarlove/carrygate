"""strategies/spy_ma20.py — SPY 20일 이동평균 추세 추종 전략 (v1).

규칙 (고정, 결과를 보고 바꾸지 않는다):
  * 매일 종가가 N일 단순이동평균(기본 N=20) 위로 마감하면 다음 날 시가에 전액 매수.
  * 종가가 N일 이동평균 아래로 마감하면 다음 날 시가에 전량 매도(현금 보유, 이자 0 가정).
  * 매매마다 한쪽당 비용 fee_bps (기본 5bp = 0.05%, 수수료+슬리피지)를 뺀다.
  * 레버리지·공매도 없음. 포지션은 "전액 매수" 또는 "현금" 둘 중 하나.

표준 라이브러리만 쓴다. 주문을 넣지 않는다. 판단 결과를 계산해 돌려줄 뿐이다.

사용 예:
  .venv/bin/python strategies/spy_ma20.py --data data/spy_daily.csv --start 2020-12-01 --end 2025-11-30
"""
import argparse
import csv
import math
from datetime import date

VERSION = "1.0"
DEFAULT_WINDOW = 20
DEFAULT_FEE_BPS = 5.0


def load_csv(path):
    """date,open,high,low,close,volume 형식 CSV 를 읽어 날짜순 리스트로 돌려준다."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "date": r["date"],
                "open": float(r["open"]),
                "high": float(r["high"]),
                "low": float(r["low"]),
                "close": float(r["close"]),
                "volume": float(r.get("volume") or 0),
            })
    rows.sort(key=lambda r: r["date"])
    return rows


def sma(values, window):
    """단순이동평균. 앞 window-1 칸은 None."""
    out = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= window:
            s -= values[i - window]
        if i >= window - 1:
            out[i] = s / window
    return out


def signals(rows, window=DEFAULT_WINDOW):
    """각 날짜의 종가 기준 신호: 1 = 보유해야 함, 0 = 현금. 평균이 아직 없으면 None."""
    closes = [r["close"] for r in rows]
    ma = sma(closes, window)
    return [None if m is None else (1 if c > m else 0) for c, m in zip(closes, ma)]


def backtest(rows, window=DEFAULT_WINDOW, fee_bps=DEFAULT_FEE_BPS, start=None, end=None):
    """신호는 전날 종가로 정하고, 매매는 당일 시가에 한다. 비용은 매매 금액의 fee_bps.

    start/end (YYYY-MM-DD) 구간의 성과만 집계하되, 이동평균 계산에는 그 이전 데이터를 쓴다
    (워밍업). 돌려주는 값: 지표 dict + 자산곡선 리스트.
    """
    sig = signals(rows, window)
    fee = fee_bps / 10000.0
    equity = 1.0          # 전략 자산 (시작 1.0)
    shares = 0.0          # 보유 수량 (자산 단위)
    cash = 1.0
    in_pos = False
    trades = []           # (진입일, 진입가, 청산일, 청산가, 수익률)
    curve = []            # (날짜, 전략자산, 단순보유자산)
    bh_shares = None
    entry = None
    days_in_market = 0
    counted = 0

    for i in range(1, len(rows)):
        d = rows[i]["date"]
        if start and d < start:
            continue
        if end and d > end:
            break
        o, c = rows[i]["open"], rows[i]["close"]
        if bh_shares is None:
            bh_shares = (1.0 - fee) / o   # 단순보유도 첫날 시가에 비용 한 번 내고 산다
        want = sig[i - 1]                 # 전날 종가로 정해진 신호
        if want == 1 and not in_pos:
            shares = cash * (1.0 - fee) / o
            cash = 0.0
            in_pos = True
            entry = (d, o)
        elif want == 0 and in_pos:
            cash = shares * o * (1.0 - fee)
            trades.append((entry[0], entry[1], d, o, cash / (shares * entry[1]) - 1.0 if entry[1] else 0.0))
            shares = 0.0
            in_pos = False
            entry = None
        equity = cash + shares * c
        if in_pos:
            days_in_market += 1
        counted += 1
        curve.append((d, equity, bh_shares * c))

    if not curve:
        raise ValueError("구간에 데이터가 없습니다: %s ~ %s" % (start, end))

    # 마지막 날 보유 중이면 미실현 수익도 거래로 기록(청산가 = 마지막 종가)
    if in_pos and entry:
        last_d, last_c = curve[-1][0], rows[[r["date"] for r in rows].index(curve[-1][0])]["close"]
        trades.append((entry[0], entry[1], last_d + "(보유중)", last_c, last_c / entry[1] - 1.0))

    stats = _stats([e for _, e, _ in curve], [b for _, _, b in curve], curve[0][0], curve[-1][0])
    stats.update({
        "window": window, "fee_bps": fee_bps, "version": VERSION,
        "trades": len(trades),
        "win_rate_pct": round(100.0 * sum(1 for t in trades if t[4] > 0) / len(trades), 1) if trades else None,
        "exposure_pct": round(100.0 * days_in_market / counted, 1) if counted else 0.0,
        "days": counted,
    })
    return stats, curve, trades


def _max_drawdown(series):
    peak, mdd = series[0], 0.0
    for v in series:
        peak = max(peak, v)
        mdd = max(mdd, 1.0 - v / peak)
    return mdd


def _stats(strat, bh, d0, d1):
    years = max((date.fromisoformat(d1) - date.fromisoformat(d0)).days / 365.25, 1e-9)
    def cagr(x):
        return (x ** (1.0 / years) - 1.0) * 100.0 if x > 0 else -100.0
    return {
        "start": d0, "end": d1, "years": round(years, 2),
        "strategy_return_pct": round((strat[-1] - 1.0) * 100.0, 2),
        "buyhold_return_pct": round((bh[-1] - 1.0) * 100.0, 2),
        "strategy_cagr_pct": round(cagr(strat[-1]), 2),
        "buyhold_cagr_pct": round(cagr(bh[-1]), 2),
        "strategy_max_dd_pct": round(_max_drawdown(strat) * 100.0, 2),
        "buyhold_max_dd_pct": round(_max_drawdown(bh) * 100.0, 2),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/spy_daily.csv")
    ap.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    ap.add_argument("--fee-bps", type=float, default=DEFAULT_FEE_BPS)
    ap.add_argument("--start"); ap.add_argument("--end")
    a = ap.parse_args()
    rows = load_csv(a.data)
    stats, _, trades = backtest(rows, a.window, a.fee_bps, a.start, a.end)
    for k, v in stats.items():
        print("%-22s %s" % (k, v))
    print("최근 거래 5건:")
    for t in trades[-5:]:
        print("  %s %.2f -> %s %.2f  %+.2f%%" % (t[0], t[1], t[2], t[3], t[4] * 100))


if __name__ == "__main__":
    main()
