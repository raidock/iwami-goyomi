"""健康診断（health）は、0件が2日続いたときだけ落ちる。

2026-12-13: 大田市観光協会（oda_kanko）のフィードが20秒で応答せず、取り直しても
失敗して0件になり、health が落ちて失敗の通知が届いた。翌日には普通に読めた。
過去の単発の0件もすべて翌日に戻っていて、通知は空振りだった。
1日目は様子見（△）、2日続いたら異常（✗）にした。故障（例: 津和野町の
サイト改装、11-24 から毎日0件）は2日目に必ず知らせる。
"""
import io
import json
import pathlib
import sys
import tempfile
from contextlib import redirect_stdout
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import main
from collector.health import judge, update_zero_since, write_health, zero_days

D13 = date(2026, 12, 13)
D14 = date(2026, 12, 14)
D15 = date(2026, 12, 15)


def test_first_zero_day_starts_count():
    since = update_zero_since({"oda_kanko": 0, "oda_city": 97}, {}, D13)
    assert since == {"oda_kanko": "2026-12-13"}, since


def test_zero_continues_keeps_start_date():
    since = update_zero_since({"oda_kanko": 0}, {"oda_kanko": "2026-12-13"}, D14)
    assert since == {"oda_kanko": "2026-12-13"}, since


def test_recovered_source_is_forgotten():
    since = update_zero_since({"oda_kanko": 10}, {"oda_kanko": "2026-12-13"}, D14)
    assert since == {}, since


def test_zero_days_counts_start_day_as_one():
    assert zero_days("2026-12-13", D13) == 1
    assert zero_days("2026-12-13", D14) == 2


def test_one_day_zero_is_watch_not_alert():
    """12/13 の実例: 1日だけの0件では知らせない。"""
    alert, watch = judge({"oda_kanko": 0, "oda_city": 97},
                         {"oda_kanko": "2026-12-13"}, D13)
    assert alert == [], alert
    assert watch == {"oda_kanko": 1}, watch


def test_two_days_zero_alerts():
    alert, watch = judge({"tsuwano_town": 0}, {"tsuwano_town": "2026-11-24"},
                         date(2026, 11, 25))
    assert alert == ["tsuwano_town"], alert
    assert watch == {}, watch


def test_same_day_reruns_do_not_count_as_two_days():
    """同じ日に手で何度収集しても、2日にはならない。"""
    since = update_zero_since({"oda_kanko": 0}, {}, D13)
    since = update_zero_since({"oda_kanko": 0}, since, D13)
    alert, _ = judge({"oda_kanko": 0}, since, D13)
    assert alert == [], alert


def test_zero_again_after_recovery_starts_over():
    since = update_zero_since({"oda_kanko": 0}, {}, D13)
    since = update_zero_since({"oda_kanko": 10}, since, D14)
    since = update_zero_since({"oda_kanko": 0}, since, D15)
    alert, watch = judge({"oda_kanko": 0}, since, D15)
    assert alert == [] and watch == {"oda_kanko": 1}, (alert, watch)


def test_old_health_json_without_zero_since_is_day_one():
    """この仕組みより前の health.json（zero_since が無い）は1日目扱い。"""
    alert, watch = judge({"oda_kanko": 0}, None, D13)
    assert alert == [] and watch == {"oda_kanko": 1}, (alert, watch)


def test_write_health_carries_start_date_across_runs():
    """collect が書く health.json: 1日目→2日目で開始日が引き継がれ、health が落ちる。"""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="iwami-health-"))
    f = tmp / "health.json"
    f.write_text(json.dumps({"checked_at": "2026-12-12T10:47:15",
                             "per_source": {"oda_kanko": 10}}), encoding="utf-8")
    r1 = write_health(f, {"oda_kanko": 0}, D13, "2026-12-13T08:56:34")
    assert r1["zero_since"] == {"oda_kanko": "2026-12-13"}, r1
    assert judge(r1["per_source"], r1["zero_since"], D13)[0] == []
    r2 = write_health(f, {"oda_kanko": 0}, D14, "2026-12-14T08:56:34")
    assert r2["zero_since"] == {"oda_kanko": "2026-12-13"}, r2
    assert judge(r2["per_source"], r2["zero_since"], D14)[0] == ["oda_kanko"]


def test_write_health_reads_zero_from_old_format():
    """切り替え直後: 古い health.json（zero_since 無し）で前回0件なら、前回の日から数える。"""
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="iwami-health-"))
    f = tmp / "health.json"
    f.write_text(json.dumps({"checked_at": "2026-12-13T08:56:34",
                             "per_source": {"oda_kanko": 0}}), encoding="utf-8")
    r = write_health(f, {"oda_kanko": 0}, D14, "2026-12-14T08:56:34")
    assert r["zero_since"] == {"oda_kanko": "2026-12-13"}, r


def _run_health(record: dict) -> tuple[int, str]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="iwami-health-"))
    (tmp / "health.json").write_text(json.dumps(record, ensure_ascii=False),
                                     encoding="utf-8")
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main.cmd_health({"out_dir": str(tmp)})
    return rc, buf.getvalue()


def test_cmd_health_passes_on_first_zero_day():
    rc, out = _run_health({
        "checked_at": "2026-12-13T08:56:34", "checked_on": "2026-12-13",
        "per_source": {"oda_city": 97, "oda_kanko": 0},
        "zero_since": {"oda_kanko": "2026-12-13"}})
    assert rc == 0, out
    assert "△ oda_kanko" in out and "様子見" in out, out


def test_cmd_health_fails_on_second_zero_day():
    rc, out = _run_health({
        "checked_at": "2026-12-14T08:56:34", "checked_on": "2026-12-14",
        "per_source": {"oda_city": 97, "oda_kanko": 0},
        "zero_since": {"oda_kanko": "2026-12-13"}})
    assert rc == 1, out
    assert "✗ oda_kanko" in out and "[異常]" in out, out


def test_cmd_health_reads_old_format():
    """checked_on・zero_since の無い古い health.json でも落ちずに読める。"""
    rc, out = _run_health({"checked_at": "2026-12-13T08:56:34",
                           "per_source": {"oda_kanko": 0}})
    assert rc == 0, out


def test_cmd_health_all_alive():
    rc, out = _run_health({"checked_at": "2026-12-12T10:47:15",
                           "checked_on": "2026-12-12",
                           "per_source": {"oda_kanko": 10}, "zero_since": {}})
    assert rc == 0 and "すべての情報源が生きています" in out, out


def main_() -> int:
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    bad = 0
    for fn in fns:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            print(f"FAIL {fn.__name__}: {e}")
            bad += 1
    print(f"\n{len(fns) - bad}/{len(fns)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main_())
