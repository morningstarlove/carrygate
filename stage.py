# -*- coding: utf-8 -*-
"""
CARRYGATE — 스테이지 1 → 2 전환 매수 (스탠 와인스타인 "Ideal Buy for Investor" 그림, 제안함 P46)

그림의 말: 긴 하락(Stage 4, 200일선 아래) → 옆으로 기는 바닥 상자(Stage 1, 200일선이 누워서 가격에 붙음)
          → 상자 윗선과 200일선을 함께 넘음 → **첫 되돌림이 윗선에 닿는 곳(A)** 에서 산다 → Stage 2 상승.

고정 규칙 (결과를 보기 전에 정함. 일봉, 앞날을 보지 않는다 — 모든 조건은 그날 종가까지의 값만 쓴다)
  200일선   = 종가 200일 단순 평균
  바닥 상자 = 돌파 봉 직전 60봉. 윗선 R = 그 60봉 최고 고가, 바닥 L = 최저 저가
  Stage 4   = 상자 시작 전 250봉 최고 고가(P) 대비 L 이 −25% 이상 낮고, 상자 첫 봉 종가가 200일선 아래
  Stage 1   = 상자 높이(R−L) 가 하락 폭(P−L) 의 절반 이하 · 200일선 20봉 변화 ≥ −3% (더는 가파르게 내려가지 않음)
  돌파      = 종가 > R 그리고 종가 > 200일선
  A (되돌림)= 돌파 뒤 20봉 안에 저가 ≤ R×1.02 · 종가 ≥ R×0.98 · 종가 > 200일선 → **다음 봉 시가 매수**
              그 전에 종가 < R×0.98 이면 실패한 돌파로 보고 취소
  청산      = 종가 < R×0.95 (상자 안으로 되돌아감, "fail") 또는 종가 < 200일선×0.97 (추세 끝, "ma") → 다음 봉 시가
              익절 목표 없음 — Stage 2 가 끝날 때까지 든다(그림의 "Investor")
  한 종목에 한 포지션. 매수만.

변형 (함께 고정, 추가만):
  retest     ★ 주 규칙. 위 그대로
  breakout   되돌림을 기다리지 않고 돌파 다음 봉 시가 매수 (그림의 "Trader" 쪽)
  retest_vol retest + 돌파 봉 거래량 ≥ 직전 60봉 평균 × 1.5 (거래량이 있는 자료에서만. 없으면 매매 0건)

  python stage.py <일봉.csv>      # 그 종목의 오늘 상태와 과거 매매
주문 없음, 키 없음, AI 판단 없음, 표준 라이브러리만.
"""
import sys, csv

RULE_FIXED = "2026-12-08"
MA_N = 200
BASE_N = 60
PEAK_N = 250
DROP_MIN = 0.25
BASE_MAX_RETRACE = 0.5
MA_SLOPE_N = 20
MA_FLAT_PCT = -3.0
RETEST_N = 20
TOL = 0.02
FAIL_PCT = 5.0
MA_EXIT_PCT = 3.0
VOL_MULT = 1.5
MODES = ("retest", "breakout", "retest_vol")
PRIMARY = "retest"
MIN_BARS = max(BASE_N + PEAK_N, MA_N - 1 + BASE_N)   # 이 번호 봉부터 돌파를 판정할 수 있다


