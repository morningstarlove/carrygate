"""전략 계산 검산 (인터넷 불필요). 실행: .venv/bin/python -m unittest tests.test_spy_ma20"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "strategies"))
import spy_ma20


def make_rows(closes):
    return [{"date": "2024-01-%02d" % (i + 1), "open": c, "high": c, "low": c, "close": c, "volume": 1}
            for i, c in enumerate(closes)]


class TestSMA(unittest.TestCase):
    def test_sma(self):
        self.assertEqual(spy_ma20.sma([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])

    def test_signals(self):
        rows = make_rows([1, 2, 3, 2, 1])
        self.assertEqual(spy_ma20.signals(rows, 3), [None, None, 1, 0, 0])

    def test_uptrend_matches_buyhold_minus_fees(self):
        # 계속 오르면 한 번 사서 끝까지 들고 있어야 하고, 비용만큼만 단순보유보다 뒤진다
        rows = make_rows([float(10 + i) for i in range(12)])
        stats, curve, trades = spy_ma20.backtest(rows, window=3, fee_bps=0.0)
        self.assertEqual(stats["trades"], 1)
        self.assertAlmostEqual(stats["strategy_return_pct"],
                               (rows[-1]["close"] / rows[3]["open"] - 1) * 100, places=1)  # 지표는 소수 2자리 반올림

    def test_fee_reduces_return(self):
        rows = make_rows([float(10 + i) for i in range(12)])
        no_fee = spy_ma20.backtest(rows, 3, 0.0)[0]["strategy_return_pct"]
        fee = spy_ma20.backtest(rows, 3, 50.0)[0]["strategy_return_pct"]
        self.assertLess(fee, no_fee)

    def test_downtrend_stays_in_cash(self):
        rows = make_rows([float(20 - i) for i in range(12)])
        stats, _, _ = spy_ma20.backtest(rows, 3, 5.0)
        self.assertEqual(stats["trades"], 0)
        self.assertEqual(stats["strategy_return_pct"], 0.0)
        self.assertLess(stats["buyhold_return_pct"], 0)


if __name__ == "__main__":
    unittest.main()
