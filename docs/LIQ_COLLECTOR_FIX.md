# 청산 수집기 0건 멈춤 대책 (2026-12-27)

## 무슨 일이 있었나
가상서버(Vultr)의 청산 수집기 `carrygate-liq` 가 **2026-12-10 06:53 부터 12/14 까지 기록 0건**인 채 멈춰 있었다.
죽지 않고 연결은 살아 있었기 때문에 아무도 몰랐다. 원인(관제탑 세션 진단): 수집기가 두 번째 주소 `/ws/` 로 넘어간 뒤
그 주소에 계속 머물렀는데, 그 주소로는 기록이 오지 않았다. 12/14 재시작으로 첫 주소 `/market/ws/` 에 다시 붙어 복구됐다(1분 34건).
재시작할 때 인터넷 주소 조회(DNS) 실패가 겹치면 같은 일이 다시 생길 수 있다.

## 대책은 두 겹이다

| | 무엇 | 상태 |
|---|---|---|
| **1. 감시기 (지금 바로)** | `scripts/liq_watchdog.py` — 기록이 15분째 안 늘면 서비스를 재시작. 수집기 코드를 몰라도 된다 | 코드·시험 완료, **서버 설치는 사용자(또는 관제탑 세션) 몫** |
| 2. 수집기 코드 수정 (근본) | 아래 "수집기를 고칠 때의 기준" 3가지 | 수집기 코드가 서버에만 있어 이 저장소 세션은 못 봤다 |

감시기만 깔아도 12/10 같은 "며칠째 0건"은 **15~20분 안에 스스로 복구**된다. 재시작 때 DNS 실패가 겹쳐도 15분 뒤 한 번 더 재시작한다.

### 감시기 안전장치
- 정상일 때는 아무것도 하지 않고 기록도 남기지 않는다.
- 재시작 직후 15분은 다시 재시작하지 않는다(붙을 시간).
- **1시간에 3번** 재시작해도 안 살아나면 더 재시작하지 않고 로그에 `LIMIT … 사람 확인 필요` 를 1시간에 한 번 남긴다. 재시작 무한 반복은 없다.
- 매매·주문과 무관. 수집기 파일을 읽거나 고치지 않는다. 파이썬 표준 라이브러리만 쓴다.

## 설치 (서버에서 root 로, 5분)

> 가장 쉬운 길: 맥의 **관제탑 세션**에 "carrygate 저장소 `docs/LIQ_COLLECTOR_FIX.md` 대로 청산 감시기 설치해 줘" 라고 보내면 된다. 그 세션은 서버에 들어갈 수 있다.

직접 할 때:

**① 수집기가 기록을 어디에 쓰는지 찾는다**
```
systemctl cat carrygate-liq          # ExecStart(실행 파일)·WorkingDirectory(작업 폴더) 확인
ls -lt <작업 폴더> | head            # 방금 수정된 파일·폴더가 청산 기록이다
```
기록이 날짜별 파일로 쌓이면 **그 폴더**를, 한 파일에 쌓이면 **그 파일**을 아래 `<기록경로>` 에 쓴다.

**② 감시기 받기**
```
curl -sS -o /root/hq/liq_watchdog.py https://raw.githubusercontent.com/morningstarlove/carrygate/main/scripts/liq_watchdog.py
```

**③ 경로가 맞는지 시험 (재시작하지 않음)**
```
python3 /root/hq/liq_watchdog.py --watch <기록경로> --stale-min 0 --dry-run --log ""
```
`DRY-RUN carrygate-liq — 재시작했을 것 (마지막 기록 0분 전)` 처럼 **"마지막 기록 N분 전"** 이 나오면 경로가 맞다.
`(기록 없음)` 이 나오면 경로가 틀렸다 — ① 로 돌아간다.

**④ 5분마다 돌게 등록**
```
(crontab -l 2>/dev/null; echo "*/5 * * * * /usr/bin/python3 /root/hq/liq_watchdog.py --watch <기록경로> >/dev/null 2>&1") | crontab -
crontab -l | grep liq_watchdog      # 한 줄 보이면 끝
```

**⑤ 확인 (다음 날 아무 때나)**
```
tail /var/log/liq_watchdog.log      # 비어 있으면 그동안 계속 정상이었다는 뜻
```

끄기: `crontab -e` 에서 `liq_watchdog` 줄 삭제.
옵션: `--stale-min`(0건 판단 분, 기본 15), `--max-restarts`(1시간 한도, 기본 3), `--service`(기본 carrygate-liq).

## 수집기를 고칠 때의 기준 (근본 수정, 고치는 사람용)

이 저장소 세션은 서버의 수집기 코드를 볼 수 없어서 직접 고치지 못했다. 고칠 때 아래 3가지를 지키면 12/10 원인이 없어진다.

1. **다시 붙을 때는 항상 첫 주소(`/market/ws/`)부터.** 첫 주소가 연속 3번 못 붙을 때만 두 번째 주소(`/ws/`)를 쓴다.
2. **두 번째 주소는 한 번만.** 그 연결이 끝나면 다음 시도는 다시 첫 주소부터.
3. **붙어 있어도 5분간 0건이면 끊고 다시 붙는다.** 12/10 은 에러 없이 조용히 0건이라 이 규칙이 없으면 영원히 머문다.

```python
URLS = ["wss://<호스트>/market/ws/<스트림>",  # 첫 주소 — 항상 여기부터
        "wss://<호스트>/ws/<스트림>"]          # 두 번째 — 첫 주소가 연속 3번 실패했을 때만
SILENCE = 300                                 # 초. 붙어 있어도 이만큼 0건이면 끊는다

fails = 0
while True:
    url = URLS[1] if fails >= 3 else URLS[0]
    try:
        with connect(url, timeout=15) as ws:  # 쓰고 있는 웹소켓 라이브러리에 맞춘다
            first = True
            while True:
                msg = ws.recv(timeout=SILENCE)    # SILENCE 초 동안 아무것도 없으면 예외 → 다시 붙기
                save(msg)
                if first and url == URLS[0]:
                    fails, first = 0, False
    except Exception:
        pass
    fails = fails + 1 if url == URLS[0] else 0    # 두 번째 주소에서 끝나면 다음엔 다시 첫 주소
    sleep(min(60, 2 ** min(fails, 5)))
```
감시기(1번 대책)는 코드를 고친 뒤에도 그대로 두는 것을 권한다 — 예상 못 한 다른 이유로 멈춰도 잡아 준다.
