"""가설 3 전략 검산. 실행: .venv/bin/python -m unittest tests.test_spy_ma_band_stop"""
import os, sys, unittest, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "strategies"))
import spy_ma_band, spy_ma_band_stop


def make_rows(closes):
    return [{"date": "2024-%02d-%02d" % (1 + i // 28, 1 + i % 28), "open": c, "high": c, "low": c, "close": c, "volume": 1}
            for i, c in enumerate(closes)]


def random_rows(seed, n=300, vol=0.015):
    random.seed(seed)
    closes, p = [], 100.0
    for _ in range(n):
        p *= 1 + random.uniform(-vol, vol); closes.append(p)
    return make_rows(closes)


class TestStop(unittest.TestCase):
    def test_no_stop_equals_band(self):
        rows = random_rows(3)
        a = spy_ma_band.backtest(rows, 20, 2.0, 5.0)[0]
        b = spy_ma_band_stop.backtest(rows, 20, 2.0, None, 5.0)[0]
        for k in ("strategy_return_pct", "trades", "exposure_pct"):
            self.assertEqual(a[k], b[k])

    def test_stop_triggers_and_caps_loss(self):
        # 20일 동안 오른 뒤 하루 8% 급락: 띠는 아직 위라 안 팔지만 손절은 판다
        up = [100.0 + i for i in range(25)]
        rows = make_rows(up + [up[-1] * 0.92] + [up[-1] * 0.92] * 3)
        s_stop, _, tr = spy_ma_band_stop.backtest(rows, 5, 0.0, 5.0, 0.0)
        s_none = spy_ma_band_stop.backtest(rows, 5, 0.0, None, 0.0)[0]
        self.assertEqual(s_stop["stop_exits"], 1)
        self.assertEqual(tr[0][5], "손절")
        self.assertLessEqual(s_stop["strategy_max_dd_pct"], s_none["strategy_max_dd_pct"])

    def test_reentry_rule2_fresh_signal(self):
        # 급락으로 손절 → 짧은 평균(5일)은 아래로 꺾였다가 다시 위로: 띠 신호 0→1 (규칙 ②) 로 재진입
        up = [100.0 + i for i in range(25)]          # 최고 124
        rows = make_rows(up + [114.0, 115.0, 120.0, 125.0, 126.0, 127.0])
        s, _, tr = spy_ma_band_stop.backtest(rows, 5, 0.0, 5.0, 0.0)
        self.assertEqual(s["stop_exits"], 1)
        self.assertEqual(len(tr), 2)
        self.assertEqual(tr[1][0], rows[28]["date"])  # 120 마감(신호 0→1) 다음 날 시가 재진입

    def test_reentry_rule1_new_high(self):
        # 긴 평균(20일)은 꺾이지 않아 신호가 계속 1 → 손절 당시 최고가(124)를 넘는 종가 뒤에만 재진입 (규칙 ①)
        up = [100.0 + i for i in range(25)]
        tail = [116.0, 117.0, 118.0, 119.0, 120.0, 121.0, 122.0, 123.0, 124.0, 125.0, 126.0]
        rows = make_rows(up + tail)
        s, _, tr = spy_ma_band_stop.backtest(rows, 20, 0.0, 5.0, 0.0)
        self.assertEqual(s["stop_exits"], 1)
        self.assertEqual(len(tr), 2)
        idx_125 = 25 + tail.index(125.0)
        self.assertEqual(tr[1][0], rows[idx_125 + 1]["date"])

if __name__ == "__main__":
    unittest.main()
