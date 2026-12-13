"""情報源の0件を、何日続いたら知らせるか。

`health` が落ちると GitHub から失敗の通知メールが届く。もとは**1回でも0件なら
落としていた**が、相手サイトが一時的に遅いだけで0件になる日がある
（2026-12-13、大田市観光協会のフィードが20秒で応答せず、取り直しても失敗。
翌日には読めた）。過去の単発の0件（江津・邑南・川本の観光協会、益田市）も
すべて翌日に戻っていて、通知はどれも空振りだった。

そこで**0件が2日続いたときだけ**落とす。1日目は記録して表示するだけ。
本当に壊れたときの通知は1日遅れるが、サイト改装（津和野町、2026-11-24）の
ような故障は毎日0件が続くので、2日目には必ず届く。

日数は**収集した日（日本時間の日付）**で数える。同じ日に手で何度収集しても
2日にはならない。収集が何日か抜けても、0件の記録の間に1件以上の日が
挟まっていなければ「続いている」とみなす（間が分からないので、知らせる側に倒す）。
"""
from __future__ import annotations

import json
import pathlib
from datetime import date

# 0件が何日続いたら health を落とすか
ALERT_AFTER_DAYS = 2


def update_zero_since(per_source: dict[str, int],
                      prev_zero_since: dict[str, str] | None,
                      today: date) -> dict[str, str]:
    """0件の情報源ごとに「0件が始まった日」を返す。

    前回も0件だった情報源は前回の開始日を引き継ぐ。1件以上に戻った情報源は
    消える（次に0件になったら、その日から数え直す）。
    """
    prev = prev_zero_since or {}
    out: dict[str, str] = {}
    for name, n in per_source.items():
        if n:
            continue
        out[name] = prev.get(name) or today.isoformat()
    return out


def zero_days(since: str, checked_on: date) -> int:
    """0件が何日目か（始まった日を1日目とする）。"""
    return (checked_on - date.fromisoformat(since)).days + 1


def judge(per_source: dict[str, int], zero_since: dict[str, str] | None,
          checked_on: date, after_days: int = ALERT_AFTER_DAYS
          ) -> tuple[list[str], dict[str, int]]:
    """(知らせる情報源, 様子見の情報源と日数) を返す。

    zero_since が無い（この仕組みより前の health.json）0件は1日目として扱う。
    """
    zs = zero_since or {}
    alert: list[str] = []
    watch: dict[str, int] = {}
    for name, n in per_source.items():
        if n:
            continue
        days = zero_days(zs.get(name) or checked_on.isoformat(), checked_on)
        if days >= after_days:
            alert.append(name)
        else:
            watch[name] = days
    return alert, watch


def write_health(path: pathlib.Path, per_source: dict[str, int], today: date,
                 checked_at: str) -> dict:
    """収集の結果を health.json に書く。0件の開始日は前回のファイルから引き継ぐ。"""
    prev_since: dict[str, str] = {}
    if path.exists():
        try:
            prev = json.loads(path.read_text("utf-8"))
        except ValueError:
            prev = {}
        prev_since = dict(prev.get("zero_since") or {})
        # zero_since を持たない古い health.json でも、前回0件だったものは
        # 前回の収集日から数える（切り替え直後の1日を見逃さないため）
        prev_on = prev.get("checked_on") or (prev.get("checked_at") or "")[:10]
        if prev_on:
            for name, n in (prev.get("per_source") or {}).items():
                if not n and name not in prev_since:
                    prev_since[name] = prev_on
    record = {"checked_at": checked_at,
              "checked_on": today.isoformat(),
              "per_source": per_source,
              "zero_since": update_zero_since(per_source, prev_since, today)}
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record
