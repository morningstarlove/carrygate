# -*- coding: utf-8 -*-
"""
검산 — 저장된 결과가 맞는지 스스로 다시 계산해 대조한다.

두 가지를 본다.
  1) 계산 검산: funding.json 에 저장된 연환산 수치를, 원본 펀딩비와 정산주기로
     처음부터 다시 계산해 일치하는지 본다. 어긋나면 계산이나 저장 어딘가가 틀린 것이다.
  2) 기록 검산: funding_history.jsonl 의 날짜 중복·누락·순서와 수집 품질을 본다.
  3) 초단타 검산: scalp.json 의 순수익을 총수익·매매 건수·왕복 비용에서 다시 계산해
     대조하고, scalp_history.jsonl 의 날짜 중복·순서를 본다.
  4) 형식 검산(P14): 통합 현황판이 읽는 결과 파일 19개의 키·타입이 SHAPES 대로인지 본다.
     값이 아니라 모양을 본다 — 키가 빠지면 현황판 카드가 빈칸이 되기 때문이다.

문제를 찾으면 화면에 남기고 1번으로 끝낸다(워크플로가 빨간불로 알려준다).
아무것도 고치지 않고 아무것도 저장하지 않는다.
"""
import json, sys
from datetime import datetime, timedelta
from common import load_json

TOL = 0.01          # 재계산과 저장값의 허용 오차 (연 %)
HOLD_DAYS = 30.0    # funding.py 와 같은 보유기간 가정
MAX_GAP_DAYS = 2    # 기록이 이 일수 넘게 끊기면 알린다

# 형식 검산(제안함 P14) — 통합 현황판이 읽는 결과 파일마다 "반드시 있어야 하는 키와 타입".
# 값은 check_math 등이 보고, 여기서는 모양만 본다. 키가 빠지거나 타입이 다르면 현황판 카드가 빈칸이 된다.
# 표기: "a.b" 는 a 안의 b. 타입은 str / int / num(int 또는 float) / bool / dict / list / any(있기만 하면 됨).
# 앞에 "?" 가 붙으면 null 허용. 목록은 dashboard/index.html 의 r* 함수가 실제로 읽는 필드에서 뽑았다(2026-10-10).
SHAPES = {
    "status.json": {"date": "str", "coins": "dict", "summary": "dict", "summary.btc_gate": "str", "summary.btc_sma200_gap_pct": "num",
                    "summary.breadth_open": "int", "summary.breadth_total": "int", "summary.verdict": "str"},
    "funding.json": {"date": "str", "coins": "dict", "summary": "dict", "summary.state": "str", "summary.verdict": "str",
                     "summary.best_coin": "str", "summary.best_venue": "str", "summary.best_apr_pct": "num",
                     "coingecko": "dict", "coingecko.used": "list", "coingecko.samples": "int",
                     "kr_relay": "dict", "kr_relay.present": "bool", "kr_relay.fresh": "bool", "kr_relay.age_hours": "?num", "kr_relay.used": "list"},
    "basis.json": {"date": "str", "coins": "dict", "summary": "dict", "summary.state": "str", "summary.verdict": "str",
                   "summary.best_coin": "str", "summary.best_inst": "str", "summary.best_net_apr_pct": "num"},
    "turtle.json": {"date": "str", "rules": "dict", "venues": "dict", "summary": "dict", "summary.markets": "int"},
    "reversal.json": {"date": "str", "rules": "dict", "rules.rule_fixed": "str", "venues": "dict", "venues.upbit": "dict", "venues.okx": "dict",
                      "summary": "dict", "summary.markets": "int"},
    "retest.json": {"date": "str", "rules": "dict", "rules.rule_fixed": "str", "venues": "dict", "summary": "dict", "summary.markets": "int"},
    "forecast.json": {"date": "str", "rules": "dict", "rules.rule_fixed": "str", "coins": "dict", "summary": "dict", "summary.verdict": "str",
                      "cumulative": "dict", "cumulative.days": "int", "cumulative.points": "int"},
    "cycle.json": {"date": "str", "bar_date": "str", "close": "num", "dd_pct": "num", "days_since_ath": "int", "sma200": "?num",
                   "rules": "dict", "rules.rule_fixed": "str", "rules.ath_close": "num", "ladder": "dict", "ladder.n": "int", "ladder.fills": "list",
                   "dca": "dict", "dca.n": "int", "pending": "list", "forward_days": "int", "summary": "str"},
    "index_event.json": {"date": "str", "rules": "dict", "rules.rule_fixed": "str", "events": "list", "errors": "dict"},
    "trendline.json": {"date": "str", "rules": "dict", "rules.rule_fixed": "str", "rules.forward_from": "str", "venues": "dict", "errors": "dict",
                       "summary": "dict", "summary.markets": "int"},
    "live.json": {"date": "str", "status": "dict", "status.coin": "str", "status.days": "num", "status.warnings": "list"},
    "scalp.json": {"date": "str", "eval_day_utc": "str", "method": "dict", "method.strategies": "list", "summary": "dict",
                   "summary.rows_total": "int", "summary.rows_positive": "int", "summary.rows_robust": "int",
                   "summary.by_tf_strategy": "dict", "summary.top": "list", "summary.history_days": "int", "summary.verdict": "str"},
    "research.json": {"date": "str", "summary": "dict", "funding_summary": "dict", "hourly_by_venue": "dict", "leadlag_by_pair": "dict"},
    "orderbook.json": {"date": "str", "samples": "int", "summary": "dict", "verdict": "str"},
    "funding_signal.json": {"date": "str", "lookback_days": "int", "pooled": "dict", "pooled.high": "dict", "pooled.low": "dict",
                            "pooled.mid": "dict", "pooled.rule": "dict", "signals": "dict", "summary": "dict"},
    "kimchi.json": {"date": "str", "fx_usdkrw": "num", "coins": "dict", "summary": "dict"},
    "macro.json": {"date": "str", "calendar_stale": "bool", "events": "list", "upcoming": "list", "summary": "dict", "summary.all": "dict"},
    "listing.json": {"date": "str", "markets_krw": "int", "errors": "dict", "summary": "dict", "summary.notices": "int",
                     "summary.with_price": "int", "summary.by_venue": "dict"},
    "momentum.json": {"date": "str", "cost_pct": "num", "results": "dict", "signals": "dict", "window": "dict", "window.start": "str", "window.end": "str"},
    "grid.json": {"date": "str", "rules": "dict", "rules.capital_usd": "num", "rules.fee_pct_one_way": "num", "rules.rule_fixed": "str",
                  "rules.versions": "dict", "symbols": "dict", "comparison": "dict"},
    "kr_sector.json": {"date": "str", "duplicate_of_previous": "bool", "groups": "dict", "universe": "list", "summary": "dict",
                       "summary.group_n": "int", "summary.sync_groups": "list", "summary.value_traded_total_krw": "num"},
    "kr_breakout.json": {"date": "str", "rule_fixed": "str", "forward": "dict", "forward.days": "int", "forward.from": "?str", "forward.to": "?str",
                         "forward.stale_codes": "int", "signals_today": "dict", "trades": "dict", "variants": "dict", "variants.base": "dict"},
    "kr_backtest.json": {"date": "str", "caveat": "str", "period": "dict", "benchmark": "dict", "variants": "dict", "variants.base": "dict",
                         "variants.no_sector": "dict", "pass": "dict", "pass.all": "bool", "pass.trades_ok": "bool",
                         "pass.return_ok": "bool", "pass.dd_ok": "bool"},
    "verdict.json": {"date": "str", "criteria_sealed": "str", "errors": "dict", "tracks": "dict", "tracks.kr_breakout": "dict",
                     "tracks.scalp": "dict", "rules_lock": "dict", "rules_lock.ok": "bool", "rules_lock.diffs": "list", "summary": "dict"},
}
OPTIONAL_FILES = ("live.json",)   # 실전 지갑 미설정이면 없다 — 없어도 문제 아님

