"""P46 스테이지 1→2 카드 재료 만들기: 실데이터 일봉 → 카드용 봉 CSV + 설명 JSON(200일선·윗선·진입·청산은 stage.py 가 실제로 낸 것).
재현: python scripts/stage_card.py
      python track_card.py --bars docs/cards/data/krx_005930_1d.csv --spec docs/cards/p46_stage.json --out docs/cards/p46_stage.svg
표준 라이브러리만, 인터넷 불필요. 규칙은 바꾸지 않는다.
예시 구간은 '실패 1건 + 성공 1건'이 함께 보이는 곳으로 골랐다(가장 좋았던 +248% 구간이 아니다).
"""
import csv, os, sys, json
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
import stage as S

SYM, FROM, TO, COST = "KRX_005930", "2022-03-02", "2024-08-30", 0.25
SRC = os.path.join(ROOT, "data", "bb_reentry", SYM + ".csv")
BARS_OUT = os.path.join(ROOT, "docs", "cards", "data", "krx_005930_1d.csv")
SPEC_OUT = os.path.join(ROOT, "docs", "cards", "p46_stage.json")


def ts(d):
    return int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def main():
    bars = S.load_csv(SRC)
    idx = [i for i, b in enumerate(bars) if FROM <= b["date"] <= TO]
    a, z = idx[0], idx[-1]
    with open(BARS_OUT, "w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["t", "o", "h", "l", "c", "v"])
        for b in bars[a:z + 1]:
            w.writerow([ts(b["date"]), b["o"], b["h"], b["l"], b["c"], 0])
    ma = S.sma([b["c"] for b in bars])
    lines = [{"name": "200일선", "color": "#888", "points": [[ts(bars[j]["date"]), round(ma[j], 1)] for j in range(a, z + 1)]}]
    markers, notes = [], []
    trades = [t for t in S.backtest(bars, S.PRIMARY, COST) if a <= t["i_in"] <= z]
    for n, t in enumerate(trades, 1):
        lo, hi = max(t["i_base"], a), min(t["i_out"], z)
        lines.append({"name": "윗선%d" % n, "color": "#d33", "points": [[ts(bars[j]["date"]), t["R"]] for j in range(lo, hi + 1)]})
        markers.append({"t": ts(bars[t["i_break"]]["date"]), "px": bars[t["i_break"]]["c"], "side": 1, "kind": "exit", "color": "#555"})
        markers.append({"t": ts(t["date_in"]), "px": t["px_in"], "side": 1, "kind": "entry", "color": "#1a7f37"})
        if t["i_out"] <= z:
            markers.append({"t": ts(t["date_out"]), "px": t["px_out"], "side": 1, "kind": "exit", "color": "#1a7f37", "pnl": round(t["net_pct"], 2)})
        why = {"fail": "상자 안으로 되돌아가 손절", "ma": "200일선 이탈 청산", "open": "보유 중"}[t["why"]]
        notes.append("%d) %s 매수 %s → %s %s %+.1f%%" % (n, t["date_in"][2:], format(int(t["px_in"]), ","), t["date_out"][2:], why, t["net_pct"]))
    spec = {
        "title": "P46 스테이지 1 → 2 전환 매수 — 바닥 상자를 넘은 뒤 첫 되돌림 A 에서 산다 (삼성전자 일봉, 실데이터)",
        "subtitle": "%s ~ %s. 회색 점선 = 200일선, 빨간 점선 = 코드가 잡은 바닥 상자 윗선(직전 60봉 최고 고가). 회색 원 = 돌파 봉, 초록 세모 = 매수(A), 초록 원 = 청산. 주문 없음."
                    % (bars[a]["date"], bars[z]["date"]),
        "venue": "krx",
        "logic": ["와인스타인 그림을 숫자로 고정: 고점 대비 −25% 이상 내린 뒤(Stage 4) 60봉을 하락 폭의 절반 안에서 기고(Stage 1) 200일선이 눕는다.",
                  "종가가 상자 윗선과 200일선을 함께 넘으면 돌파. 바로 사지 않고 윗선으로 되돌아와 버티는 날(A)을 기다린다.",
                  "A 에서 사면 손절(윗선 −5%)이 가깝고, 맞으면 Stage 2 전체를 든다 = 손익비."],
        "entry": "돌파 뒤 20봉 안: 저가 ≤ 윗선×1.02 · 종가 ≥ 윗선×0.98 · 종가 > 200일선 → 다음 날 시가 매수. 그 전에 종가가 윗선×0.98 아래면 취소.",
        "exit": "종가 < 윗선×0.95 (돌파 실패) 또는 종가 < 200일선×0.97 (상승 추세 끝) → 다음 날 시가. 익절 목표 없음.",
        "target": "이 그림: " + " · ".join(notes),
        "expected": "실데이터 15종목(2010~2026-11) 닫힌 34건: 건당 평균 +11.5%, 중앙값 −5.8%, 승률 29%, PF 3.21, t +1.31. 같은 일수 그냥 보유 대비 건당 +0.44%.",
        "prediction": "10번 중 7번은 −5~−10% 손절. 이익은 드문 큰 추세(삼성전자 +249%·SK하이닉스 +144%)에서 나온다 — 최고 1건을 빼면 합 +390% → +141%. 코인 16건은 평균 −1.1%.",
        "risk": "t 1.31 — 우연과 구별 안 됨(기준 3). 한 종목에 6년에 1번꼴이라 종목이 많아야 한다. 거래량 조건은 자료에 거래량이 없어 미확인. 갭 하락 손절 최악 −15.9%.",
        "next_check": "아직 트랙 아님 — 사용자 결정 대기(제안함 P46, docs/STAGE_PLAN.md 6절). A 면 한국 약 180종목 + 코인 12시장 순방향 20건에서 첫 판정.",
        "markers": markers, "lines": lines,
    }
    with open(SPEC_OUT, "w", encoding="utf-8") as fp:
        json.dump(spec, fp, ensure_ascii=False, indent=1)
    print("봉", z - a + 1, "| 거래", len(trades), "|", " / ".join(notes))


if __name__ == "__main__":
    main()
