# -*- coding: utf-8 -*-
"""scripts/liq_watchdog.py 검증 — 가짜 기록 파일과 가짜 systemctl 로 (인터넷·서버 불필요)."""
import os, sys, json, stat, tempfile, shutil, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import liq_watchdog as w  # noqa: E402

NOW = 1_800_000_000.0


def read(path):
    with open(path, encoding="utf-8") as fp:
        return fp.read()
MIN = 60.0


class Decide(unittest.TestCase):
    def test_fresh_record_is_ok(self):
        self.assertEqual(w.decide(NOW, NOW - 3 * MIN, [], 15, 3), "OK")

    def test_stale_record_restarts(self):
        self.assertEqual(w.decide(NOW, NOW - 20 * MIN, [], 15, 3), "RESTART")

    def test_no_record_at_all_restarts(self):
        self.assertEqual(w.decide(NOW, None, [], 15, 3), "RESTART")

    def test_waits_right_after_restart(self):
        # 5분 전에 재시작했으면 아직 붙는 중 — 다시 재시작하지 않는다
        self.assertEqual(w.decide(NOW, NOW - 30 * MIN, [NOW - 5 * MIN], 15, 3), "WAIT")

    def test_restarts_again_after_wait_window(self):
        # 16분 전 재시작했는데 여전히 0건 → 한 번 더 (재시작 때 DNS 실패가 겹친 경우가 이것)
        self.assertEqual(w.decide(NOW, NOW - 40 * MIN, [NOW - 16 * MIN], 15, 3), "RESTART")

    def test_limit_stops_restart_loop(self):
        r = [NOW - 50 * MIN, NOW - 34 * MIN, NOW - 17 * MIN]
        self.assertEqual(w.decide(NOW, NOW - 60 * MIN, r, 15, 3), "LIMIT")

    def test_stale_zero_always_reports(self):
        # 설치 문서 ③ 경로 시험(--stale-min 0 --dry-run)은 방금 쓴 기록이어도 판단 결과를 출력해야 한다
        self.assertEqual(w.decide(NOW, NOW, [], 0, 3), "RESTART")

    def test_recovered_record_beats_everything(self):
        r = [NOW - 50 * MIN, NOW - 34 * MIN, NOW - 1 * MIN]
        self.assertEqual(w.decide(NOW, NOW - 10, r, 15, 3), "OK")


class Mtime(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_file_and_folder(self):
        a = os.path.join(self.d, "a.jsonl")
        sub = os.path.join(self.d, "2026-12-27")
        os.makedirs(sub)
        b = os.path.join(sub, "b.jsonl")
        for p in (a, b):
            with open(p, "w"):
                pass
        os.utime(a, (NOW - 600, NOW - 600))
        os.utime(b, (NOW - 60, NOW - 60))
        self.assertEqual(w.newest_mtime(a), NOW - 600)
        self.assertEqual(w.newest_mtime(self.d), NOW - 60)   # 하위 폴더까지 보고 가장 최근

    def test_missing_or_empty_is_none(self):
        self.assertIsNone(w.newest_mtime(os.path.join(self.d, "없음")))
        self.assertIsNone(w.newest_mtime(self.d))


class MainFlow(unittest.TestCase):
    """실제 cron 실행과 같은 경로: 상태 파일·로그·재시작 명령 호출까지."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.rec = os.path.join(self.d, "liq.jsonl")
        with open(self.rec, "w"):
            pass
        self.calls = os.path.join(self.d, "calls.txt")
        self.fake = os.path.join(self.d, "fake_systemctl")
        with open(self.fake, "w") as fp:
            fp.write("#!/bin/sh\necho \"$@\" >> %s\n" % self.calls)
        os.chmod(self.fake, os.stat(self.fake).st_mode | stat.S_IEXEC)
        self.state = os.path.join(self.d, "st", "state.json")
        self.log = os.path.join(self.d, "wd.log")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_at(self, now, *extra):
        argv = ["--watch", self.rec, "--state", self.state, "--log", self.log,
                "--systemctl", self.fake, "--service", "carrygate-liq"] + list(extra)
        return w.main(argv, now=now)

    def restart_calls(self):
        if not os.path.exists(self.calls):
            return 0
        return sum(1 for l in read(self.calls).splitlines() if l.strip() == "restart carrygate-liq")

    def test_fresh_does_nothing_quietly(self):
        os.utime(self.rec, (NOW - 60, NOW - 60))
        self.assertEqual(self.run_at(NOW), 0)
        self.assertEqual(self.restart_calls(), 0)
        self.assertFalse(os.path.exists(self.log))           # 정상일 땐 로그도 안 남긴다

    def test_dec10_scenario_end_to_end(self):
        """12/10 사고 재현: 기록이 멈춤 → 재시작 → 그래도 0건(DNS 실패 겹침) → 기다림 → 재시작 → 한도."""
        os.utime(self.rec, (NOW - 3 * 3600, NOW - 3 * 3600))  # 3시간째 0건
        t = NOW
        self.assertEqual(self.run_at(t), 0);             self.assertEqual(self.restart_calls(), 1)
        self.assertEqual(self.run_at(t + 5 * MIN), 0);   self.assertEqual(self.restart_calls(), 1)  # WAIT
        self.assertEqual(self.run_at(t + 16 * MIN), 0);  self.assertEqual(self.restart_calls(), 2)
        self.assertEqual(self.run_at(t + 32 * MIN), 0);  self.assertEqual(self.restart_calls(), 3)
        self.assertEqual(self.run_at(t + 48 * MIN), 1);  self.assertEqual(self.restart_calls(), 3)  # LIMIT
        self.assertEqual(self.run_at(t + 53 * MIN), 1);  self.assertEqual(self.restart_calls(), 3)
        log = read(self.log)
        self.assertEqual(log.count("LIMIT"), 1)               # 경고는 1시간에 한 번만
        self.assertIn("사람 확인 필요", log)
        # 1시간이 지나 옛 재시작이 빠지면 다시 시도한다
        self.assertEqual(self.run_at(t + 70 * MIN), 0);  self.assertEqual(self.restart_calls(), 4)

    def test_recovery_after_restart_stops_restarting(self):
        os.utime(self.rec, (NOW - 3600, NOW - 3600))
        self.run_at(NOW)
        self.assertEqual(self.restart_calls(), 1)
        os.utime(self.rec, (NOW + 17 * MIN, NOW + 17 * MIN))  # 재시작 뒤 기록이 다시 쌓임
        self.run_at(NOW + 18 * MIN)
        self.assertEqual(self.restart_calls(), 1)

    def test_dry_run_never_restarts(self):
        os.utime(self.rec, (NOW - 3600, NOW - 3600))
        self.assertEqual(self.run_at(NOW, "--dry-run"), 0)
        self.assertEqual(self.restart_calls(), 0)
        self.assertIn("DRY-RUN", read(self.log))

    def test_broken_state_file_is_tolerated(self):
        os.makedirs(os.path.dirname(self.state))
        with open(self.state, "w", encoding="utf-8") as fp:
            fp.write("{깨짐")
        os.utime(self.rec, (NOW - 3600, NOW - 3600))
        self.assertEqual(self.run_at(NOW), 0)
        self.assertEqual(self.restart_calls(), 1)
        self.assertEqual(len(json.loads(read(self.state))["restarts"]), 1)


if __name__ == "__main__":
    unittest.main()
