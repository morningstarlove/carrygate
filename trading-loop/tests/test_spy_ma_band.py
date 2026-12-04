"""가설 2 전략 검산. 실행: .venv/bin/python -m unittest tests.test_spy_ma_band"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "strategies"))
import spy_ma_band, spy_ma20


def make_rows(closes):
    return [{"date": "2024-%02d-%02d" % (1 + i // 28, 1 + i % 28), "open": c, "high": c, "low": c, "close": c, "volume": 1}
            for i, c in enumerate(closes)]


class TestBand(unittest.TestCase):
    def test_band_zero_equals_ma20(self):
        import random
        random.seed(1)
        closes, p = [], 100.0
        for _ in range(120):
            p *= 1 + random.uniform(-0.02, 0.02); closes.append(p)
        rows = make_rows(closes)
        a = spy_ma20.backtest(rows, 20, 5.0)[0]
        b = spy_ma_band.backtest(rows, 20, 0.0, 5.0)[0]
        for k in ("strategy_return_pct", "trades", "exposure_pct"):
            self.assertEqual(a[k], b[k])

    def test_band_holds_state_inside(self):
        # 평균 근처에서 흔들려도 띠 안이면 상태 유지 → 신호 0 유지
        rows = make_rows([10.0] * 5 + [10.1, 9.9, 10.1, 9.9])
        self.assertEqual(spy_ma_band.signals(rows, 5, 2.0)[-4:], [0, 0, 0, 0])
        # 띠 없음(0%)이면 매번 뒤집힘
        self.assertEqual(spy_ma_band.signals(rows, 5, 0.0)[-4:], [1, 0, 1, 0])

    def test_band_reduces_trades(self):
        import random
        random.seed(7)
        closes, p = [], 100.0
        for _ in range(300):
            p *= 1 + random.uniform(-0.015, 0.015); closes.append(p)
        rows = make_rows(closes)
        self.assertLessEqual(spy_ma_band.backtest(rows, 20, 2.0, 5.0)[0]["trades"],
                             spy_ma_band.backtest(rows, 20, 0.0, 5.0)[0]["trades"])


if __name__ == "__main__":
    unittest.main()