_TYPES = {"str": (str,), "int": (int,), "num": (int, float), "bool": (bool,), "dict": (dict,), "list": (list,)}


def _type_ok(value, spec):
    if spec == "any":
        return True
    if spec.startswith("?"):
        if value is None:
            return True
        spec = spec[1:]
    kinds = _TYPES[spec]
    if isinstance(value, bool) and bool not in kinds:   # bool 은 int 의 하위 타입이라 따로 막는다
        return False
    return isinstance(value, kinds)


def shape_errors(data, shape):
    """shape(경로 → 타입) 대로 data 의 모양을 본다. 어긋난 항목을 '경로: 이유' 문자열 목록으로 돌려준다."""
    out = []
    if not isinstance(data, dict):
        return ["맨 바깥이 dict 가 아니다 (%s)" % type(data).__name__]
    for path in sorted(shape):
        spec = shape[path]
        cur, missing = data, False
        for part in path.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                missing = True
                break
        if missing:
            out.append("%s: 없음" % path)
        elif not _type_ok(cur, spec):
            out.append("%s: %s 이어야 하는데 %s" % (path, spec, "null" if cur is None else type(cur).__name__))
    return out


def check_shapes(problems, notes, shapes=None, loader=None):
    """현황판이 읽는 결과 파일의 모양 검산. 파일이 없으면 알림만(아직 안 돈 것), 있는데 모양이 다르면 문제."""
    shapes = SHAPES if shapes is None else shapes
    loader = load_json if loader is None else loader
    checked, absent = 0, []
    for path in sorted(shapes):
        d = loader(path)
        if d is None:
            if path not in OPTIONAL_FILES:
                absent.append(path)
            continue
        errs = shape_errors(d, shapes[path])
        if errs:
            problems.append("형식: %s — %s" % (path, "; ".join(errs)))
        else:
            checked += 1
    if absent:
        notes.append("형식 검산 건너뜀(파일 없음): %s" % ", ".join(absent))
    return checked


