# 트랙 카드 (한 장 그림)

새 트랙·규칙을 시작할 때 **반드시** 한 장의 SVG 로 남긴다(사용자 지시 2026-11-07).
한 장에 들어가야 하는 것: 실데이터 캔들 · 진입/청산 지점 · 어떤 논리로 들어가는가 · 목표 · 기대값(수수료 뺀 뒤) · 결과 예측 · 틀리면 어떻게 되나 · 다음 판정일.
카드 없는 트랙 추가는 미완성이다.

## 목록

| 번호 | 카드 | 규칙 | 봉 데이터 | 만든 날 | 다음 판정 |
|---|---|---|---|---|---|
| P30 | [p30_rotate.svg](p30_rotate.svg) | 국면 교대 `scalp_rotate.py` | `data/okx_xrp_30m.csv` (OKX XRP 무기한선물 30분봉, 2026-10-31~11-07 UTC, TradingView 수집) | 2026-11-07 | 2026-11-20 |
| P31 | [p31_mm_wide.svg](p31_mm_wide.svg) | 호가 제공 넓은 호가폭 시장만 `orderbook.py WIDE_SPREAD_BP` | `data/upbit_trx_1m.csv` (업비트 TRX/KRW 1분봉, 2026-11-07 16:22~11-08 02:01 UTC, TradingView 수집) | 2026-11-08 | 2026-11-15 |
| P34 | [p34_rotate60.svg](p34_rotate60.svg) | 국면 교대 보조: 60분봉만 교대 vs 되돌림 고정 `scalp_rotate.py aux60` | `data/okx_xrp_60m.csv` (OKX XRP 무기한선물 60분봉, 2026-10-27~11-08 UTC, TradingView 수집) | 2026-11-08 | 2026-11-22 |
| P35 | [p35_rev_after_loss.svg](p35_rev_after_loss.svg) | 되돌림은 전날 진 날에만 `scalp_rotate.py aux_after_loss` | `data/okx_btc_60m.csv` (OKX BTC 무기한선물 60분봉, 2026-11-03~11-13 UTC, TradingView 수집) | 2026-11-13 | 2026-11-26 |
| P38 | [p38_mm_queue.svg](p38_mm_queue.svg) | 호가 제공 줄 서기 반영 `orderbook.py mm_queue` | `data/upbit_trx_1m.csv` (P31 과 같은 업비트 TRX 1분봉) | 2026-11-16 | 2026-11-24 |
| P39 | [p39_p35_offshore.svg](p39_p35_offshore.svg) | P35 를 OKX·하이퍼리퀴드 12시장만 `scalp_rotate.py aux_after_loss_offshore` | `data/okx_doge_60m.csv` (OKX DOGE 무기한선물 60분봉, 2026-11-11~11-18 UTC, TradingView 수집) | 2026-11-18 | 2026-12-02 |
| P41 | [p41_late_start.svg](p41_late_start.svg) | P35·P39 늦게 시작(UTC 2시간) `scalp.py LATE_START_SEC`, `scalp_rotate.py aux_late` | `data/okx_doge_60m.csv` (P39 와 같은 OKX DOGE 60분봉) | 2026-11-24 | 2026-11-26 / 12-02 |
| P36 | [p36_cycle_ladder.svg](p36_cycle_ladder.svg) | BTC 사이클 낙폭 분할매수 `cycle.py` (−50·−60·−70% 계단 + 200일선 위로 건넘, DCA 와 비교) | `data/bitstamp_btcusd_1d_all.csv` (Bitstamp BTC/USD 일봉 2013-01-01~2026-11-13 UTC, TradingView 수집 — 그림은 마지막 440봉, 11/13 봉은 그리는 중) | 2026-11-13 | 2027-05-12 (순방향 180일) |
| P37 | [p37_index_deletion.svg](p37_index_deletion.svg) | 지수 편출 이벤트 기록 `index_event.py` (MSCI 의 MSTR 편출, MSTR − IBIT) | `data/nasdaq_mstr_1d.csv`·`data/nasdaq_ibit_1d.csv` (나스닥 일봉 2026-05-01~11-12, TradingView 수집) | 2026-11-13 | A 2026-11-30 · B 약 2026-12-29 |
| P42 | [p42_trendline.svg](p42_trendline.svg) | 추세선 채널 하단 매수 `trendline.py` (저점①-② 하단, ③고점 평행 상단, 중단) · 순방향 기록 `trendline_track.py` | `data/krx_069500_1d.csv` (KODEX 200 일봉 2025-06-27~2026-11-03, `data/bb_reentry/KRX_069500.csv` 마지막 330봉 — `python scripts/trendline_card.py` 로 재생성) | 2026-11-17 | 시장군별 순방향 20건 (진입 2026-11-19~) |
| P33 | [p33_forecast.svg](p33_forecast.svg) | 예측 v2 `forecast.py` (크기 예측 + 방향 채점) | `data/okx_btc_2h.csv` (OKX BTC 무기한선물 2시간봉 — TradingView 1h 실데이터를 2h 로 합침, 2026-10-02~11-04 UTC) | 2026-11-08 | 2027-01-05 전후 (채점 60일) |
| P43 | [p43_exec_demo.svg](p43_exec_demo.svg) | P35 를 OKX 모의계좌로 2주(별도 저장소 `carrygate-exec`, 실제 주문 방식) — 설계서 `docs/EXEC_DEMO_PLAN.md` | `data/okx_btc_60m_1119.csv` (OKX BTC 무기한선물 60분봉 2026-11-19~11-27 UTC, TradingView 실데이터) | 2026-11-27 | 설치 다음날부터 14일 |
| P45 | [p45_rejudge.svg](p45_rejudge.svg) | P35·P39 재판정 28일 창 `scalp_rotate.py P45_WINDOWS`, 출력 `rejudge_p45` | `data/okx_btc_60m_1130.csv` (OKX BTC 무기한선물 60분봉 2026-11-29~12-06 UTC, TradingView 실데이터) | 2026-12-07 | 2026-12-10 (P35) · 12-16 (P39) |
| P46 | [p46_engine_fix.svg](p46_engine_fix.svg) | 초단타 엔진 수정(청산 지정가 3봉, 준비 구간 부족 표시) `scalp.py ENGINE_FIXED` | `data/okx_btc_60m_1130.csv` (P45 와 같은 OKX BTC 60분봉) | 2026-12-16 | 다음 daily 의 engine_fixed·warmup_short |
| P47 | [p47_stage.svg](p47_stage.svg) | 스테이지 1→2 전환 매수 `stage.py` (바닥 상자·200일선 돌파 뒤 첫 되돌림 A) — 설계서 `docs/STAGE_PLAN.md`, **기록만**(사용자 결정 12/27 "B", 트랙 아님) | `data/krx_005930_1d.csv` (삼성전자 일봉 2022-03-02~2024-08-30, `data/bb_reentry/KRX_005930.csv` 에서 잘라냄 — `python scripts/stage_card.py` 로 재생성) | 2026-12-08 | 없음 (기록만) |

