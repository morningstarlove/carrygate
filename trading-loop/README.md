# trading-loop — 알파카 모의 계좌용 연구 루프 (실제 돈 없음, 주문 없음)

| 폴더/파일 | 하는 일 |
|---|---|
| `research/` | 아이디어 메모. 첫 메모는 `first-idea.md` |
| `strategies/` | 전략 코드. `spy_ma20.py` = N일 이동평균 추세 추종 v1.0, `spy_ma_band.py` = N일 평균 ±완충 띠 v1.0, `spy_ma_band_stop.py` = 띠 + 추적 손절 v1.0 (표준 라이브러리만) |
| `backtests/` | `run_spy_ma20.py` 가 5년 백테스트+1년 봉인 구간+변형 4개를 돌려 `spy_ma20_<날짜>.md/.json` 으로 저장. `fetch_spy.py` 는 SPY 일봉 내려받기 |
| `journal/` | 날짜별 매매 일지 |
| `memory/` | 가설 장부 `ledger.db` (SQLite). 없으면 `.venv/bin/python memory/init_ledger.py` |
| `config/` | `.env` 에 알파카 모의 계좌 키(직접 입력), `risk.json` 에 손실 한도 다섯 개. **git 에 올라가지 않음** |
| `data/` | 내려받은 시세. git 에 올라가지 않음 |
| `risk.py` | `check_order(order, account)` — 주문 전 다섯 한도 검사 |
| `tests/` | 전략 검산 `.venv/bin/python -m unittest tests.test_spy_ma20 tests.test_spy_ma_band tests.test_spy_ma_band_stop` |
| `setup.sh` | 환경 복구 한 번에: `bash setup.sh` (venv, alpaca-py, config 뼈대, 장부, 데이터) |
| `.venv/` | 파이썬 가상환경 + alpaca-py |

다시 설치: `bash setup.sh`

백테스트 다시 돌리기: `.venv/bin/python backtests/run_spy_ma20.py --record` (`--record` 는 장부에 한 줄 추가)

## 기록
- 2026-12-04 가설 1 (SPY MA20) **기각** — `backtests/spy_ma20_2026-12-04.md`
- 2026-12-04 가설 2 (SPY MA200 ±2% 완충) **기각**, 봉인 구간 MDD 8.46% > 8% — `backtests/spy_ma_band_2026-12-04.md`
- 2026-12-04 가설 3 (MA200 ±2% + 추적 손절 5%) **기각**, 낙폭은 5.96% 로 해결됐으나 CAGR 이 보유의 44% — `backtests/spy_ma_band_stop_2026-12-04.md`
- 종합: 한 종목 타이밍으로는 낙폭 8%·CAGR 70% 동시 달성 불가 (`research/third-idea.md` 배운 점)
