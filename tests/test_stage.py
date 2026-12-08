# -*- coding: utf-8 -*-
"""스테이지 1→2 전환 매수(stage.py, 제안함 P46) 단위시험. 인터넷 불필요."""
import os, sys, glob, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import stage as S

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def bar(i, c, spread=1.0, v=100.0):
    return {"date": "d%04d" % i, "o": c, "h": c + spread, "l": c - spread, "c": c, "v": v}


def story(after, brk_vol=100.0):
    """300 → 100 으로 300봉 하락(Stage 4) → 100~108 상자 240봉(Stage 1) → 115 돌파 → after(종가 목록)."""
    cs = [300 - 200 * i / 300.0 for i in range(300)]
    cs += [101 + 3 * (1 - abs(2 * ((i % 20) / 20.0) - 1)) * 2 for i in range(240)]      # 101 ~ 107
    bars = [bar(i, c) for i, c in enumerate(cs)]
    bars.append(bar(len(bars), 115.0, v=brk_vol))                                        # 돌파 봉 (540)
    for c in after:
        bars.append(bar(len(bars), c))
    return bars


RISE = [118, 114, 109.5, 112, 116] + [116 + 2 * i for i in range(1, 120)]               # 109.5 봉이 되돌림(A)
CRASH = [300, 250, 200, 150, 100, 80, 80]


class TestRule(unittest.TestCase):
    def test_sma(self):
        m = S.sma([1, 2, 3, 4, 5], 3)
        self.assertEqual(m[:2], [None, None])
        self.assertEqual(m[2:], [2.0, 3.0, 4.0])

    def test_breakout_bar_found_once_base_is_complete(self):
        bars = story(RISE)
        o, h, l, c, v = S.cols(bars)
        ma = S.sma(c)
        b = S.breakout_at(h, l, c, ma, 540, v)
        self.assertIsNotNone(b)
        self.assertAlmostEqual(b["R"], 108.0)                    # 상자 윗선 = 직전 60봉 최고 고가
        self.assertAlmostEqual(b["L"], 100.0)
        self.assertGreaterEqual((b["peak"] - b["L"]) / b["peak"], S.DROP_MIN)
        self.assertIsNone(S.breakout_at(h, l, c, ma, 539, v))    # 상자 안의 봉은 돌파가 아니다

    def test_retest_buys_next_open_after_pullback(self):
        bars = story(RISE)
        tr = S.backtest(bars, "retest", 0.25)
        self.assertEqual(len(tr), 1)
        t = tr[0]
        self.assertEqual(t["i_break"], 540)
        self.assertEqual(t["i_in"], 544)                         # 되돌림 봉(543, 저가 108.5 ≤ 108×1.02) 다음 봉 시가
        self.assertAlmostEqual(t["px_in"], 112.0)
        self.assertEqual(t["why"], "open")                       # 추세가 살아 있어 아직 보유
        self.assertGreater(t["net_pct"], 100)

    def test_breakout_mode_buys_right_after_breakout(self):
        t = S.backtest(story(RISE), "breakout")[0]
        self.assertEqual(t["i_in"], 541)
        self.assertAlmostEqual(t["px_in"], 118.0)

    def test_failed_breakout_is_cancelled_in_retest_but_stopped_in_breakout(self):
        bars = story([112, 104, 103, 102, 101, 101, 101])        # 종가 104 < 108×0.98 → 취소
        self.assertEqual(S.backtest(bars, "retest"), [])
        t = S.backtest(bars, "breakout", 0.2)[0]
        self.assertEqual(t["why"], "fail")                       # 종가 < 윗선×0.95 → 다음 봉 시가 청산
        self.assertLess(t["net_pct"], 0)

    def test_no_retest_within_window_means_no_trade(self):
        bars = story([120 + i for i in range(60)])               # 되돌아오지 않고 그냥 간다
        self.assertEqual(S.backtest(bars, "retest"), [])
        self.assertEqual(len(S.backtest(bars, "breakout")), 1)

    def test_exit_when_close_falls_below_ma(self):
        bars = story(RISE + CRASH)
        t = S.backtest(bars, "retest", 0.25)[0]
        self.assertEqual(t["why"], "ma")
        self.assertEqual(t["px_out"], bars[t["i_out"]]["o"])     # 신호 다음 봉 시가
        self.assertAlmostEqual(t["net_pct"], (t["px_out"] / t["px_in"] - 1) * 100 - 0.25)

    def test_no_trade_without_prior_decline(self):
        cs = [100 + 3 * (1 - abs(2 * ((i % 20) / 20.0) - 1)) for i in range(600)] + [112, 108, 112, 120]
        bars = [bar(i, c) for i, c in enumerate(cs)]
        for m in S.MODES:
            self.assertEqual(S.backtest(bars, m), [])

    def test_volume_variant(self):
        self.assertEqual(S.backtest(story(RISE, brk_vol=100.0), "retest_vol"), [])       # 평균의 1배 → 미달
        self.assertEqual(len(S.backtest(story(RISE, brk_vol=200.0), "retest_vol")), 1)   # 2배 → 통과
        nov = [{k: x for k, x in b.items() if k != "v"} for b in story(RISE, brk_vol=200.0)]
        self.assertEqual(S.backtest(nov, "retest_vol"), [])                              # 거래량 없는 자료 → 0건
        self.assertEqual(len(S.backtest(nov, "retest")), 1)

    def test_today_states(self):
        full = story(RISE)
        self.assertEqual(S.today(full[:540])["state"], "base")
        self.assertEqual(S.today(full[:542])["state"], "retest_wait")
        st = S.today(full[:544])
        self.assertEqual(st["state"], "signal")                  # 내일 시가 매수
        self.assertEqual(S.today(full)["state"], "hold")
        self.assertEqual(S.today(full[:100])["state"], "none")


class TestRealData(unittest.TestCase):
    FILES = sorted(glob.glob(os.path.join(ROOT, "data", "bb_reentry", "*.csv")))

    def test_no_lookahead_on_real_bars(self):
        """앞쪽 봉만 줘도 그때까지 닫힌 매매는 전체 자료로 돌린 것과 같아야 한다."""
        for f in self.FILES[:6]:
            bars = S.load_csv(f)
            full = [t for t in S.backtest(bars, "retest", 0.2) if t["why"] != "open"]
            for cut in (len(bars) * 2 // 3, len(bars) - 200):
                part = [t for t in S.backtest(bars[:cut], "retest", 0.2) if t["why"] != "open"]
                self.assertEqual(part, [t for t in full if t["i_out"] < cut], os.path.basename(f))

    def test_pinned_counts(self):
        """규칙이 모르는 사이 바뀌면 여기서 걸린다 (2026-12-08 실측: 닫힌 매매 retest 34 · breakout 42)."""
        n = {m: 0 for m in S.MODES}
        for f in self.FILES:
            bars = S.load_csv(f)
            for m in S.MODES:
                n[m] += sum(1 for t in S.backtest(bars, m) if t["why"] != "open")
        self.assertEqual(len(self.FILES), 15)
        self.assertEqual(n, {"retest": 34, "breakout": 42, "retest_vol": 0})


if __name__ == "__main__":
    unittest.main()
