#!/usr/bin/env bash
# trading-loop 환경 복구: 가상환경 + alpaca-py + config 뼈대 + 가설 장부. 기존 파일은 덮어쓰지 않는다.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install --quiet alpaca-py
mkdir -p research strategies backtests journal memory config data
[ -f config/.env ] || printf 'ALPACA_API_KEY=\nALPACA_SECRET_KEY=\n' > config/.env
[ -f config/risk.json ] || cat > config/risk.json <<'JSON'
{
  "daily_loss_limit_pct": 2.0,
  "max_drawdown_pct": 8.0,
  "max_stop_loss_pct": 5.0,
  "max_order_pct_of_equity": 10.0,
  "max_open_positions": 5
}
JSON
.venv/bin/python memory/init_ledger.py
[ -f data/spy_daily.csv ] || .venv/bin/python backtests/fetch_spy.py || true
echo "완료. 확인: .venv/bin/pip show alpaca-py | head -2"
