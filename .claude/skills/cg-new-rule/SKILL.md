---
name: cg-new-rule
description: CARRYGATE 에 새 트랙·새 규칙·보조 기록을 추가하거나 기존 규칙 상수·합격선을 바꿀 때의 사전 등록 절차. "새 규칙 추가", "이 매매법 트랙으로 만들어", "SNS 글/강의 자료 검증", "합격선 바꿔", "변형 추가" 요청에 쓴다. 제안함 번호·RULE_FIXED·잠금·한 장 카드·현황판을 한 PR 에 빠짐없이 넣게 한다.
---

# cg-new-rule — 새 트랙·규칙 사전 등록

결과를 보기 **전에** 규칙·판단 조건·판단일을 적는 것이 이 절차의 전부다. 순서를 바꾸지 않는다.

## 0. 먼저 가른다

| 요청 | 길 |
|---|---|
| 외부 글·강의·아이디어 | 먼저 실데이터로 재현(수수료 뺀 뒤). 우위가 없으면 **기록만**(`docs/<이름>_REVIEW.md` + proposals "기록만"), 트랙 안 만듦. 여기서 끝. |
| 새 트랙 / 새 보조 기록 | 아래 1~7 전부 |
| 기존 규칙 상수·합격선 변경 | 1 → 3 → 6~7. `RULE_FIXED` 는 **새 날짜**, 그날부터 순방향을 다시 센다 |
| 변형 | 기존 `VARIANTS` 에 추가만 했던 것이 있으나 **새 변형은 더 추가하지 않는다**(10/9 발견). 요청이 오면 이유를 설명하고 새 번호의 별도 기록으로 제안 |

사람 결정이 필요한 갈림(트랙으로 만들지/기록만 할지)은 선택지와 권고를 붙여 한 번만 묻는다.

## 1. 제안함 등록 (`proposals.md`)

- 마지막 번호 + 1. **번호가 겹치지 않는지 `grep -n '^| P' proposals.md | tail -3` 으로 확인**(P42 가 한 번 겹쳤다).
- 한 줄에: 무엇을 · 근거(파일·수치) · **판단 조건(숫자)** · **첫 판단일** · 상태.
- 판단 조건은 PASS/FAIL 양쪽을 다 적는다. 나중에 조건을 고르지 못하게.

## 2. 코드

- 표준 라이브러리만. 공용 헬퍼는 `common.py`.
- 주문·API 키 없음. 공개 시세만 읽는다.
- 모듈 맨 위에 규칙 상수와 `RULE_FIXED = "YYYY-MM-DD"`(오늘 또는 첫 순방향 평가일). 그 날 이후만 순방향으로 센다.
- 사후(백테스트) 숫자와 순방향 숫자를 결과 파일에서 **칸을 나눠** 남긴다.
- 수익은 수수료를 뺀 값으로 계산한다.
- 단위시험 `tests/test_<이름>.py`(인터넷 불필요). `CLAUDE.md` 시험 목록에 추가.

## 3. 판정·잠금 (판정 트랙이거나 잠긴 상수를 건드릴 때)

- `criteria.json` 에 합격선 + `sealed` 날짜. `verdict.py` 에 `judge_<이름>`.
- `python verdict.py --lock` → `python verdict.py --check-lock` 이 "규칙 잠금 일치".
- 하위 에이전트에게 맡기지 않는다. 규칙 상수·`criteria.json`·`rules_lock.json` 은 최상위 모델이 직접.

## 4. 한 장 카드 (필수 — 없으면 미완성)

- 봉 CSV: `docs/cards/data/<거래소_종목_봉>.csv` (`t,o,h,l,c,v`, 실데이터만).
- 설명: `docs/cards/p<번호>_<이름>.json` — 논리·진입·청산·목표·기대값(수수료 뺀 뒤)·결과 예측·위험·다음 판정일.
- 그리기:
  ```
  python track_card.py --bars docs/cards/data/<봉>.csv --spec docs/cards/p<번호>_<이름>.json --out docs/cards/p<번호>_<이름>.svg [--preset scalp --last 150]
  ```
- `docs/cards/README.md` 표에 한 줄, proposals 그 줄에 링크.
- 그린 SVG 를 직접 열어 진입·청산 표시가 실제로 찍혔는지 본다.

## 5. 자동 실행·현황판

- 워크플로 단계 추가는 `.github/workflows/carrygate.yml`. 결과 저장은 `python push_results.py -m "<메시지>" <경로…>`(판정 파일이면 `--verdict`). `git pull --rebase; git push` 직접 금지.
- 현황판 카드로 넣으면 **둘 다**: `dashboard/index.html` 의 `FILES` + 갱신 Routine 프롬프트의 파일 목록. 현황판은 라이브 버전을 읽고 그 위에 고친다.
- `selfcheck.py` 에 재계산 대조를 넣을 수 있으면 넣는다.

## 6. 시험

`CLAUDE.md` "시험" 절의 세 줄을 모두 돌린다. 실데이터 확인은 GitHub Actions `CARRYGATE daily` → Run workflow → `dry_run`.

## 7. 문서 → `cg-handover` 스킬로 마무리

한 PR 에 들어가야 하는 것 점검표:
- [ ] proposals 줄(조건·판단일 포함)
- [ ] 코드 + 단위시험
- [ ] `RULE_FIXED` · (해당 시) `criteria.json` · `rules_lock.json`
- [ ] 카드 SVG·JSON·봉 CSV + cards/README 줄
- [ ] HANDOVER 0절 표 한 줄 + 세션 기록
