"""매물대(Volume Profile) 사전 연구 — 규칙 추가 없음, 기저율 대비 우위만 잰다 (2026-12-02, 제안함 P45).

묻는 것: "거래가 많이 쌓인 가격대(HVN·POC)에 닿으면 반등/막힘이 다른 가격대보다 더 자주 일어나는가?"
        "거래가 적은 가격대(LVN)는 더 빨리 지나가는가?"
정의는 결과를 보기 전에 고정했다. 매물대는 **그날 이전 봉만으로** 계산한다(미래 봉 금지).
`--lookahead` 줄은 일부러 미래 봉을 섞은 "사후 차트" 버전 — 화면 전체 프로파일(Visible Range)이 왜 잘 맞아 보이는지 재는 용도.

재현: python scripts/vp_check.py   (표준 라이브러리만, 인터넷 불필요)
"""
import csv, glob, math, os, sys

# ---- 고정 정의 (결과 보기 전, 2026-12-02) ----
LOOKBACK = 120      # 매물대 계산 창: 직전 120 일봉(약 6개월, 글의 차트 길이)
BINS = 24           # 가격 칸 수 (TradingView 기본 Row Size 24)
HVN_TOP = 6         # 거래량 상위 6칸(25%) = HVN, 1위 = POC. 하위 6칸 = LVN
ATR_N = 20
FRESH = 5           # 직전 5봉 동안 그 경계에 닿지 않았을 때만 "새로 닿음"
BREACH_BARS = 5     # 닿은 뒤 5봉 안에 종가가 칸 반대편을 넘으면 "뚫림"
RACE_ATR = 1.0      # 닿은 날 종가 진입, +1ATR 먼저냐 -1ATR 먼저냐
RACE_BARS = 20
FWD = 10
COST = 0.10         # 왕복 수수료+슬리피지 %
ALT_LOOKBACKS = (60, 250)   # 견고성 확인용(같은 정의, 창 길이만)
SKIP = {"AGG", "BIL", "IEF"}  # 채권·현금 ETF (MA_CONVERGENCE_REVIEW 와 같은 이유)


def load(path):
    out = []
    for r in csv.DictReader(open(path)):
        g = lambda *ks: next(float(r[k]) for k in ks if k in r and r[k] != "")
        try:
            out.append((g("o", "open"), g("h", "high"), g("l", "low"), g("c", "close"), g("v", "volume")))
        except (StopIteration, ValueError):
            continue
    return [b for b in out if b[1] > b[2] > 0 and b[4] > 0]


def atr_series(bars):
    tr = [bars[0][1] - bars[0][2]]
    for i in range(1, len(bars)):
        o, h, l, c, v = bars[i]; pc = bars[i - 1][3]
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    out = [None] * len(bars); s = 0.0
    for i, x in enumerate(tr):
        s += x
        if i >= ATR_N: s -= tr[i - ATR_N]
        if i >= ATR_N - 1: out[i] = s / ATR_N
    return out


def profile(win):
    """봉마다 거래량을 저가~고가에 고르게 나눠 BINS 칸에 쌓는다. (lo, 칸폭, 칸별 거래량)"""
    lo = min(b[2] for b in win); hi = max(b[1] for b in win); w = (hi - lo) / BINS
    vol = [0.0] * BINS
    for o, h, l, c, v in win:
        a = min(BINS - 1, int((l - lo) / w)); z = min(BINS - 1, int((h - lo) / w))
        for k in range(a, z + 1):
            top = min(h, lo + (k + 1) * w); bot = max(l, lo + k * w)
            vol[k] += v * max(0.0, top - bot) / (h - l)
    return lo, w, vol


def kinds(vol):
    order = sorted(range(BINS), key=lambda k: -vol[k])
    t = ["MID"] * BINS
    for k in order[:HVN_TOP]: t[k] = "HVN"
    for k in order[-HVN_TOP:]: t[k] = "LVN"
    return t, order[0]


def race(bars, i, entry, a, d):
    """d=+1 롱 / -1 숏. 손절을 먼저 본다(보수적). 수수료 뺀 순 %."""
    stop = entry - d * RACE_ATR * a; tgt = entry + d * RACE_ATR * a
    end = min(i + RACE_BARS, len(bars) - 1)
    for j in range(i + 1, end + 1):
        o, h, l, c, v = bars[j]
        if (l <= stop) if d > 0 else (h >= stop):
            px = min(o, stop) if d > 0 else max(o, stop)
            return 0, d * (px / entry - 1) * 100 - COST
        if (h >= tgt) if d > 0 else (l <= tgt):
            return 1, d * (tgt / entry - 1) * 100 - COST
    r = d * (bars[end][3] / entry - 1) * 100 - COST
    return (1 if r > 0 else 0), r