def load_rows(path="funding_history.jsonl"):
    rows = []
    try:
        with open(path, encoding="utf-8") as fp:
            for n, line in enumerate(fp, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append((n, json.loads(line)))
                except ValueError:
                    rows.append((n, None))
    except IOError:
        pass
    return rows


def check_math(d, problems, notes):
    """저장된 연환산을 원본 펀딩비에서 다시 계산해 대조한다."""
    fee = (d.get("summary") or {}).get("fee_drag_apr_pct")
    if fee is None:
        notes.append("수수료 차감 정보 없음 — 예전 형식 파일로 보인다")
        fee = 0.0

    # 보유기간은 funding.json 에 기록된 값을 우선한다 (가정이 바뀌어도 대조가 맞도록)
    hold = (d.get("fee_assumption") or {}).get("assumed_hold_days") or HOLD_DAYS
    checked, legacy = 0, 0
    for coin, cd in (d.get("coins") or {}).items():
        for v in cd.get("venues", []):
            h = v.get("interval_hours")
            if not h:
                problems.append("%s/%s: 정산주기가 비어 있다" % (coin, v.get("venue")))
                continue

            # 판정에 쓴 원본 비율을 고른다 (7일평균 우선 — funding.py 와 같은 규칙)
            raw = v.get("funding_rate_avg7d")
            if raw is None:
                raw = v.get("funding_rate_now")
            if raw is None:
                continue

            redone = raw * (24.0 / h) * 365.0 * 100.0
            gross = v.get("gross_apr_pct")
            if gross is None:
                legacy += 1          # 수수료 반영 전에 저장된 값. 대조할 대상이 없다.
                continue
            if abs(redone - gross) > TOL:
                problems.append("%s/%s: 펀딩 연환산 불일치 (저장 %.4f vs 재계산 %.4f)"
                                % (coin, v.get("venue"), gross, redone))
                continue

            # 거래소마다 수수료가 다르다. 저장된 체결 수수료율로 연 부담을 다시 계산한다.
            sp, pp = v.get("fee_spot_taker_pct"), v.get("fee_perp_taker_pct")
            vfee = (2.0 * (sp + pp) * 365.0 / hold) if (sp is not None and pp is not None) \
                else v.get("fee_drag_apr_pct", fee)
            if v.get("fee_drag_apr_pct") is not None and abs(vfee - v["fee_drag_apr_pct"]) > TOL:
                problems.append("%s/%s: 수수료 연환산 불일치 (저장 %.4f vs 재계산 %.4f)"
                                % (coin, v.get("venue"), v["fee_drag_apr_pct"], vfee))
                continue
            net = v.get("decision_apr_pct")
            if net is not None and abs((gross - vfee) - net) > TOL:
                problems.append("%s/%s: 수수료 차감 불일치 (저장 %.4f vs 재계산 %.4f)"
                                % (coin, v.get("venue"), net, gross - vfee))
                continue
            checked += 1

        # 대표 거래소가 실제로 순수익 1위인지
        vs = cd.get("venues") or []
        best = cd.get("best")
        if vs and best:
            cand = [v for v in vs if v.get("decision_apr_pct") is not None]
            top = max(cand, key=lambda v: (1 if v.get("basis") == "7일평균" else 0,
                                           v["decision_apr_pct"])) if cand else None
            if top is None:
                continue
            if top.get("venue") != best.get("venue"):
                problems.append("%s: 대표 거래소가 1위가 아니다 (%s 선택, %s 가 위)"
                                % (coin, best.get("venue"), top.get("venue")))

    if legacy:
        notes.append("%d건은 수수료 반영 전 형식이라 대조를 건너뛰었다" % legacy)
    return checked


def check_quality(d, problems, notes):
    s = d.get("summary") or {}
    ok_n = len(d.get("sources_ok") or [])
    failed = d.get("sources_failed") or {}

    if ok_n == 0:
        problems.append("모든 거래소 수집 실패 — 수치를 믿을 수 없다")
    elif ok_n < 2:
        problems.append("거래소 %d곳만 성공 — 교차 확인이 안 된다" % ok_n)

    cov = s.get("avg_coverage")
    if cov and "/" in str(cov):
        got, total = str(cov).split("/")
        if total != "0" and got != total:
            notes.append("7일 평균이 %s 코인만 붙었다" % cov)

    if s.get("state") == "진입 가능" and s.get("best_basis") != "7일평균":
        problems.append("7일 평균 없이 진입 판정이 나왔다 — 안전장치가 안 먹었다")

    for name, msg in failed.items():
        notes.append("%s 수집 실패: %s" % (name, str(msg)[:80]))


def check_history(problems, notes):
    rows = load_rows()
    if not rows:
        notes.append("기록 파일이 아직 없다")
        return

    seen, dates = {}, []
    for n, r in rows:
        if r is None:
            problems.append("%d번째 줄이 깨져 있다" % n)
            continue
        date = r.get("date")
        if not date:
            problems.append("%d번째 줄에 날짜가 없다" % n)
            continue
        if date in seen:
            problems.append("날짜 %s 가 %d번, %d번 줄에 중복" % (date, seen[date], n))
        seen[date] = n
        dates.append(date)

    if dates != sorted(dates):
        problems.append("기록이 날짜순이 아니다")

    parsed = []
    for date in sorted(set(dates)):
        try:
            parsed.append(datetime.strptime(date, "%Y-%m-%d"))
        except ValueError:
            problems.append("날짜 형식이 이상하다: %s" % date)
    for a, b in zip(parsed, parsed[1:]):
        gap = (b - a).days
        if gap > MAX_GAP_DAYS:
            notes.append("%s 와 %s 사이 %d일 비어 있다"
                         % (a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d"), gap))

    notes.append("기록 %d일치 (%s ~ %s)"
                 % (len(parsed),
                    parsed[0].strftime("%Y-%m-%d") if parsed else "-",
                    parsed[-1].strftime("%Y-%m-%d") if parsed else "-"))


def check_scalp(problems, notes):
    """초단타(scalp.json) 검산: 저장된 순수익을 총수익과 체결 비용에서 다시 계산해 대조한다.

    체결 1회 비용 = 시장가면 수수료 + 호가폭/2, 지정가면 수수료. 규칙별로 시장가·지정가
    체결 횟수(taker_sides / maker_sides)가 저장돼 있어 비용 총액을 그대로 재계산할 수 있다."""
    d = load_json("scalp.json")
    if d is None:
        notes.append("scalp.json 이 없다 — 초단타 검증이 아직 안 돌았다")
        return 0
    rows = d.get("rows") or []
    markets = d.get("markets") or {}
    if not rows:
        problems.append("초단타: 규칙 결과가 하나도 없다 (모든 시장 수집 실패)")
        return 0
    checked = 0
    for r in rows:
        m = markets.get("%s:%s" % (r.get("venue"), r.get("coin")))
        if not m:
            problems.append("초단타 %s/%s: 시장 정보가 없다" % (r.get("venue"), r.get("coin")))
            continue
        cost = m.get("cost") or {}
        taker, maker, spread = cost.get("taker_pct"), cost.get("maker_pct"), cost.get("spread_pct_est")
        if None in (taker, maker, spread):
            problems.append("초단타 %s/%s: 비용 정보가 비어 있다" % (r["venue"], r["coin"]))
            continue
        tag = "%s/%s/%s/%s" % (r["venue"], r["coin"], r.get("tf"), r.get("strategy"))
        n, g = r.get("trades", 0), r.get("gross_pct", 0.0)
        ms, ts = r.get("maker_sides"), r.get("taker_sides")
        if ms is None or ts is None or ms + ts != 2 * n:
            problems.append("초단타 %s: 체결 횟수가 매매 건수와 안 맞는다 (지정가 %s + 시장가 %s != 2×%d)" % (tag, ms, ts, n))
            continue
        if r.get("exec") == "market" and ms != 0:
            problems.append("초단타 %s: 시장가 규칙에 지정가 체결이 있다" % tag)
            continue
        redo_fee = ms * maker + ts * (taker + spread / 2.0)
        if abs(redo_fee - r.get("fee_pct", 0.0)) > TOL:
            problems.append("초단타 %s: 비용 불일치 (저장 %.4f vs 재계산 %.4f)" % (tag, r.get("fee_pct"), redo_fee))
            continue
        if abs((g - redo_fee) - r.get("net_pct", 0.0)) > TOL:
            problems.append("초단타 %s: 순수익 불일치 (저장 %.4f vs 재계산 %.4f)" % (tag, r.get("net_pct"), g - redo_fee))
            continue
        if abs(r.get("first_half_net_pct", 0.0) + r.get("second_half_net_pct", 0.0) - r.get("net_pct", 0.0)) > TOL:
            problems.append("초단타 %s: 앞·뒤 반나절 합이 하루 순수익과 다르다" % tag)
            continue
        if r.get("robust") and (n < 10 or r.get("net_pct", 0) <= 0 or not r.get("beats_baseline")):
            problems.append("초단타 %s: 견고 표시 조건이 안 맞는다" % tag)
            continue
        checked += 1
    s = d.get("summary") or {}
    real = [r for r in rows if r.get("strategy") != "baseline_hold5"]
    if s.get("rows_total") != len(real):
        problems.append("초단타: 요약의 조합 수(%s)가 실제(%d)와 다르다" % (s.get("rows_total"), len(real)))
    pos = sum(1 for r in real if r.get("net_pct", 0) > 0)
    if s.get("rows_positive") != pos:
        problems.append("초단타: 요약의 플러스 조합 수(%s)가 실제(%d)와 다르다" % (s.get("rows_positive"), pos))
    if len(markets) < 2:
        notes.append("초단타: 시장 %d곳뿐 — 교차 확인이 약하다" % len(markets))
    for k, v in (d.get("failed") or {}).items():
        notes.append("초단타 수집 실패 %s: %s" % (k, str(v)[:80]))
    return checked


def check_scalp_history(problems, notes):
    rows = load_rows("scalp_history.jsonl")
    if not rows:
        notes.append("초단타 기록 파일이 아직 없다")
        return
    seen, dates = {}, []
    for n, r in rows:
        if r is None:
            problems.append("초단타 기록 %d번째 줄이 깨져 있다" % n)
            continue
        # 평가일(UTC) 기준. 실행일 date 는 한국 날짜라 늦은 실행과 다음 실행이 같은 date 를 가질 수 있다(12/3)
        date = r.get("eval_day_utc") or r.get("date")
        if not date:
            problems.append("초단타 기록 %d번째 줄에 날짜가 없다" % n)
            continue
        if date in seen:
            problems.append("초단타 기록 평가일 %s 가 %d번, %d번 줄에 중복" % (date, seen[date], n))
        seen[date] = n
        dates.append(date)
    if dates != sorted(dates):
        problems.append("초단타 기록이 날짜순이 아니다")
    notes.append("초단타 기록 %d일치 (평가일 %s ~ %s)" % (len(dates), dates[0] if dates else "-", dates[-1] if dates else "-"))


def check_jsonl_dates(path, label, problems, notes):
    """기록 파일의 날짜 중복·순서만 본다 (연구 파일은 수치 재계산 대상이 아니다)."""
    rows = load_rows(path)
    if not rows:
        notes.append("%s 기록 파일이 아직 없다" % label)
        return
    seen, dates = {}, []
    for n, r in rows:
        if r is None or not r.get("date"):
            problems.append("%s 기록 %d번째 줄이 깨졌거나 날짜가 없다" % (label, n))
            continue
        if r["date"] in seen:
            problems.append("%s 기록 날짜 %s 가 %d번, %d번 줄에 중복" % (label, r["date"], seen[r["date"]], n))
        seen[r["date"]] = n
        dates.append(r["date"])
    if dates != sorted(dates):
        problems.append("%s 기록이 날짜순이 아니다" % label)
    notes.append("%s 기록 %d일치 (%s ~ %s)" % (label, len(dates), dates[0] if dates else "-", dates[-1] if dates else "-"))


def check_cycle(problems, notes):
    """BTC 사이클(P36): 저장된 분할매수 평균단가를 체결가 목록에서 다시 계산해 대조하고, 낙폭 계단 체결가가 계단 가격 이하인지,
    평가 수익·낙폭이 종가에서 다시 나오는지 본다."""
    d = load_json("cycle.json")
    if d is None:
        notes.append("cycle.json 이 없다")
        return 0
    import cycle as C
    checked = 0
    for name, key in (("분할매수", "ladder"), ("DCA", "dca")):
        sec = d.get(key) or {}
        buys = sec.get("fills") if key == "ladder" else None
        if buys:
            bk = C.book(buys, C.TRANCHE, d["close"])
            if abs((bk["avg_cost"] or 0) - (sec.get("avg_cost") or 0)) > 0.02:
                problems.append("사이클 %s: 평균단가 불일치 (저장 %s vs 재계산 %s)" % (name, sec.get("avg_cost"), bk["avg_cost"]))
            levels = dict(C.LADDER)
            for x in buys:
                if x["name"] in levels and x["price"] > C.ATH_CLOSE * (1 + levels[x["name"]]) + 1e-6:
                    problems.append("사이클 %s: %s 체결가 %s 가 계단 가격보다 높다" % (name, x["name"], x["price"]))
        if sec.get("n", 0) and sec.get("mtm_pct") is not None and sec.get("avg_cost"):
            mtm = (d["close"] * C.sell_value_mult() / sec["avg_cost"] - 1) * 100
            if abs(mtm - sec["mtm_pct"]) > 0.05:
                problems.append("사이클 %s: 평가 수익 불일치 (저장 %s vs 재계산 %.2f)" % (name, sec["mtm_pct"], mtm))
        checked += 1
    if abs(d.get("dd_pct", 0) - (d["close"] / C.ATH_CLOSE - 1) * 100) > 0.01:
        problems.append("사이클: 낙폭 불일치 (저장 %s)" % d.get("dd_pct"))
    return checked


def check_trendline(problems, notes):
    """추세선 채널(P42): 순방향 매매가 모두 시작일 이후 진입인지, 저장된 건수·순수익·손익비가 매매 목록에서 다시 나오는지,
    매매마다 손익이 진입가·청산가·비용에서 다시 나오는지 본다."""
    d = load_json("trendline.json")
    if d is None:
        notes.append("trendline.json 이 없다")
        return 0
    import trendline_track as TT
    checked = 0
    for v, vd in (d.get("venues") or {}).items():
        cost = TT.VENUES.get(v, {}).get("cost_pct")
        if cost is None or abs(cost - vd.get("cost_pct", -1)) > 1e-9:
            problems.append("추세선 %s: 비용이 고정값과 다르다 (저장 %s)" % (v, vd.get("cost_pct")))
        for name, ev in [("기본", vd)] + [(k, e) for k, e in (vd.get("variants") or {}).items()]:
            trades = ev["portfolio"]["forward_trades"]
            fw = ev["portfolio"]["stats"]["forward"]
            for t in trades:
                if t["entry_date"] < TT.FORWARD_FROM:
                    problems.append("추세선 %s/%s: %s 진입 %s 가 순방향 시작일 전" % (v, name, t["market"], t["entry_date"]))
                pnl = (t["exit"] / t["entry"] - 1) * 100 - (cost or 0)
                if abs(pnl - t["pnl"]) > 0.02:
                    problems.append("추세선 %s/%s: %s %s 손익 불일치 (저장 %s vs 재계산 %.4f)" % (v, name, t["market"], t["entry_date"], t["pnl"], pnl))
            pn = [t["pnl"] for t in trades]
            if fw["trades"] != len(pn) or abs((fw["net_pct"] or 0) - sum(pn)) > 0.02 or fw["profit_factor"] != TT.profit_factor(pn):
                problems.append("추세선 %s/%s: 순방향 합계 불일치 (저장 %s건 %s%% vs 목록 %d건 %.2f%%)" % (v, name, fw["trades"], fw["net_pct"], len(pn), sum(pn)))
            checked += 1
    return checked


def check_basis(problems, notes):
    """베이시스 캐리: 저장된 연환산을 선물가·현물가·만기일수에서 다시 계산해 대조한다."""
    d = load_json("basis.json")
    if d is None:
        notes.append("basis.json 이 없다")
        return 0
    one_off = (d.get("fee_assumption") or {}).get("one_off_total_pct")
    checked = 0
    for coin, cd in (d.get("coins") or {}).items():
        for c in cd.get("contracts", []):
            days, fut, spot = c.get("days"), c.get("fut_px"), c.get("spot_px")
            if not days or not fut or not spot:
                problems.append("베이시스 %s/%s: 값이 비어 있다" % (coin, c.get("inst")))
                continue
            if not c.get("eligible"):
                continue        # 만기 임박 계약은 연환산이 튀어 판정에 안 쓴다 — 대조도 생략
            gross = (fut / spot - 1.0) * 365.0 / days * 100.0
            fee = (one_off if one_off is not None else c.get("fee_one_off_pct", 0.0)) * 365.0 / days
            tol = max(0.05, 0.002 * abs(gross))
            if abs(gross - c.get("gross_apr_pct", 0)) > tol or abs((gross - fee) - c.get("net_apr_pct", 0)) > tol:
                problems.append("베이시스 %s/%s: 연환산 불일치 (저장 총 %.3f 순 %.3f vs 재계산 %.3f / %.3f)"
                                % (coin, c.get("inst"), c.get("gross_apr_pct", 0), c.get("net_apr_pct", 0), gross, gross - fee))
                continue
            checked += 1
        best = cd.get("best")
        elig = [c for c in cd.get("contracts", []) if c.get("eligible")]
        if best and "exec_net_apr_pct" in best:      # 2026-11-30 P44 부터: 대표 = 호가 기준 순수익 1위
            q = [c for c in elig if c.get("exec_net_apr_pct") is not None]
            if not q or max(q, key=lambda c: c["exec_net_apr_pct"])["inst"] != best["inst"]:
                problems.append("베이시스 %s: 대표 계약이 호가 기준 순수익 1위가 아니다" % coin)
            for c in q:
                ex = ((c["bid"] / c["spot_ask"] - 1.0) * 365.0 / c["days"] * 100.0) - (one_off if one_off is not None else c.get("fee_one_off_pct", 0.0)) * 365.0 / c["days"]
                if abs(ex - c["exec_net_apr_pct"]) > max(0.05, 0.002 * abs(ex)):
                    problems.append("베이시스 %s/%s: 호가 기준 연환산 불일치 (저장 %s vs 재계산 %.3f)" % (coin, c.get("inst"), c["exec_net_apr_pct"], ex))
        elif best and elig and max(elig, key=lambda c: c["net_apr_pct"])["inst"] != best["inst"]:
            problems.append("베이시스 %s: 대표 계약이 순수익 1위가 아니다" % coin)
    return checked


def check_turtle(problems, notes):
    """터틀: 저장된 실현 순수익을 매매별 수익률의 복리 곱에서 다시 계산해 대조하고, 손절가 산식을 본다."""
    d = load_json("turtle.json")
    if d is None:
        notes.append("turtle.json 이 없다")
        return 0
    checked = 0
    for v, vd in (d.get("venues") or {}).items():
        items = [("%s/%s" % (v, m), md) for m, md in (vd.get("markets") or {}).items()]
        if vd.get("portfolio"):
            items.append(("%s/포트폴리오" % v, vd["portfolio"]))
        for vn, e in (vd.get("variants") or {}).items():
            items += [("%s/%s/%s" % (vn, v, m), md) for m, md in (e.get("markets") or {}).items()]
            if e.get("portfolio"):
                items.append(("%s/%s/포트폴리오" % (vn, v), e["portfolio"]))
        for name, md in items:
            rets = md.get("returns_pct") or []
            st = md.get("stats") or {}
            net = 1.0
            for r in rets:
                net *= 1.0 + r / 100.0
            net = (net - 1.0) * 100.0
            if st.get("trades") != len(rets):
                problems.append("터틀 %s: 매매 수(%s)와 수익률 목록(%d)이 다르다" % (name, st.get("trades"), len(rets)))
                continue
            if abs(net - (st.get("realized_net_pct") or 0.0)) > max(0.01, 0.001 * abs(net)):
                problems.append("터틀 %s: 실현 순수익 불일치 (저장 %.3f vs 재계산 %.3f)" % (name, st.get("realized_net_pct") or 0.0, net))
                continue
            mult = (d.get("rules") or {}).get("stop_n_mult", 2.0)
            for t in (md.get("recent_trades") or []) + (md.get("forward_trades") or []):
                sign = 1 if t.get("dir") == "long" else -1
                if abs(t["stop"] - (t["entry"] - sign * mult * t["n_at_entry"])) > max(1e-6, 1e-3 * t["entry"]):
                    problems.append("터틀 %s: 손절가가 진입가 ∓ %sN 이 아니다 (%s)" % (name, mult, t.get("entry_date")))
                    break
            checked += 1
    return checked


def check_grid(problems, notes):
    """그리드(종사종팔): 저장된 승률·만기 비율이 매매 수와 맞는지, 순방향 티어의 익절가가 매수가×(1+익절률)인지 본다."""
    d = load_json("grid.json")
    if d is None:
        notes.append("grid.json 이 없다")
        return 0
    checked = 0
    versions = (d.get("rules") or {}).get("versions") or {}
    for sym, res in (d.get("symbols") or {}).items():
        for wk, w in (res.get("windows") or {}).items():
            for v in versions:
                m = w.get(v)
                if not m:
                    continue
                if m.get("max_drawdown_pct", 0) > 1e-9:
                    problems.append("그리드 %s %s %s: 최대낙폭이 양수다" % (sym, wk, v))
                    continue
                if m.get("trades") and m.get("expired_sells") is not None:
                    share = m["expired_sells"] / m["trades"] * 100.0
                    if abs(share - (m.get("expired_share_pct") or 0.0)) > 0.05:
                        problems.append("그리드 %s %s %s: 만기 매도 비율 불일치 (저장 %.2f vs 재계산 %.2f)" % (
                            sym, wk, v, m.get("expired_share_pct") or 0.0, share))
                        continue
                checked += 1
        for v, fw in (res.get("forward") or {}).items():
            tgt = (versions.get(v) or {}).get("target_pct")
            for t in fw.get("tiers") or []:
                if tgt is None:
                    break
                want = t["buy_px"] * (1.0 + tgt / 100.0)
                if abs(t["target_px"] - want) > max(1e-6, 1e-4 * want):
                    problems.append("그리드 %s %s 순방향: 익절가가 매수가×(1+%s%%) 가 아니다 (%s)" % (sym, v, tgt, t.get("buy_date")))
                    break
    return checked


def check_reversal(problems, notes):
    """추세 전환(4시간봉): 실현 순수익을 매매별 수익률의 복리 곱에서 다시 계산해 대조하고, 손절·진입 규칙을 본다.
    - 손절 시작값(pattern_low) 은 최종 손절선 이하여야 한다(손절선은 올라가기만 한다)
    - 눌림 지정가 진입(pullback_limit)은 목선 이하 가격에 체결돼야 한다
    - 손절 청산(reason=stop)은 pattern_low 이하 가격에 나가야 한다"""
    d = load_json("reversal.json")
    if d is None:
        notes.append("reversal.json 이 없다")
        return 0
    checked = 0
    for v, vd in (d.get("venues") or {}).items():
        items = [("%s/%s" % (v, m), md) for m, md in (vd.get("markets") or {}).items()]
        if vd.get("portfolio"):
            items.append(("%s/포트폴리오" % v, vd["portfolio"]))
        for vn, e in (vd.get("variants") or {}).items():
            items += [("%s/%s/%s" % (vn, v, m), md) for m, md in (e.get("markets") or {}).items()]
            if e.get("portfolio"):
                items.append(("%s/%s/포트폴리오" % (vn, v), e["portfolio"]))
        for name, md in items:
            rets = md.get("returns_pct") or []
            st = md.get("stats") or {}
            net = 1.0
            for r in rets:
                net *= 1.0 + r / 100.0
            net = (net - 1.0) * 100.0
            if st.get("trades") != len(rets):
                problems.append("추세전환 %s: 매매 수(%s)와 수익률 목록(%d)이 다르다" % (name, st.get("trades"), len(rets)))
                continue
            if abs(net - (st.get("realized_net_pct") or 0.0)) > max(0.01, 0.001 * abs(net)):
                problems.append("추세전환 %s: 실현 순수익 불일치 (저장 %.3f vs 재계산 %.3f)" % (name, st.get("realized_net_pct") or 0.0, net))
                continue
            bad = None
            for t in (md.get("recent_trades") or []) + (md.get("forward_trades") or []):
                tol = 1e-6 * max(1.0, t["entry"])
                if t["stop_final"] < t["pattern_low"] - tol:
                    bad = "손절선이 패턴 저점보다 낮다 (%s)" % t.get("entry_date")
                elif t.get("entry_how") == "pullback_limit" and t["entry"] > t["neckline"] + tol:
                    bad = "눌림 지정가 진입이 목선보다 높다 (%s)" % t.get("entry_date")
                elif t.get("reason") == "stop" and t["exit"] > t["pattern_low"] + tol:
                    bad = "손절 청산가가 패턴 저점보다 높다 (%s)" % t.get("entry_date")
                if bad:
                    break
            if bad:
                problems.append("추세전환 %s: %s" % (name, bad))
                continue
            checked += 1
    return checked


def check_retest(problems, notes):
    """급상승·급하락 패턴(1시간봉): 실현 순수익을 매매별 수익률의 복리 곱에서 다시 계산해 대조하고, 손절·진입 규칙을 본다.
    - 롱: 최종 손절선 ≥ 시작 손절선(지지 하단), 손절 청산가 ≤ 시작 손절선, 확인 봉 진입가 ≥ 지지 하단
    - 숏: 부호 반대 (최종 손절선 ≤ 시작, 손절 청산가 ≥ 시작, 진입가 ≤ 지지 상단)
    - 지정가 변형(zone_limit): 롱 진입가 ≤ 지지 상단, 숏 진입가 ≥ 지지 하단"""
    d = load_json("retest.json")
    if d is None:
        notes.append("retest.json 이 없다")
        return 0
    checked = 0
    for v, vd in (d.get("venues") or {}).items():
        items = [("%s/%s" % (v, m), md) for m, md in (vd.get("markets") or {}).items()]
        if vd.get("portfolio"):
            items.append(("%s/포트폴리오" % v, vd["portfolio"]))
        for vn, e in (vd.get("variants") or {}).items():
            items += [("%s/%s/%s" % (vn, v, m), md) for m, md in (e.get("markets") or {}).items()]
            if e.get("portfolio"):
                items.append(("%s/%s/포트폴리오" % (vn, v), e["portfolio"]))
        for name, md in items:
            rets = md.get("returns_pct") or []
            st = md.get("stats") or {}
            net = 1.0
            for r in rets:
                net *= 1.0 + r / 100.0
            net = (net - 1.0) * 100.0
            if st.get("trades") != len(rets):
                problems.append("급상승패턴 %s: 매매 수(%s)와 수익률 목록(%d)이 다르다" % (name, st.get("trades"), len(rets)))
                continue
            if abs(net - (st.get("realized_net_pct") or 0.0)) > max(0.01, 0.001 * abs(net)):
                problems.append("급상승패턴 %s: 실현 순수익 불일치 (저장 %.3f vs 재계산 %.3f)" % (name, st.get("realized_net_pct") or 0.0, net))
                continue
            bad = None
            for t in (md.get("recent_trades") or []) + (md.get("forward_trades") or []):
                tol = 1e-6 * max(1.0, abs(t["entry"]))
                sg = 1.0 if t.get("dir") == "long" else -1.0
                if sg * (t["stop_final"] - t["stop0"]) < -tol:
                    bad = "손절선이 시작값(지지 경계)보다 불리하게 움직였다 (%s %s)" % (t.get("dir"), t.get("entry_date"))
                elif t.get("reason") == "stop" and sg * (t["exit"] - t["stop0"]) > tol:
                    bad = "손절 청산가가 지지 경계 안쪽이다 (%s %s)" % (t.get("dir"), t.get("entry_date"))
                elif t.get("entry_how") == "confirm_close" and (t["entry"] < t["zone_lo"] - tol if sg > 0 else t["entry"] > t["zone_hi"] + tol):
                    bad = "확인 봉 진입가가 지지 구간 바깥(손절 쪽)이다 (%s %s)" % (t.get("dir"), t.get("entry_date"))
                elif t.get("entry_how") == "zone_limit" and (t["entry"] > t["zone_hi"] + tol if sg > 0 else t["entry"] < t["zone_lo"] - tol):
                    bad = "지정가 진입이 지지 구간 바깥이다 (%s %s)" % (t.get("dir"), t.get("entry_date"))
                if bad:
                    break
            if bad:
                problems.append("급상승패턴 %s: %s" % (name, bad))
                continue
            checked += 1
    return checked


def check_kr(problems, notes):
    """한국 주식 종이매매(kr_breakout.json): 매매별 손익을 진입가·청산가·수량·수수료에서 다시 계산해 대조하고,
    손절가 규칙(진입가의 93% 이상)·계좌 수익률·고정 신호 기록·순방향 일수를 본다."""
    d = load_json("kr_breakout.json")
    if d is None:
        notes.append("kr_breakout.json 이 없다")
        return 0
    rules = d.get("rules") or {}
    fee, tax, stop_pct, eq0 = rules.get("fee_pct", 0.015), rules.get("tax_pct", 0.15), rules.get("stop_pct", 7.0), rules.get("equity0", 1e7)
    checked = 0
    for name, v in (d.get("variants") or {}).items():
        trades = (d.get("trades") or {}).get(name) or []
        if v.get("trades", 0) <= 100 and v.get("trades", 0) != len(trades):     # 목록은 최근 100건까지만 저장된다
            problems.append("한국주식 %s: 매매 수(%s)와 매매 목록(%d)이 다르다" % (name, v.get("trades"), len(trades)))
            continue
        bad = False
        for t in trades:
            cost_in = t["shares"] * t["entry"] * (1 + fee / 100.0)
            gross = t["exit"] * t["shares"]
            pnl = gross - gross * (fee + tax) / 100.0 - cost_in
            tol = 0.02 * t["shares"] + 1.0                      # 저장값이 소수 둘째 자리라 주당 ±0.01원
            if abs(pnl - t["pnl_krw"]) > tol:
                problems.append("한국주식 %s %s: 손익 불일치 (저장 %s vs 재계산 %.0f)" % (name, t["code"], t["pnl_krw"], pnl)); bad = True; break
            if t["stop"] < t["entry"] * (1 - stop_pct / 100.0) - 0.01 * t["entry"] / 100.0 - 1:
                problems.append("한국주식 %s %s: 손절가가 진입가의 %.0f%% 보다 낮다" % (name, t["code"], 100 - stop_pct)); bad = True; break
            # 손절 손실은 보통 −7%+비용 이지만, 시가가 손절가 아래로 뜨면(gap) 시가에 팔려 더 잃는다 — 그건 규칙대로다
            if t["why"] == "stop" and t["pnl_pct"] < -(stop_pct + 1.0) and not t.get("gap", "gap" not in t):
                problems.append("한국주식 %s %s: 손절 매매 손실이 %.1f%% 인데 갭 표시가 없다" % (name, t["code"], t["pnl_pct"])); bad = True; break
            if (t.get("exit") or 0) <= 0:      # 2026-11-23: 시가 0 봉으로 0원에 판 것으로 계산된 사고
                problems.append("한국주식 %s %s: 청산가가 %s 원 — 가격이 0 인 봉을 읽었다" % (name, t["code"], t.get("exit"))); bad = True; break
            if t["why"] == "stop" and t.get("gap") and t["exit"] > t["stop"] * (1 - 0.3 / 100) + 1:
                problems.append("한국주식 %s %s: 갭 손절인데 손절가보다 비싸게 팔렸다" % (name, t["code"])); bad = True; break
        if bad:
            continue
        if v.get("equity_final") is not None and abs((v["equity_final"] / eq0 - 1) * 100 - (v.get("total_return_pct") or 0)) > 0.02:
            problems.append("한국주식 %s: 수익률(%s)이 최종 평가액(%s)과 안 맞다" % (name, v.get("total_return_pct"), v.get("equity_final")))
            continue
        for p in v.get("open_positions") or []:
            if p["stop"] < p["entry"] * (1 - stop_pct / 100.0) - 1:
                problems.append("한국주식 %s 보유 %s: 손절가가 진입가의 %.0f%% 보다 낮다" % (name, p["code"], 100 - stop_pct)); break
        checked += 1
    # 기록 구조: 순방향 일수 = 규칙 고정일 이후 기록 중 휴장·중복이 아닌 날, 신호가 고정된 날은 그 신호가 있어야 한다
    rows = [r for _, r in load_rows("kr_breakout_history.jsonl") if r]
    fwd = d.get("forward") or {}
    if rows:
        frozen = [r for r in rows if r.get("signal_date")]
        for r in frozen:
            if r.get("signals") is None or "base" not in (r.get("signals") or {}):
                problems.append("한국주식 기록 %s: 신호 고정 날짜인데 신호가 없다" % r["date"])
        notes.append("한국주식 기록 %d일, 신호 고정 %d일, 순방향 %s일(휴장 %d일 제외), 일봉 지연 %s종목" % (
            len(rows), len(frozen), fwd.get("days"), len(fwd.get("skipped_days") or []), fwd.get("stale_codes")))
        if fwd.get("stale_codes"):
            notes.append("한국주식: 일봉 지연 종목이 있어 그날 신호는 고정되지 않았다 (다음 실행에서 고정)")
    return checked


def check_reversal_bars(problems, notes, path="reversal_bars.jsonl"):
    """추세 전환 4시간봉 기록: 봉 시각 중복·순서, 봉 시각이 4시간 경계인지, 시장 12개가 다 있는지."""
    rows = load_rows(path)
    if not rows:
        notes.append("추세 전환 4시간봉 기록 파일이 아직 없다")
        return 0
    seen, bars, checked = {}, [], 0
    for n, r in rows:
        if r is None or not r.get("bar"):
            problems.append("추세 전환 4시간봉 기록 %d번째 줄이 깨졌거나 봉 시각이 없다" % n)
            continue
        b = r["bar"]
        if b in seen:
            problems.append("추세 전환 4시간봉 기록 봉 %s 가 %d번, %d번 줄에 중복" % (b, seen[b], n))
        seen[b] = n
        bars.append(b)
        hh = b[11:13] if len(b) >= 16 else ""
        if hh not in ("00", "04", "08", "12", "16", "20") or b[14:16] != "00":
            problems.append("추세 전환 4시간봉 기록 봉 %s 가 4시간 경계가 아니다" % b)
            continue
        sig = r.get("signals") or {}
        if len(sig) and len(sig) != 12:
            miss = r.get("missing") or []
            if len(sig) + len(miss) == 12 and not set(miss) & set(sig):
                # 수집 실패가 표시된 봉(reversal.py 가 missing 에 적음) — 빠진 시장이 정확히 맞으면 기록만 한다
                notes.append("추세 전환 4시간봉 봉 %s: %s 수집 실패로 %d시장만 기록 (표시됨)" % (b, ", ".join(miss), len(sig)))
                checked += 1
                continue
            problems.append("추세 전환 4시간봉 기록 봉 %s 시장 수 %d (12 여야 한다)" % (b, len(sig)))
            continue
        checked += 1
    if bars != sorted(bars):
        problems.append("추세 전환 4시간봉 기록이 봉 시각순이 아니다")
    notes.append("추세 전환 4시간봉 기록 %d봉 (%s ~ %s UTC)" % (len(bars), bars[0] if bars else "-", bars[-1] if bars else "-"))
    return checked


def main():
    problems, notes = [], []

    d = load_json("funding.json")
    checked = 0
    if d is None:
        notes.append("funding.json 이 없다 — 오늘 수집이 아직 안 돌았다")
    else:
        checked = check_math(d, problems, notes)
        check_quality(d, problems, notes)

    check_history(problems, notes)
    scalp_checked = check_scalp(problems, notes)
    check_scalp_history(problems, notes)
    check_jsonl_dates("research_history.jsonl", "보조 연구", problems, notes)
    check_jsonl_dates("orderbook_history.jsonl", "호가창", problems, notes)
    basis_checked = check_basis(problems, notes)
    turtle_checked = check_turtle(problems, notes)
    reversal_checked = check_reversal(problems, notes)
    check_reversal_bars(problems, notes)
    retest_checked = check_retest(problems, notes)
    grid_checked = check_grid(problems, notes)
    cycle_checked = check_cycle(problems, notes)
    trendline_checked = check_trendline(problems, notes)
    kr_checked = check_kr(problems, notes)
    shape_checked = check_shapes(problems, notes)
    check_jsonl_dates("kr_sector_history.jsonl", "한국주식 업종", problems, notes)
    check_jsonl_dates("kr_breakout_history.jsonl", "한국주식 종이매매", problems, notes)
    for path, label in (("basis_history.jsonl", "베이시스"), ("funding_signal_history.jsonl", "펀딩 신호"),
                        ("kimchi_history.jsonl", "김치프리미엄"), ("momentum_history.jsonl", "듀얼 모멘텀"),
                        ("live_history.jsonl", "실전 캐리"), ("turtle_history.jsonl", "터틀"),
                        ("reversal_history.jsonl", "추세 전환"), ("retest_history.jsonl", "급상승 패턴"), ("forecast_history.jsonl", "예측 v2"), ("grid_history.jsonl", "그리드"),
                        ("cycle_history.jsonl", "BTC 사이클"), ("index_event_history.jsonl", "지수 편출 이벤트"), ("trendline_history.jsonl", "추세선 채널")):
        check_jsonl_dates(path, label, problems, notes)

    print("=== 검산 ===")
    print("재계산 대조: 캐리 %d건, 초단타 %d건, 베이시스 %d건, 터틀 %d건, 추세전환 %d건, 급상승패턴 %d건, 그리드 %d건, BTC 사이클 %d건, 추세선 %d건, 한국주식 %d건 통과" % (checked, scalp_checked, basis_checked, turtle_checked, reversal_checked, retest_checked, grid_checked, cycle_checked, trendline_checked, kr_checked))
    print("형식 대조: 현황판 결과 파일 %d개 통과 (키·타입)" % shape_checked)
    for m in notes:
        print("  · %s" % m)

    if problems:
        print()
        print("!!! 문제 %d건 !!!" % len(problems))
        for m in problems:
            print("  X %s" % m)
        return 1

    print("문제 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
