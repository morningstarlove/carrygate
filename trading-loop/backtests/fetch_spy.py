"""backtests/fetch_spy.py — SPY 일봉을 data/spy_daily.csv 로 받는다 (표준 라이브러리만).

1순위: Stooq 무료 CSV (키 불필요)  https://stooq.com/q/d/l/?s=spy.us&i=d
막히면: Claude Code 세션의 TradingView MCP(get-ohlcv, AMEX:SPY, 1D) 결과를 같은 열 순서로 저장한다.
열: date,open,high,low,close,volume
"""
import csv
import io
import os
import sys
import urllib.request

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "spy_daily.csv")
URL = "https://stooq.com/q/d/l/?s=spy.us&i=d"


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    try:
        raw = urllib.request.urlopen(URL, timeout=60).read().decode("utf-8")
    except Exception as e:  # 네트워크 차단 등
        print("Stooq 다운로드 실패:", e)
        print("대안: TradingView MCP 로 AMEX:SPY 1D 를 받아 %s 에 저장하세요." % OUT)
        sys.exit(1)
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows or "Close" not in rows[0]:
        print("응답 형식이 예상과 다릅니다:", raw[:200]); sys.exit(1)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["date", "open", "high", "low", "close", "volume"])
        for r in rows:
            w.writerow([r["Date"], r["Open"], r["High"], r["Low"], r["Close"], r.get("Volume", "")])
    print("저장:", OUT, len(rows), "행", rows[0]["Date"], "~", rows[-1]["Date"])


if __name__ == "__main__":
    main()
