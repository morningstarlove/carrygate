"""strategies/spy_ma_band.py — SPY N일 이동평균 + 완충 띠(히스테리시스) 추세 추종 (v1.0). 가설 2.

규칙 (고정):
  * 전날 종가 > MA_N × (1 + band)  → 당일 시가 전액 매수
  * 전날 종가 < MA_N × (1 - band)  → 당일 시가 전량 매도(현금, 이자 0)
  * 띠 안에서는 이전 상태를 유지한다 (가짜 신호 억제)
  * 기본 N=200, band=2%, 비용 편당 5bp. 레버리지·공매도 없음.
band=0 이면 가설 1(spy_ma20.py)과 같은 규칙이 된다. 표준 라이브러리만. 주문 없음.

사용 예:
  .venv/bin/python strategies/spy_ma_band.py --window 200 --band-pct 2 --start 2020-12-04 --end 2025-12-03
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spy_ma20 import load_csv, sma, _stats  # noqa: E402  (공통 계산 재사용, 가설 1 파일은 고치지 않음)

VERSION = "1.0"
DEFAULT_WINDOW = 200
DEFAULT_BAND_PCT = 2.0
DEFAULT_FEE_BPS = 5.0


def signals(rows, window=DEFAULT_WINDOW, band_pct=DEFAULT_BAND_PCT):
    """종가 기준 상태 신호: 1 보유 / 0 현금 / None 평균 없음. 띠 안이면 전 상태 유지."""
    closes = [r["close"] for r in rows]
    ma = sma(closes, window)
    b = band_pct / 100.0
    out, state = [], 0
    for c, m in zip(closes, ma):
        if m is None:
            out.append(None)
            continue
        if c > m * (1 + b):
            state = 1
        elif c < m * (1 - b):
            state = 0
        out.append(state)
    return out


def backtest(rows, window=DEFAULT_WINDOW, band_pct=DEFAULT_BAND_PCT, fee_bps=DEFAULT_FEE_BPS,
             start=None, end=None):
    """전날 신호로 당일 시가 매매. start~end 성과만 집계, 그 이전은 워밍업."""
    sig = signals(rows, window, band_pct)
    fee = fee_bps / 10000.0
    cash, shares, in_pos, entry = 1.0, 0.0, False, None
    trades, curve, bh_shares = [], [], None
    days_in_market = counted = 0
    last_close = None
    for i in range(1, len(rows)):
        d = rows[i]["date"]
        if start and d < start:
            continue
        if end and d > end:
            break
        o, c = rows[i]["open"], rows[i]["close"]
        if bh_shares is None:
            bh_shares = (1.0 - fee) / o
        want = sig[i - 1]
        if want == 1 and not in_pos:
            shares, cash, in_pos, entry = cash * (1.0 - fee) / o, 0.0, True, (d, o)
        elif want == 0 and in_pos:
            cash = shares * o * (1.0 - fee)
            trades.append((entry[0], entry[1], d, o, cash / (shares * entry[1]) - 1.0))
            shares, in_pos, entry = 0.0, False, None
        if in_pos:
            days_in_market += 1
        counted += 1
        last_close = c
        curve.append((d, cash + shares * c, bh_shares * c))
    if not curve:
        raise ValueError("구간에 데이터가 없습니다: %s ~ %s" % (start, end))
    if in_pos and entry:
        trades.append((entry[0], entry[1], curve[-1][0] + "(보유중)", last_close, last_close / entry[1] - 1.0))
    stats = _stats([e for _, e, _ in curve], [b for _, _, b in curve], curve[0][0], curve[-1][0])
    stats.update({
        "window": window, "band_pct": band_pct, "fee_bps": fee_bps, "version": VERSION,
        "trades": len(trades),
        "win_rate_pct": round(100.0 * sum(1 for t in trades if t[4] > 0) / len(trades), 1) if trades else None,
        "exposure_pct": round(100.0 * days_in_market / counted, 1) if counted else 0.0,
        "days": counted,
    })
    return stats, curve, trades


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/spy_daily.csv")
    ap.add_argument("--window", type=int, default=DEFAULT_WINDOW)
    ap.add_argument("--band-pct", type=float, default=DEFAULT_BAND_PCT)
    ap.add_argument("--fee-bps", type=float, default=DEFAULT_FEE_BPS)
    ap.add_argument("--start"); ap.add_argument("--end")
    a = ap.parse_args()
    stats, _, trades = backtest(load_csv(a.data), a.window, a.band_pct, a.fee_bps, a.start, a.end)
    for k, v in stats.items():
        print("%-22s %s" % (k, v))
    print("거래 목록:")
    for t in trades:
        print("  %s %.2f -> %s %.2f  %+.2f%%" % (t[0], t[1], t[2], t[3], t[4] * 100))


if __name__ == "__main__":
    main()
