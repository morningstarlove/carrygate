# 맥 Claude Code 에 붙여 넣는 지시문 — day-trader-skill 원본 설치 + Alpaca 모의계좌

> 2026-11-30 작성. 사용자 결정 "A"(키가 있는 맥에서 원본 스킬 11개를 돌린다). 클라우드 세션은 Alpaca 인증(헤더 2개)을 못 넣어 401 이었다.
> 아래 상자 전체를 맥의 Claude Code 새 세션에 붙여 넣는다. **키는 채팅에 붙이지 않는다** — 3단계 명령을 터미널에 직접 친다.

```
목표: 공개 저장소 Jakeschincariol/day-trader-skill (Claude 스킬 11개, 커밋 3d0f4ef)을 이 맥에 설치하고
Alpaca "모의(paper)" 계좌로만 돌린다. 나는 코딩 지식이 없다. 짧게, 한국어로, 단계마다 결과를 보고해라.

금지:
- 실계좌 주문 금지. paper 만. config 의 "paper": true 를 바꾸지 마라.
- 키를 채팅·git·문서에 적지 마라. 내가 터미널에 직접 넣는다.
- carrygate 저장소 안에 설치하지 마라(그 저장소는 주문·키·AI 매매 판단 금지). 새 폴더 ~/day-trader-run 을 쓴다.
- 기존 봇(trader.service, ibs_bot)이 쓰는 Alpaca 모의계좌 키를 재사용하지 마라. 스킬 전용으로 새로 발급한 paper 키만 쓴다.
- 주문 도구를 "항상 허용"으로 두지 마라. 주문은 trader-risk 가 PASS 하고 내가 채팅에서 승인한 것만.

순서:
1. mkdir ~/day-trader-run && cd ~/day-trader-run && git init.
   git clone --depth 1 https://github.com/Jakeschincariol/day-trader-skill vendor 후 커밋이 3d0f4ef 인지 확인.
   python3 -m unittest discover -s vendor/tests 가 315건 OK 인지 확인(클라우드에서 11/30 통과 확인함).
2. vendor/trader-* 11개 폴더를 ~/day-trader-run/.claude/skills/ 로 복사. /trader-scanner 등 11개가 보이는지 확인.
   vendor/trader-budget/config.example.json 을 trader/config.json 으로 복사(예산 5000달러, 1회 최대 손실 50, 하루 3회, paper true 그대로).
3. Alpaca 연결: uv 가 없으면 brew install uv. 그다음 아래 명령을 "내가 직접" 터미널에 치도록 안내만 해라(값은 내가 채운다):
   claude mcp add alpaca -s local -e ALPACA_API_KEY=<Key> -e ALPACA_SECRET_KEY=<Secret> -e ALPACA_PAPER_TRADE=true -e ALPACA_TOOLSETS=account,trading,stock-data -- uvx alpaca-mcp-server
   명령 형식이 지금 버전과 다르면 claude mcp add --help 를 보고 고쳐서 알려 줘라.
4. 연결 확인: Alpaca 계좌 조회만 한다(주문 없음). 계좌가 paper 이고 잔고가 보이는지, 기존 봇 계좌와 다른 계좌인지 보고.
5. 시험 실행(주문 없음): python3 .claude/skills/trader-scanner/scan.py universe → daily --limit 300.
   장중(한국 시각 23:50 이후)이면 scan.py orb → entry.py check → exit.py plan → size.py → check.py 까지 돌려 계획만 보여 줘라.
6. 매일 돌리는 방법을 선택지로 제안해라: (가) 내가 장 시작 무렵 "/trader-scanner" 로 직접 시작 (나) 예약 실행으로 계획·리스크 판정까지만 자동, 주문은 내 승인.
   내가 고르기 전에는 예약을 만들지 마라.
7. 매 세션 결과를 ~/day-trader-run/paper_log.jsonl 에 한 줄씩(날짜·종목·진입·손절·목표·수량·리스크 판정·체결·손익, 수수료 뺀 뒤) 남기고
   ~/day-trader-run/HANDOVER.md 에 설치 상태·실행법·다음 할 일을 적어라.
8. 판단 기준(사전 등록): 모의 20세션 뒤 건당 평균 순손익 > 0 이고 t ≥ 2 면 계속, ≤ 0 이면 중단을 권고.
   참고: 같은 진입·청산 기본 규칙을 고정 코드로 60세션(8/26~11/18, 20종목 639건) 사후 계산한 결과는 건당 −0.14%, t −2.88 이었다.
```

## 클라우드 쪽에 남은 것
- 환경 `day-trader-skill`: 스킬 자료 사이트 10곳 허용. Alpaca 키(basic 방식)는 저장돼 있지만 401 이라 쓸모없음 — 환경 설정의 Network secrets 에서 지워도 된다.
- 11/30 밤 1회 예약(00:05 스캔·계획, 06:10 결과)은 Alpaca 없이 계산만 한다.