def sma(c, n=MA_N):
    out = [None] * len(c)
    s = 0.0
    for i, x in enumerate(c):
        s += x
        if i >= n:
            s -= c[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def base_at(h, l, c, ma, t, m=None):
    """t 봉 직전 60봉이 'Stage 4 뒤의 Stage 1 상자'인가. 맞으면 {R, L, peak, s}, 아니면 None.
    t 봉의 가격은 보지 않는다. 200일선 기울기는 m 봉(기본 t) 기준 — 오늘까지의 상자를 볼 때는 t=봉 수, m=마지막 봉."""
    m = t if m is None else m
    if t < MIN_BARS or ma[m] is None:
        return None
    s = t - BASE_N
    R = max(h[s:t]); L = min(l[s:t])
    if ma[s] is None or not c[s] < ma[s]:
        return None
    peak = max(h[s - PEAK_N:s])
    if peak <= 0 or (peak - L) / peak < DROP_MIN:
        return None
    if (R - L) > BASE_MAX_RETRACE * (peak - L):
        return None
    if (ma[m] / ma[m - MA_SLOPE_N] - 1) * 100 < MA_FLAT_PCT:
        return None
    return {"R": R, "L": L, "peak": peak, "s": s}


def breakout_at(h, l, c, ma, t, v=None):
    """t 봉이 상자 윗선과 200일선을 종가로 넘은 돌파 봉인가."""
    b = base_at(h, l, c, ma, t)
    if b is None or not (c[t] > b["R"] and c[t] > ma[t]):
        return None
    b["b"] = t
    b["vol_ok"] = None
    if v is not None:
        w = [x for x in v[b["s"]:t] if x is not None]
        avg = sum(w) / len(w) if w else 0
        b["vol_ok"] = bool(avg > 0 and v[t] is not None and v[t] >= VOL_MULT * avg)
    return b


def cols(bars):
    v = [b.get("v") for b in bars]
    return ([b["o"] for b in bars], [b["h"] for b in bars], [b["l"] for b in bars], [b["c"] for b in bars],
            v if any(x is not None for x in v) else None)


def run(bars, mode=PRIMARY, cost_pct=0.0):
    """상태 기계. (매매 목록, 마지막 상태) 를 낸다. 열린 포지션은 why='open' 으로 마지막 종가 평가."""
    o, h, l, c, v = cols(bars)
    ma = sma(c)
    n = len(bars)
    trades, pos, pend, sig = [], None, None, None
    for t in range(n):
        sig = None
        if pos is not None:
            why = None
            if t >= pos["i_in"]:
                if c[t] < pos["R"] * (1 - FAIL_PCT / 100.0):
                    why = "fail"
                elif c[t] < ma[t] * (1 - MA_EXIT_PCT / 100.0):
                    why = "ma"
            if why and t + 1 < n:
                trades.append(_close(bars, pos, t + 1, o[t + 1], why, cost_pct))
                pos = None
            continue
        if pend is not None:
            if t > pend["b"] + RETEST_N or c[t] < pend["R"] * (1 - TOL):
                pend = None
            elif l[t] <= pend["R"] * (1 + TOL) and c[t] > ma[t]:
                sig = dict(pend, sig=t)
                pend = None
        if sig is None and pend is None:
            b = breakout_at(h, l, c, ma, t, v)
            if b is not None:
                if mode == "breakout":
                    sig = dict(b, sig=t)
                elif mode == "retest" or (mode == "retest_vol" and b["vol_ok"]):
                    pend = b
        if sig is not None and t + 1 < n:
            pos = dict(sig, i_in=t + 1, px_in=o[t + 1])
            sig = None
    if pos is not None:
        trades.append(_close(bars, pos, n - 1, c[n - 1], "open", cost_pct))
    state = {"pos": pos, "pending": pend, "signal": sig, "ma": ma[n - 1] if n else None}
    return trades, state


def _close(bars, pos, i_out, px_out, why, cost_pct):
    return {"date_in": bars[pos["i_in"]]["date"], "date_out": bars[i_out]["date"], "i_in": pos["i_in"], "i_out": i_out,
            "i_break": pos["b"], "i_base": pos["s"], "px_in": pos["px_in"], "px_out": px_out,
            "R": pos["R"], "L": pos["L"], "peak": pos["peak"], "why": why, "days": i_out - pos["i_in"],
            "net_pct": (px_out / pos["px_in"] - 1) * 100 - cost_pct}


def backtest(bars, mode=PRIMARY, cost_pct=0.0):
    return run(bars, mode, cost_pct)[0]


def today(bars, mode=PRIMARY):
    """오늘 상태 한 줄: hold(보유) / signal(내일 시가 매수) / retest_wait(돌파함, 되돌림 대기) / base(상자 안, 돌파 대기) / none."""
    if len(bars) <= MIN_BARS:
        return {"state": "none", "why": "봉 부족"}
    o, h, l, c, v = cols(bars)
    tr, st = run(bars, mode)
    t = len(bars) - 1
    out = {"date": bars[t]["date"], "close": c[t], "ma200": st["ma"]}
    if st["pos"] is not None:
        p = st["pos"]
        out.update(state="hold", R=p["R"], px_in=p["px_in"], date_in=bars[p["i_in"]]["date"],
                   exit_below=max(p["R"] * (1 - FAIL_PCT / 100.0), st["ma"] * (1 - MA_EXIT_PCT / 100.0)))
    elif st["signal"] is not None:
        out.update(state="signal", R=st["signal"]["R"], L=st["signal"]["L"])
    elif st["pending"] is not None:
        p = st["pending"]
        out.update(state="retest_wait", R=p["R"], L=p["L"], buy_zone=[p["R"] * (1 - TOL), p["R"] * (1 + TOL)],
                   bars_left=p["b"] + RETEST_N - t)
    else:
        b = base_at(h, l, c, sma(c), t + 1, t)      # 오늘까지의 60봉이 상자인가 (내일 돌파 후보)
        if b is not None:
            out.update(state="base", R=b["R"], L=b["L"], to_break_pct=(b["R"] / c[t] - 1) * 100)
        else:
            out["state"] = "none"
    return out


def load_csv(path):
    out = []
    with open(path, encoding="utf-8") as fp:
        rows = list(csv.DictReader(fp))
    for r in rows:
        g = lambda *k: next((r[x] for x in k if r.get(x) not in (None, "")), None)
        b = {"date": r["date"], "o": float(g("o", "open")), "h": float(g("h", "high")), "l": float(g("l", "low")), "c": float(g("c", "close"))}
        vv = g("v", "volume")
        if vv is not None:
            b["v"] = float(vv)
        out.append(b)
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        bars = load_csv(p)
        print(p, today(bars))
        for t in backtest(bars):
            print("  %s → %s %-4s %+7.2f%% %4d봉  윗선 %.6g" % (t["date_in"], t["date_out"], t["why"], t["net_pct"], t["days"], t["R"]))
