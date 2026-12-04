"""strategies/spy_ma_band_stop.py — MA N일 ±완충 띠 + 추적 손절 (v1.0). 가설 3.

규칙 (고정):
  * 띠 신호(spy_ma_band.signals): 전날 종가 > MA×(1+band) → 매수 상태, < MA×(1-band) → 현금 상태, 안이면 유지
  * 추적 손절: 보유 중 전날 종가 < 진입 후 최고 종가 × (1 - stop) → 당일 시가 전량 매도
  * 손절 뒤 재진입: 전날 종가 > 손절 당시 최고 종가(추세 재확인) 또는 띠 신호 0→1 새로 켜짐 → 당일 시가 매수
  * 기본 N=200, band=2%, stop=5%, 비용 편당 5bp. stop=None 이면 가설 2 와 같다. 표준 라이브러리만. 주문 없음.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spy_ma20 import load_csv, _stats  # noqa: E402
from spy_ma_band import signals  # noqa: E402

VERSION = "1.0"
DEFAULT_WINDOW = 200
DEFAULT_BAND_PCT = 2.0
DEFAULT_STOP_PCT = 5.0
DEFAULT_FEE_BPS = 5.0


def backtest(rows, window=DEFAULT_WINDOW, band_pct=DEFAULT_BAND_PCT, stop_pct=DEFAULT_STOP_PCT,
             fee_bps=DEFAULT_FEE_BPS, start=None, end=None):
    sig = signals(rows, window, band_pct)
    fee = fee_bps / 10000.0
    stop = None if stop_pct is None else stop_pct / 100.0
    cash, shares, in_pos, entry = 1.0, 0.0, False, None
    peak = None            # 진입 후 최고 종가
    stopped_peak = None    # 손절로 나왔을 때의 최고 종가 (None = 손절 상태 아님)
    trades, curve, bh_shares = [], [], None
    stops = days_in_market = counted = 0
    last_close = None
    for i in range(1, len(rows)):
        d = rows[i]["date"]
        if start and d < start:
            continue
        if end and d > end:
            break
        o, c = rows[i]["open"], rows[i]["close"]
        prev_c = rows[i - 1]["close"]
        if bh_shares is None:
            bh_shares = (1.0 - fee) / o
        want = sig[i - 1]
        fresh = (sig[i - 1] == 1 and sig[i - 2] == 0) if i >= 2 else False

        def sell(reason):
            nonlocal cash, shares, in_pos, entry, peak
            cash = shares * o * (1.0 - fee)
            trades.append((entry[0], entry[1], d, o, cash / (shares * entry[1]) - 1.0, reason))
            shares, in_pos, entry, peak = 0.0, False, None, None

        if in_pos:
            peak = max(peak, prev_c)
            if stop is not None and prev_c < peak * (1.0 - stop):
                stopped_peak = peak
                stops += 1
                sell("손절")
            elif want == 0:
                sell("띠이탈")
        else:
            if want == 0:
                stopped_peak = None   # 띠 아래로 내려가면 손절 상태 해제, 다음 1 은 새 신호
            if want == 1:
                can_enter = stopped_peak is None or prev_c > stopped_peak or fresh
                if can_enter:
                    shares, cash, in_pos, entry, peak = cash * (1.0 - fee) / o, 0.0, True, (d, o), prev_c
                    stopped_peak = None
        if in_pos:
            days_in_market += 1
        counted += 1
        last_close = c
        curve.append((d, cash + shares * c, bh_shares * c))
    if not curve:
        raise ValueError("구간에 데이터가 없습니다: %s ~ %s" % (start, end))
    if in_pos and entry:
        trades.append((entry[0], entry[1], curve[-1][0] + "(보유중)", last_close, last_close / entry[1] - 1.0, "보유중"))
    stats = _stats([e for _, e, _ in curve], [b for _, _, b in curve], curve[0][0], curve[-1][0])
    stats.update({
        "window": window, "band_pct": band_pct, "stop_pct": stop_pct, "fee_bps": fee_bps, "version": VERSION,
        "trades": len(trades), "stop_exits": stops,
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
    ap.add_argument("--stop-pct", type=float, default=DEFAULT_STOP_PCT)
    ap.add_argument("--fee-bps", type=float, default=DEFAULT_FEE_BPS)
    ap.add_argument("--start"); ap.add_argument("--end")
    a = ap.parse_args()
    stats, _, trades = backtest(load_csv(a.data), a.window, a.band_pct, a.stop_pct, a.fee_bps, a.start, a.end)
    for k, v in stats.items():
        print("%-22s %s" % (k, v))
    print("거래 목록:")
    for t in trades:
        print("  %s %.2f -> %s %.2f  %+.2f%%  %s" % (t[0], t[1], t[2], t[3], t[4] * 100, t[5]))


if __name__ == "__main__":
    main()
