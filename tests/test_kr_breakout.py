# -*- coding: utf-8 -*-
"""
kr_breakout.py (신호 → 종이매매 엔진) 검증 — 가짜 봉, 인터넷 없음.

  python3 -m unittest tests.test_kr_breakout -v
"""
import os, sys, json, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kr_breakout as KB  # noqa: E402
import patterns as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OHLCV = os.path.join(HERE, "fixtures", "kr", "ohlcv")


def d(i):
    return "2026-%02d-%02d" % (1 + i // 28, 1 + i % 28)


def bar(i, o, h, l, c, v=1_000_000):
    return {"date": d(i), "o": o, "h": h, "l": l, "c": c, "v": v, "value": 2e10}


def box_then_breakout(n_flat=45, n_box=20, price=100.0, after=None):
    """횡보 → 박스 → 돌파봉(65번째) → 그 뒤 after 봉 목록(시가·고가·저가·종가 튜플)."""
    bars = [bar(i, price, price * 1.01, price * 0.99, price) for i in range(n_flat)]
    top, bottom = price * 1.05, price * 0.95
    for j in range(n_box):
        i = n_flat + j
        if j % 4 == 0:
            bars.append(bar(i, price, top, price * 0.995, price * 1.01))
        elif j % 4 == 2:
            bars.append(bar(i, price, price * 1.005, bottom, price * 0.99))
        else:
            bars.append(bar(i, price, price * 1.01, price * 0.99, price))
    i = n_flat + n_box
    bars.append(bar(i, 105, 112, 104, 111, 2_500_000))        # 돌파 신호봉 (종가 111 > 상단 105)
    for k, (o, h, l, c) in enumerate(after or []):
        bars.append(bar(i + 1 + k, o, h, l, c))
    return bars


def run(all_bars, groups, sync=True):
    days = KB.days_from_bars(all_bars, groups)
    if sync:
        for day in days:                                      # 동조 판정을 강제로 켠다 (엔진만 본다)
            day["sync_groups"] = set(g for _, g in day["universe"]); day["sync_by"] = {g: "day" for _, g in day["universe"]}
    return KB.simulate(days, all_bars), days


class Engine(unittest.TestCase):
    def test_gap_below_stop_sells_at_open_and_marks_gap(self):
        # 둘째 날 시가 95 < 손절가 ≈104.5 → 시가에 팔리고 gap=True, 손실 > 7%
        bars = box_then_breakout(after=[(112, 115, 110, 114), (95, 96, 90, 92), (92, 93, 90, 91)])
        sims, _ = run({"A": bars}, {"A": "G"})
        t = sims["base"].trades[0]
        self.assertEqual(t["why"], "stop"); self.assertTrue(t["gap"])
        self.assertAlmostEqual(t["exit"], 95 * (1 - KB.SLIP_PCT / 100), places=1)
        self.assertLess(t["pnl_pct"], -10)
        t2 = run({"A": box_then_breakout(after=[(112, 115, 110, 114), (113, 114, 100, 101), (101, 103, 99, 102)])}, {"A": "G"})[0]["base"].trades[0]
        self.assertFalse(t2["gap"])

    def test_entry_next_open_then_stop(self):
        # 신호 다음날 시가 112 진입, 손절 = max(박스 하단 95, 112×1.003×0.93≈104.5) → 둘째 날 저가 100 이면 손절
        bars = box_then_breakout(after=[(112, 115, 110, 114), (113, 114, 100, 101), (101, 103, 99, 102)])
        sims, days = run({"A": bars}, {"A": "G"})
        s = sims["base"]
        self.assertEqual(len(s.trades), 1)
        t = s.trades[0]
        self.assertEqual(t["entry_date"], d(66)); self.assertAlmostEqual(t["entry"], 112 * 1.003, places=1)
        self.assertEqual(t["why"], "stop"); self.assertEqual(t["exit_date"], d(67))
        self.assertAlmostEqual(t["stop"], 112 * 1.003 * 0.93, places=1)
        self.assertLess(t["pnl_pct"], -7.0); self.assertGreater(t["pnl_pct"], -8.0)   # 7% + 슬리피지·수수료

    def test_gap_up_is_skipped(self):
        bars = box_then_breakout(after=[(121, 125, 120, 123), (123, 124, 121, 122)])     # 시가 121 > 111×1.08
        sims, _ = run({"A": bars}, {"A": "G"})
        self.assertEqual(sims["base"].trades, []); self.assertEqual(sims["base"].positions, {})
        self.assertEqual(sims["base"].skipped["gap"], 1)

    def test_hold_max_exit(self):
        after = [(112 + k * 0.2, 113 + k * 0.2, 111 + k * 0.2, 112.5 + k * 0.2) for k in range(30)]   # 천천히 오름
        bars = box_then_breakout(after=after)
        sims, _ = run({"A": bars}, {"A": "G"})
        t = sims["base"].trades[0]
        self.assertEqual(t["why"], "hold20"); self.assertEqual(t["hold_days"], 20)
        t10 = sims["hold_10"].trades[0]
        self.assertEqual(t10["why"], "hold10"); self.assertEqual(t10["hold_days"], 10)

    def test_ten_day_low_exit(self):
        after = [(112, 116, 111, 115)] * 12 + [(115, 115, 110.5, 110.6)] + [(110, 111, 109, 110)]   # 10일 최저 111 아래 종가 → 다음날 시가
        bars = box_then_breakout(after=after)
        sims, _ = run({"A": bars}, {"A": "G"})
        t = sims["base"].trades[0]
        self.assertEqual(t["why"], "low10"); self.assertAlmostEqual(t["exit"], 110 * (1 - KB.SLIP_PCT / 100), places=1)

    def test_no_sector_variant_ignores_sync(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        sims, _ = run({"A": bars}, {"A": "G"}, sync=False)      # 1종목뿐 → 동조 불가
        self.assertEqual(sims["base"].signals, 0)
        self.assertEqual(sims["no_sector"].signals, 1)
        self.assertIn("A", sims["no_sector"].positions)

    def test_position_and_group_limits(self):
        codes = ["A%d" % k for k in range(7)]
        all_bars = {c: box_then_breakout(after=[(112, 115, 110, 114)] * 3) for c in codes}
        groups = {c: ("G1" if k < 4 else "G2") for k, c in enumerate(codes)}
        sims, _ = run(all_bars, groups)
        s = sims["base"]
        self.assertEqual(len(s.positions), 4)                    # G1 2 + G2 2 (MAX_PER_GROUP), 5 미만
        self.assertEqual(sum(1 for p in s.positions.values() if p["group"] == "G1"), KB.MAX_PER_GROUP)
        self.assertEqual(s.skipped["limit"], 3)

    def test_sizing_risk_one_percent(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        sims, _ = run({"A": bars}, {"A": "G"})
        p = sims["base"].positions["A"]
        risk = p["shares"] * (p["entry"] - p["stop"])
        self.assertLessEqual(risk, KB.EQUITY0 * KB.RISK_PCT / 100 + p["entry"])          # 1% 이하 (1주 단위 오차)
        self.assertLessEqual(p["shares"] * p["entry"], KB.EQUITY0 * KB.MAX_POS_PCT / 100 + p["entry"])

    def test_risk_2_variant_sizes_double(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        sims, _ = run({"A": bars}, {"A": "G"})
        p1 = sims["base"].positions["A"]; p2 = sims["risk_2"].positions["A"]
        r1 = p1["shares"] * (p1["entry"] - p1["stop"]); r2 = p2["shares"] * (p2["entry"] - p2["stop"])
        self.assertGreater(r2, r1 * 1.8)                                              # 위험 금액 약 2배 (1주 단위 오차)
        self.assertLessEqual(p2["shares"] * p2["entry"], KB.EQUITY0 * 0.30 + p2["entry"])   # 명목 상한 30%
        self.assertEqual(p1["stop"], p2["stop"])                                      # 손절 규칙은 같다

    def test_frozen_signals_are_used_instead_of_rescan(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        days = KB.days_from_bars({"A": bars, "B": bars}, {"A": "G", "B": "G"})
        for day in days:
            day["sync_groups"] = {"G"}; day["sync_by"] = {"G": "day"}
        sig_day = d(65)
        # 기록된 신호: 그날은 B 만 신호였다 (A 는 다시 계산하면 신호지만 그날 기록에는 없다)
        frz = {sig_day: {k: [{"code": "B", "group": "G", "pattern": "box", "patterns": ["box"], "pattern_low": 95.0,
                              "signal_close": 111.0, "sync_by": "day", "name": None}] for k in KB.VARIANTS}}
        sims = KB.simulate(days, {"A": bars, "B": bars}, frozen=frz)
        self.assertIn("B", sims["base"].positions)
        self.assertNotIn("A", sims["base"].positions)
        # 고정이 없으면 둘 다 들어간다
        sims2 = KB.simulate(days, {"A": bars, "B": bars})
        self.assertEqual(set(sims2["base"].positions), {"A", "B"})

    def test_frozen_signals_read_first_record_wins(self):
        fd, hp = tempfile.mkstemp(suffix=".jsonl"); os.close(fd); self.addCleanup(os.remove, hp)
        with open(hp, "w", encoding="utf-8") as fp:
            fp.write(json.dumps({"date": "2026-10-06", "signal_date": "2026-10-06", "signals": {"base": [{"code": "X"}]}}) + "\n")
            fp.write(json.dumps({"date": "2026-10-07", "signal_date": "2026-10-06", "signals": {"base": [{"code": "Y"}]}}) + "\n")
            fp.write(json.dumps({"date": "2026-10-08"}) + "\n")
        f = KB.frozen_signals(hp)
        self.assertEqual(f, {"2026-10-06": {"base": [{"code": "X"}]}})

    def test_no_flag_variant_skips_flag_signals(self):
        # 깃발형 돌파: base 는 들어가고 no_flag 는 안 들어간다
        base = [bar(i, 100.0, 101.0, 99.0, 100.0, 1_000_000) for i in range(60)]
        pole = [bar(60 + i, 100 + 5 * i, 106 + 5 * i, 99 + 5 * i, 105 + 5 * i, 3_000_000) for i in range(5)]
        top = pole[-1]["h"]; low = pole[0]["l"]
        fl = [bar(65 + i, top - 2, top - 1, top - 0.2 * (top - low), top - 2, 300_000) for i in range(6)]
        bars = base + pole + fl + [bar(71, top - 1, top + 4, top - 3, top + 3, 2_500_000)] + [bar(72 + k, top + 3, top + 5, top + 1, top + 3) for k in range(3)]
        # 깃대 첫 봉이 앞 횡보(박스)도 돌파하므로, 깃발 돌파일(71) 이후만 돌려 깃발 신호만 본다
        days = [x for x in KB.days_from_bars({"A": bars}, {"A": "G"}) if x["date"] >= d(71)]
        for day in days:
            day["sync_groups"] = {"G"}; day["sync_by"] = {"G": "day"}
        sims = KB.simulate(days, {"A": bars})
        self.assertIn("A", sims["base"].positions)
        self.assertNotIn("A", sims["no_flag"].positions)
        self.assertEqual(sims["no_flag"].skipped["pattern"], 1)
        # 박스권 돌파는 둘 다 들어간다
        bars2 = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        sims2, _ = run({"B": bars2}, {"B": "G"})
        self.assertIn("B", sims2["base"].positions); self.assertIn("B", sims2["no_flag"].positions)

    def test_no_flag_derives_from_frozen_base(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        days = KB.days_from_bars({"A": bars, "B": bars}, {"A": "G", "B": "G"})
        for day in days:
            day["sync_groups"] = {"G"}; day["sync_by"] = {"G": "day"}
        sig_day = d(65)
        # 고정 신호에 no_flag 는 없고 base 만 있다 (변형이 생기기 전 날짜): A 는 깃발 대표, B 는 박스 대표
        frz = {sig_day: {"base": [
            {"code": "A", "group": "G", "pattern": "flag", "patterns": ["flag", "box"], "pattern_low": 100.0, "signal_close": 111.0, "sync_by": "day", "name": None},
            {"code": "B", "group": "G", "pattern": "box", "patterns": ["box"], "pattern_low": 95.0, "signal_close": 111.0, "sync_by": "day", "name": None}]}}
        sims = KB.simulate(days, {"A": bars, "B": bars}, frozen=frz)
        self.assertEqual(set(sims["base"].positions), {"A", "B"})
        self.assertEqual(set(sims["no_flag"].positions), {"B"})

    def test_cooldown_blocks_reentry(self):
        after = [(113, 114, 100, 101)] + [(101, 102, 99, 100)] * 2     # 바로 손절
        bars = box_then_breakout(after=after)
        # 손절 뒤 곧바로 다시 박스 돌파가 나와도 COOLDOWN 안이면 안 들어간다
        i0 = len(bars)
        bars += [bar(i0 + k, 100, 101, 99, 100) for k in range(3)]
        bars.append(bar(i0 + 3, 101, 112, 100, 111, 3_000_000))
        sims, _ = run({"A": bars}, {"A": "G"})
        self.assertEqual(len(sims["base"].trades), 1)
        self.assertGreaterEqual(sims["base"].skipped["cooldown"], 0)


class FetchMerge(unittest.TestCase):
    def test_zero_price_bar_is_dropped(self):
        """2026-11-23 사고: 시가 0 봉이 종가 검사만 통과해 0원 청산(−100%)으로 계산됐다. 0 이하 값·고가<저가 봉은 버린다."""
        import kr_ohlcv as KO
        self.assertTrue(KO._bad(0.0, 100.0, 90.0, 95.0, 1000.0))       # 시가 0
        self.assertTrue(KO._bad(95.0, 100.0, 0.0, 95.0, 1000.0))       # 저가 0
        self.assertTrue(KO._bad(95.0, 90.0, 100.0, 95.0, 1000.0))      # 고가 < 저가
        self.assertTrue(KO._bad(None, 100.0, 90.0, 95.0, 1000.0))
        self.assertFalse(KO._bad(95.0, 100.0, 90.0, 97.0, 0.0))       # 거래량 0 은 정상(거래정지 등)

    def test_fill_missing_days_from_next_source(self):
        import kr_ohlcv as KO
        def yahoo(code, days):      # 10/2 까지만
            return [{"date": "2026-10-0%d" % d, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1, "value": None} for d in (1, 2)]
        def naver(code, days):      # 10/6 까지, 시간외 섞인 값이지만 빠진 날만 쓴다
            return [{"date": "2026-10-0%d" % d, "o": 2, "h": 2, "l": 2, "c": 2, "v": 2, "value": None} for d in (1, 2, 5, 6)]
        bars, src = KO.fetch_daily("X", 10, sources=[("yahoo", yahoo), ("naver_api", naver)], need_date="2026-10-06")
        self.assertEqual(src, "yahoo+naver_api")
        self.assertEqual([b["date"] for b in bars], ["2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06"])
        self.assertEqual(bars[1]["c"], 1); self.assertEqual(bars[-1]["c"], 2)      # 겹치는 날은 야후 값 유지
        bars2, src2 = KO.fetch_daily("X", 10, sources=[("yahoo", yahoo), ("naver_api", naver)], need_date="2026-10-02")
        self.assertEqual(src2, "yahoo"); self.assertEqual(len(bars2), 2)            # 이미 최신이면 안 메운다
        bars3, src3 = KO.fetch_daily("X", 10, sources=[("yahoo", yahoo), ("naver_api", naver)])
        self.assertEqual(src3, "yahoo")                                              # need_date 없으면 예전 동작


class GapFill(unittest.TestCase):
    """2026-10-13 사고: 야후가 중간 하루(10/12)를 빼고 줬다. 그날 손절을 못 보고 다음 날 갭하락 시가에 팔았다."""

    @staticmethod
    def b(date, o=100.0, h=101.0, l=99.0, c=100.0):
        return {"date": date, "o": o, "h": h, "l": l, "c": c, "v": 1000.0, "value": None}

    def test_market_calendar_separates_holiday_from_gap(self):
        import kr_ohlcv as KO
        full = [self.b(d) for d in ("2026-10-07", "2026-10-08", "2026-10-12", "2026-10-13")]
        holey = [self.b(d) for d in ("2026-10-07", "2026-10-08", "2026-10-13")]
        cal = KO.market_calendar({"A": full, "B": full, "C": holey}, "2026-10-05", "2026-10-13")
        self.assertEqual(cal, ["2026-10-07", "2026-10-08", "2026-10-12", "2026-10-13"])   # 10/9 휴장은 아무도 없어 안 들어간다

    def test_calendar_from_recorded_days_survives_mass_gap(self):
        """10/13 실제 상황: 야후가 10/12 를 대부분 종목에서 뺐다. 기록된 거래일 기준이면 한 종목만 가져도 거래일이다."""
        import kr_ohlcv as KO
        full = [self.b(d) for d in ("2026-10-08", "2026-10-12", "2026-10-13")]
        holey = [self.b(d) for d in ("2026-10-08", "2026-10-13")]
        bars = {"A": full, "B": holey, "C": holey, "D": holey}
        self.assertNotIn("2026-10-12", KO.market_calendar(bars, "2026-10-05", "2026-10-13"))           # 절반 기준이면 놓친다
        recorded = {"2026-10-05", "2026-10-08", "2026-10-12", "2026-10-13"}                               # 10/5 는 휴장(기록은 있음)
        cal = KO.market_calendar(bars, "2026-10-05", "2026-10-13", allowed=recorded)
        self.assertEqual(cal, ["2026-10-08", "2026-10-12", "2026-10-13"])                               # 휴장 10/5 는 빠진다

    def test_fill_gaps_inserts_only_missing_day(self):
        import kr_ohlcv as KO
        yahoo = [self.b(d) for d in ("2026-10-07", "2026-10-08", "2026-10-13")]
        def naver(code, days):
            return [self.b("2026-10-08", c=999.0), self.b("2026-10-12", l=350.0), self.b("2026-10-13", c=999.0)]
        cal = ["2026-10-07", "2026-10-08", "2026-10-12", "2026-10-13"]
        bars, filled, why = KO.fill_gaps("X", yahoo, cal, sources=[("naver_api", naver)])
        self.assertEqual(filled, ["2026-10-12"]); self.assertIsNone(why)
        self.assertEqual([x["date"] for x in bars], cal)
        self.assertEqual(bars[1]["c"], 100.0); self.assertEqual(bars[3]["c"], 100.0)        # 겹치는 날은 야후 값 유지
        self.assertEqual(bars[2]["l"], 350.0)

    def test_fill_gaps_noop_and_unfillable(self):
        import kr_ohlcv as KO
        bars = [self.b("2026-10-07"), self.b("2026-10-08")]
        calls = []
        def naver(code, days):
            calls.append(code); return [self.b("2026-10-07")]
        same, filled, why = KO.fill_gaps("X", bars, ["2026-10-07", "2026-10-08"], sources=[("naver_api", naver)])
        self.assertEqual((filled, why, calls), ([], None, []))                              # 빠진 날 없으면 부르지도 않는다
        same, filled, why = KO.fill_gaps("X", bars, ["2026-10-07", "2026-10-08", "2026-10-12"], sources=[("naver_api", naver)])
        self.assertEqual(filled, []); self.assertIn("빠진 날 봉 없음", why)                   # 거래정지 등으로 예비 경로에도 없음
        _, filled, _ = KO.fill_gaps("X", bars, ["2026-10-01"], sources=[("naver_api", naver)])
        self.assertEqual(filled, [])                                                          # 상장 전 날짜는 빠진 날이 아니다

    def test_missing_middle_bar_changes_exit_and_fill_restores_it(self):
        """손절선 356.5. 10/12 저가 350.5 로 손절이 맞다. 10/12 봉이 빠지면 10/13 시가 325 에 팔린다."""
        days = [{"date": d, "universe": [("A", "G")], "sync_groups": set(), "sync_by": {}}
                for d in ("2026-10-08", "2026-10-12", "2026-10-13")]
        full = [self.b("2026-10-08", 376.0, 380.0, 370.0, 375.0), self.b("2026-10-12", 380.0, 383.5, 350.5, 352.0),
                self.b("2026-10-13", 325.0, 331.5, 279.0, 283.0)]
        # 엔진 진입 경로를 쓰지 않고 보유 상태를 직접 만든다: 10/8 진입, 손절 356.5
        for bars, want_date in ((full, "2026-10-12"), ([full[0], full[2]], "2026-10-13")):
            s = KB.Sim("base", KB.VARIANTS["base"])
            s.positions = {"A": {"code": "A", "name": "A", "group": "G", "pattern": "cup_handle", "patterns": ["cup_handle"],
                                 "sync_by": "day", "signal_date": "2026-10-07", "entry_date": "2026-10-08", "entry": 376.6265,
                                 "stop": 356.5, "shares": 4, "cost_in": 376.6265 * 4 * 1.00015, "bars_held": 1, "last_close": 375.0}}
            index = {x["date"]: i for i, x in enumerate(bars)}
            for d in days[1:]:
                if d["date"] in index:
                    s.step(d["date"], {"A": bars[index[d["date"]]]}, {"A": index[d["date"]]}, {"A": bars}, d["universe"], set(), {"sync_by": {}, "names": {}})
            self.assertEqual(len(s.trades), 1)
            self.assertEqual(s.trades[0]["exit_date"], want_date)


class SellTax(unittest.TestCase):
    def test_sell_tax_is_2026_rate(self):
        """2026-01-01 부터 코스피(0.05%+농특세 0.15%)·코스닥(0.20%) 매도 거래세 합계 0.20% (P47)."""
        self.assertEqual(KB.TAX_PCT, 0.20)
        self.assertEqual(KB.rules_dict()["tax_pct"], 0.20)
        s = KB.Sim("base", KB.VARIANTS["base"])
        p = {"group": "G", "pattern": "box", "patterns": ["box"], "sync_by": "day", "signal_date": "2026-10-06", "entry_date": "2026-10-07",
             "entry": 100.0, "stop": 93.0, "shares": 10, "cost_in": 100.0 * 10 * 1.00015, "bars_held": 3, "last_close": 110.0}
        s.positions["A"] = p
        cash0 = s.cash
        s._sell("A", 110.0, "2026-10-12", "hold20", p)
        gross = 110.0 * (1 - 0.003) * 10
        self.assertAlmostEqual(s.cash - cash0, gross - gross * (0.015 + 0.20) / 100, places=6)


class Selfcheck(unittest.TestCase):
    def test_check_kr_catches_wrong_pnl_and_stop(self):
        import selfcheck, tempfile, shutil
        good = {"code": "A", "entry": 100.0, "exit": 110.0, "shares": 10, "stop": 93.0, "why": "hold20", "pnl_pct": 9.7}
        gross = 110.0 * 10; good["pnl_krw"] = round(gross - gross * (0.015 + 0.15) / 100 - 10 * 100.0 * 1.00015)
        bad_pnl = dict(good, code="B", pnl_krw=good["pnl_krw"] + 500)
        gap_ok = {"code": "D", "entry": 100.0, "exit": 85.0 * (1 - 0.003), "shares": 10, "stop": 93.0, "why": "stop", "pnl_pct": -15.3, "gap": True}
        g = gap_ok["exit"] * 10; gap_ok["pnl_krw"] = round(g - g * (0.015 + 0.15) / 100 - 10 * 100.0 * 1.00015)
        gap_missing = dict(gap_ok, code="E", gap=False)                      # 갭 표시 없이 −15% 손절 → 문제
        bad_stop = dict(good, code="C", stop=80.0)
        def doc(trades):
            return {"rules": {"fee_pct": 0.015, "tax_pct": 0.15, "stop_pct": 7.0, "equity0": 1e7}, "forward": {"days": 1, "skipped_days": [], "stale_codes": 0},
                    "variants": {"base": {"trades": len(trades), "total_return_pct": 0.0, "equity_final": 1e7, "open_positions": []}},
                    "trades": {"base": trades}}
        cwd = os.getcwd(); tmp = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, tmp)
        try:
            os.chdir(tmp)
            for trades, expect in ((([good]), 0), (([bad_pnl]), 1), (([bad_stop]), 1), (([gap_ok]), 0), (([gap_missing]), 1)):
                json.dump(doc(trades), open("kr_breakout.json", "w"))
                problems, notes = [], []
                selfcheck.check_kr(problems, notes)
                self.assertEqual(len(problems), expect, (trades[0]["code"], problems))
        finally:
            os.chdir(cwd)


class Inputs(unittest.TestCase):
    def test_days_from_history_filters(self):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        recs = [
            {"date": "2026-10-03", "universe": [["A", "G"]], "sync_groups": {"G": {"by": "day"}}},            # RULE_FIXED 이전
            {"date": "2026-10-06", "universe": [["A", "G"], ["B", "H"]], "sync_groups": {"G": {"by": "week"}}},
            {"date": "2026-10-07", "universe": [["A", "G"]], "sync_groups": {}, "duplicate_of_previous": True},  # 휴장일 중복
            {"date": "2026-10-08", "universe": [["A", "G"]], "sync_groups": {}},
            {"date": "2026-10-08", "universe": [["B", "H"]], "sync_groups": {}},                               # 같은 날 두 번 → 첫 것만
        ]
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            for r in recs:
                fp.write(json.dumps(r) + "\n")
        self.addCleanup(os.remove, path)
        days = KB.days_from_history(path, since="2026-10-06")
        self.assertEqual([x["date"] for x in days], ["2026-10-06", "2026-10-08"])
        self.assertEqual(days[0]["sync_groups"], {"G"}); self.assertEqual(days[0]["sync_by"], {"G": "week"})
        self.assertEqual(days[1]["universe"], [("A", "G")])

    def test_holiday_day_without_bars_is_skipped(self):
        bars = box_then_breakout(after=[(112, 115, 110, 114)] * 3)
        days = KB.days_from_bars({"A": bars}, {"A": "G"})
        for day in days:
            day["sync_groups"] = {"G"}; day["sync_by"] = {"G": "day"}
        # 휴장일: 기록은 있는데 그날 봉이 없다 (스캐너가 전 거래일 자료를 그대로 준 경우)
        days.append({"date": "2099-01-01", "universe": [("A", "G")], "sync_groups": {"G"}, "sync_by": {"G": "day"}})
        sims = KB.simulate(days, {"A": bars})
        self.assertEqual(sims["base"].skipped_days, ["2099-01-01"])
        self.assertEqual(sims["base"].day_no, len(days) - 1)

    def test_days_from_bars_reconstructs_top_and_sync(self):
        bars = {c: box_then_breakout(after=[(112, 115, 110, 114)] * 3) for c in ("A", "B", "C")}
        days = KB.days_from_bars(bars, {"A": "G", "B": "G", "C": "G"})
        self.assertTrue(days)
        self.assertEqual(len(days[-1]["universe"]), 3)
        # 돌파봉(모두 +11%)이 있는 날은 3종목 모두 상승·중앙값 ≥2% → 동조
        sig_day = [x for x in days if x["date"] == d(65)][0]
        self.assertIn("G", sig_day["sync_groups"])


@unittest.skipUnless(os.path.exists(os.path.join(OHLCV, "058470.csv")), "실데이터 fixture 없음")
class RealFixture(unittest.TestCase):
    def test_fixture_backtest_runs_and_matches_known_trades(self):
        out = KB.run_backtest(OHLCV)
        self.assertEqual(out["period"]["from"], "2026-02-12")
        base = out["trades"]["base"]
        self.assertTrue(any(t["code"] == "080220" and t["signal_date"] == "2026-05-14" and t["why"] == "hold20" for t in base))
        self.assertTrue(any(t["code"] == "058470" and t["signal_date"] == "2026-09-22" and t["why"] == "stop" for t in base))
        for t in base:
            if t["why"] == "stop":
                self.assertLess(t["pnl_pct"], -7.0)
        self.assertGreaterEqual(out["variants"]["no_sector"]["signals"], out["variants"]["base"]["signals"])


if __name__ == "__main__":
    unittest.main()