## 만드는 법

1. 봉 CSV 를 `docs/cards/data/<거래소_종목_봉>.csv` 로 저장 (열: `t,o,h,l,c,v`, `t` 는 UTC 초). 실데이터만 쓴다.
2. 설명 JSON 을 `docs/cards/<번호_이름>.json` 으로 쓴다. 키: `title, subtitle, venue, preset_tf, preset_strategies, logic(목록), entry, exit, target, expected, prediction, risk, next_check`. 
   `preset_strategies` 는 `scalp.py` 의 전략 키(`vwap_fade_lim`, `mr_z20_lim`, `brk_20` …). 규칙 코드가 실제로 낸 진입·청산이 그려진다.
3. 그린다:
   ```
   python track_card.py --bars docs/cards/data/<봉>.csv --spec docs/cards/<번호_이름>.json --out docs/cards/<번호_이름>.svg --preset scalp --last 150
   ```
   날짜 단위로 켜고 끄는 규칙은 JSON 에 `bands`(`[{from, to, color, label}]`, UTC 초)를 넣으면 배경 띠로 보인다(P35 예).
   scalp 가 아닌 트랙은 `--preset` 없이 JSON 의 `markers`(`[{t,px,side,kind,pnl}]`) 와 `lines` 로 직접 표시한다.
4. 이 표에 줄을 추가하고, `proposals.md` 그 규칙 줄과 `HANDOVER.md` 에 링크한다. 규칙을 추가하는 그 PR 에 함께 넣는다.

표준 라이브러리만 쓴다. 외부 패키지 없음.