def study(bars, lookback, lookahead=False):
    """닿음 사건(지지=위에서, 저항=아래에서)과 칸 진입 사건(통과 속도)을 모은다."""
    a = atr_series(bars); touch = []; cross = []
    half = lookback // 2
    start = lookback + ATR_N; stop_i = len(bars) - RACE_BARS - 1 - (half if lookahead else 0)
    for i in range(start, stop_i):
        if a[i - 1] is None or a[i - 1] <= 0: continue
        win = bars[i - half:i + half] if lookahead else bars[i - lookback:i]
        lo = min(b[2] for b in win); hi = max(b[1] for b in win); w = (hi - lo) / BINS
        if w <= 0: continue
        o, h, l, c, v = bars[i]; pc = bars[i - 1][3]
        if not (lo <= pc < hi): continue
        pb = min(BINS - 1, int((pc - lo) / w)); prof = None
        for d in (+1, -1):                       # +1 = 위에서 내려와 닿음(지지 시험, 롱), -1 = 저항 시험(숏)
            b = pb - d
            if not 0 <= b < BINS: continue
            level = lo + pb * w if d > 0 else lo + (pb + 1) * w      # 닿는 경계
            far = lo + b * w if d > 0 else lo + (b + 1) * w          # 칸 반대편
            hit = l <= level if d > 0 else h >= level
            if not hit: continue
            prev = bars[i - FRESH:i]
            if (min(x[2] for x in prev) <= level) if d > 0 else (max(x[1] for x in prev) >= level): continue
            if prof is None: prof = profile(win); kd, poc = kinds(prof[2])
            br = any(((bars[j][3] < far) if d > 0 else (bars[j][3] > far)) for j in range(i, i + BREACH_BARS))
            win_, net = race(bars, i, c, a[i - 1], d)
            fwd = d * (bars[i + FWD][3] / c - 1) * 100
            touch.append({"d": d, "k": kd[b], "poc": b == poc, "hold": not br, "win": win_, "net": net, "fwd": fwd})
        cb = int((c - lo) / w) if lo <= c < hi else None
        if cb is not None and abs(cb - pb) == 1:  # 종가가 옆 칸으로 들어감 → 그 칸을 끝까지 지나가나, 되돌아오나
            d = cb - pb
            if prof is None: prof = profile(win); kd, poc = kinds(prof[2])
            top = lo + (cb + 1) * w; bot = lo + cb * w; res = None
            for j in range(i + 1, min(i + 1 + RACE_BARS, len(bars))):
                cj = bars[j][3]
                if (cj >= top) if d > 0 else (cj < bot): res = (1, j - i); break
                if (cj < bot) if d > 0 else (cj >= top): res = (0, j - i); break
            if res: cross.append({"k": kd[cb], "go": res[0], "n": res[1]})
    return touch, cross


def mean(xs): return sum(xs) / len(xs) if xs else float("nan")


def tstat(a, b):
    if len(a) < 2 or len(b) < 2: return float("nan")
    va = sum((x - mean(a)) ** 2 for x in a) / (len(a) - 1); vb = sum((x - mean(b)) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    return (mean(a) - mean(b)) / se if se else float("nan")


def row(label, ev):
    if not ev: print("    %-10s 0건" % label); return
    print("    %-10s %5d건  버팀 %5.1f%%  1ATR 승률 %5.1f%%  순 %+6.3f%%  %d봉 뒤 %+6.3f%%" % (
        label, len(ev), mean([e["hold"] for e in ev]) * 100, mean([e["win"] for e in ev]) * 100,
        mean([e["net"] for e in ev]), FWD, mean([e["fwd"] for e in ev])))


def report(title, touch, cross):
    print("== " + title)
    for d, name in ((+1, "지지 시험(위에서 닿음 → 롱)"), (-1, "저항 시험(아래서 닿음 → 숏)")):
        ev = [e for e in touch if e["d"] == d]
        print("  " + name)
        hv = [e for e in ev if e["k"] == "HVN"]; rest = [e for e in ev if e["k"] != "HVN"]
        row("POC", [e for e in ev if e["poc"]]); row("HVN", hv)
        row("MID", [e for e in ev if e["k"] == "MID"]); row("LVN", [e for e in ev if e["k"] == "LVN"])
        row("HVN 아님", rest)
        print("    HVN − 나머지: 순 %+.3f%%p (t=%.2f), 버팀 %+.1f%%p (t=%.2f)" % (
            mean([e["net"] for e in hv]) - mean([e["net"] for e in rest]), tstat([e["net"] for e in hv], [e["net"] for e in rest]),
            (mean([e["hold"] for e in hv]) - mean([e["hold"] for e in rest])) * 100,
            tstat([float(e["hold"]) for e in hv], [float(e["hold"]) for e in rest])))
    print("  통과 속도(종가가 옆 칸에 들어간 뒤)")
    for k in ("HVN", "MID", "LVN"):
        ev = [e for e in cross if e["k"] == k]
        if ev: print("    %-4s %5d건  끝까지 통과 %5.1f%%  결판까지 평균 %.2f봉" % (k, len(ev), mean([e["go"] for e in ev]) * 100, mean([e["n"] for e in ev])))
    hv = [float(e["n"]) for e in cross if e["k"] == "HVN"]; lv = [float(e["n"]) for e in cross if e["k"] == "LVN"]
    print("    LVN − HVN 결판 봉수 %+.2f (t=%.2f)" % (mean(lv) - mean(hv), tstat(lv, hv)))
    print()


if __name__ == "__main__":
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    etf = [p for p in sorted(glob.glob(os.path.join(root, "data/etf/*.csv"))) if os.path.basename(p)[:-4] not in SKIP]
    groups = {"미국 ETF 7개 (2006~2026 일봉)": etf,
              "BTC/USD Bitstamp (2013~2026 일봉)": [os.path.join(root, "docs/cards/data/bitstamp_btcusd_1d_all.csv")]}
    data = {g: [load(p) for p in ps] for g, ps in groups.items()}
    runs = [("기본: 직전 %d봉" % LOOKBACK, LOOKBACK, False)]
    runs += [("견고성: 직전 %d봉" % n, n, False) for n in ALT_LOOKBACKS]
    runs += [("사후 차트(미래 봉 %d개 섞음 — 실전 불가)" % (LOOKBACK // 2), LOOKBACK, True)]
    for label, lb, la in runs:
        print("#### " + label)
        for g, series in data.items():
            T = []; C = []
            for bars in series:
                t, c = study(bars, lb, la); T += t; C += c
            report(g, T, C)
