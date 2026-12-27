#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
청산 수집기 0건 감시 — 가상서버(Vultr)에서 cron 으로 5분마다 돌린다.

왜: 서버의 청산 수집기(carrygate-liq)가 2026-12-10 06:53 부터 연결은 살아 있는데
기록이 0건인 채 멈춰 있었다(두 번째 주소 /ws/ 로 넘어가 머묾). 재시작하면 첫 주소
/market/ws/ 부터 다시 붙어 살아난다. 이 스크립트는 수집기 코드를 몰라도 되게,
"기록 파일이 N분째 안 바뀌면 서비스를 재시작" 만 한다.

  python3 liq_watchdog.py --watch /경로/청산기록 [--service carrygate-liq]

안전장치
- 막 재시작한 뒤 N분 동안은 다시 재시작하지 않는다(붙을 시간을 준다).
- 1시간에 --max-restarts 번(기본 3) 넘게 재시작해도 안 살아나면 더 재시작하지 않고
  로그에 "사람 확인 필요" 만 남긴다(재시작 무한 반복 방지).
- 매매·주문과 무관하다. 수집기 파일을 읽거나 고치지 않는다. 표준 라이브러리만 쓴다.
"""
import argparse, json, os, subprocess, sys, time

HOUR = 3600


def newest_mtime(path):
    """파일이면 그 수정 시각, 폴더면 안의 파일 중 가장 최근 수정 시각. 없으면 None."""
    if os.path.isfile(path):
        return os.path.getmtime(path)
    best = None
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                t = os.path.getmtime(os.path.join(root, name))
            except OSError:
                continue
            if best is None or t > best:
                best = t
    return best


def decide(now, newest, restarts, stale_min, max_restarts):
    """다음 행동 하나를 고른다: OK / WAIT / LIMIT / RESTART. (시험하기 쉽게 순수 함수)

    newest   : 기록의 가장 최근 수정 시각(없으면 None — 0건으로 본다)
    restarts : 최근 1시간 안의 재시작 시각 목록
    """
    stale = stale_min * 60
    if newest is not None and now - newest < stale:
        return "OK"
    if restarts and now - max(restarts) < stale:
        return "WAIT"                       # 막 재시작했다. 붙을 시간을 준다
    if len(restarts) >= max_restarts:
        return "LIMIT"                      # 재시작해도 안 살아난다. 사람이 봐야 한다
    return "RESTART"


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fp:
            s = json.load(fp)
        return {"restarts": [float(t) for t in s.get("restarts", [])],
                "last_alert": float(s.get("last_alert") or 0)}
    except (IOError, OSError, ValueError):
        return {"restarts": [], "last_alert": 0.0}


def save_state(path, state):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(state, fp)
    os.replace(tmp, path)


def log(path, msg):
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line)
    if path:
        try:
            with open(path, "a", encoding="utf-8") as fp:
                fp.write(line + "\n")
        except OSError:
            pass


def main(argv=None, now=None):
    p = argparse.ArgumentParser(description="청산 수집기 0건 감시")
    p.add_argument("--watch", required=True, help="청산 기록 파일 또는 폴더")
    p.add_argument("--service", default="carrygate-liq", help="재시작할 systemd 서비스 이름")
    p.add_argument("--stale-min", type=float, default=15, help="이 분 동안 기록이 안 바뀌면 0건으로 본다")
    p.add_argument("--max-restarts", type=int, default=3, help="1시간에 이 횟수까지만 재시작")
    p.add_argument("--state", default="/var/lib/liq_watchdog/state.json")
    p.add_argument("--log", default="/var/log/liq_watchdog.log")
    p.add_argument("--systemctl", default="systemctl", help="(시험용) systemctl 대신 쓸 명령")
    p.add_argument("--dry-run", action="store_true", help="판단만 출력하고 재시작하지 않는다")
    a = p.parse_args(argv)

    now = time.time() if now is None else now
    state = load_state(a.state)
    state["restarts"] = [t for t in state["restarts"] if now - t < HOUR]
    newest = newest_mtime(a.watch)
    action = decide(now, newest, state["restarts"], a.stale_min, a.max_restarts)
    age = "기록 없음" if newest is None else "마지막 기록 %.0f분 전" % ((now - newest) / 60.0)

    if action == "OK":
        save_state(a.state, state)
        return 0                            # 정상일 땐 조용히 끝낸다(cron 메일 방지)
    if action == "WAIT":
        log(a.log, "WAIT %s — 재시작 직후라 기다린다 (%s)" % (a.service, age))
        save_state(a.state, state)
        return 0
    if action == "LIMIT":
        if now - state["last_alert"] >= HOUR:
            log(a.log, "LIMIT %s — 1시간에 %d번 재시작해도 0건. 사람 확인 필요 (%s)"
                % (a.service, len(state["restarts"]), age))
            state["last_alert"] = now
        save_state(a.state, state)
        return 1

    if a.dry_run:
        log(a.log, "DRY-RUN %s — 재시작했을 것 (%s)" % (a.service, age))
        return 0
    r = subprocess.run([a.systemctl, "restart", a.service], capture_output=True, text=True)
    state["restarts"].append(now)
    save_state(a.state, state)
    if r.returncode != 0:
        log(a.log, "FAIL %s 재시작 실패 rc=%d %s (%s)" % (a.service, r.returncode, (r.stderr or "").strip()[:200], age))
        return 2
    log(a.log, "RESTART %s — %s, 최근 1시간 %d번째" % (a.service, age, len(state["restarts"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
