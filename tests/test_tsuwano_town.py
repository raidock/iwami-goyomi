"""津和野町アダプターのテスト。

2026-11-24 の町サイトリニューアルでRSSが無くなり、旧 news.rdf は200で
「ページが見つかりません」のHTMLを返すようになった。RSSとして読むと例外も
出ずに0件になり、11-24 から毎日 health が落ちていた。
新サイトの新着一覧が読んでいる `/index.update.json` を読む。ここはその回帰テスト。

JSONは実物（2026-12-09 取得）の形をそのまま写したもの。
"""
import json
import sys
import pathlib
from datetime import date

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from collector.sources.tsuwano_town import TsuwanoTownJSON   # noqa: E402

UPDATE_JSON = json.dumps([
    {"page_no": 2208, "page_name": "「津和野町リサイクルカレンダー」有料広告を募集します",
     "url": "https://www.town.tsuwano.lg.jp/soshiki/kankyoseikatsuka/1/2208.html",
     "category_no": 230, "is_category_index": False, "is_shortcut": False,
     "description": "", "publish_datetime": "2026-11-30T17:21:03+09:00",
     "tag": [{"tag_no": 2, "tag_name": "事業者の方へ"}]},
    {"page_no": 5050, "page_name": "山城ガイドウォーク「中世の大手から中荒城を登城する」",
     "url": "https://www.town.tsuwano.lg.jp/shisetsu/bunka_akujutsu/kyodokan/2/5050.html",
     "category_no": 526, "is_category_index": False, "is_shortcut": True,
     "description": "", "publish_datetime": "2026-11-26T09:08:37+09:00", "tag": []},
    {"page_no": 1, "page_name": "観光・文化・スポーツ",
     "url": "https://www.town.tsuwano.lg.jp/kanko_bunka_sports/index.html",
     "is_category_index": True, "publish_datetime": "2026-11-24T00:00:00+09:00"},
    {"page_no": 9, "page_name": "古い記事",
     "url": "https://www.town.tsuwano.lg.jp/9.html",
     "is_category_index": False, "publish_datetime": "2020-01-01T00:00:00+09:00"},
], ensure_ascii=False)

# 旧URLが今返すもの（200のHTML）
OLD_URL_HTML = "<!DOCTYPE html><html><title>ご指定のページは見つかりませんでした／津和野町</title></html>"


def _src():
    return TsuwanoTownJSON(key="tsuwano_town", site="https://www.town.tsuwano.lg.jp",
                           municipality="津和野町",
                           feed_url="https://www.town.tsuwano.lg.jp/index.update.json",
                           today=date(2026, 12, 9))


def test_reads_update_json():
    evs = _src().parse_feed(UPDATE_JSON)
    titles = [e.title for e in evs]
    assert "山城ガイドウォーク「中世の大手から中荒城を登城する」" in titles
    walk = next(e for e in evs if "山城" in e.title)
    assert walk.url.endswith("/5050.html")
    assert walk.published_at == date(2026, 11, 26)
    assert walk.city == "津和野町" and walk.prefecture == "島根県"
    # 掲載日を開催日にしない
    assert walk.date_start is None


def test_skips_category_index_and_old_pages():
    titles = [e.title for e in _src().parse_feed(UPDATE_JSON)]
    assert "観光・文化・スポーツ" not in titles
    assert "古い記事" not in titles
    assert len(titles) == 2


def test_html_is_an_error_not_silent_zero():
    """また URL が変わって HTML が返ったら、黙って0件にせず解析失敗にする。"""
    with pytest.raises(ValueError):
        _src().parse_feed(OLD_URL_HTML)


def test_collect_uses_json(monkeypatch):
    s = _src()
    monkeypatch.setattr(s, "get", lambda url: UPDATE_JSON)
    assert len(s.collect()) == 2
