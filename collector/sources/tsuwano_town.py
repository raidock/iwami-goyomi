"""津和野町（役場）アダプター。2026-11-24 のサイトリニューアル後の新着JSONを読む。

実ページを読んで分かったこと（2026-12-09）:

1. 2026-11-24 に町サイトが別のCMSへ全面リニューアルした。旧URL
   （`/www/rss/news.rdf`・`/www/contents/…`）は**404ではなく200で**
   「ご指定のページは見つかりませんでした」のHTMLを返す。RSSとして読むと
   例外も出ずに0件になるので、health の0件検知でしか気づけなかった
   （11-24 から毎日 health が落ちていた）。

2. 新サイトには RSS が無い（`<link rel="alternate">` も本文のリンクも無い）。
   トップの「新着情報」と `/news_list.html` は、どちらも
   `/index.update.json` を JavaScript で読んで描いている。
   HTMLには一覧が入っていないので、HTMLを読んでも0件になる。

3. `/index.update.json` はサイト全体の更新一覧（旧 news.rdf と同じ役割）。
   1件の形は次のとおりで、掲載日も持っている:
       {"page_no": 5050, "page_name": "山城ガイドウォーク…",
        "url": "https://www.town.tsuwano.lg.jp/shisetsu/…/5050.html",
        "is_category_index": false, "description": "",
        "publish_datetime": "2026-11-26T09:08:37+09:00", "tag": [...]}

取得・取り直し・足切り・URL絞り込みは MunicipalRSS をそのまま使い、
**中身の読み方（JSON）だけを差し替える**。
"""
from __future__ import annotations

import json
from datetime import timedelta

from ..models import Event, today_jst
from .municipal_rss import MunicipalRSS


class TsuwanoTownJSON(MunicipalRSS):
    """津和野町。`feed_url` に `/index.update.json` を書いて使う。"""

    def parse_feed(self, text: str) -> list[Event]:
        # HTMLが返ってきたら（またURLが変わった等）黙って0件にしない。
        # 例外にすれば collect() が「解析に失敗」と警告を出す
        items = json.loads(text)
        if not isinstance(items, list):
            raise ValueError("新着JSONが配列ではありません")
        cutoff = (self.today or today_jst()) - timedelta(days=self.max_age_days)
        events: list[Event] = []
        for item in items:
            if not isinstance(item, dict) or item.get("is_category_index"):
                continue                      # 分類の目次ページは記事ではない
            title = (item.get("page_name") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not url:
                continue
            raw_date = item.get("publish_datetime") or ""
            published = self._parse_dt(raw_date)
            if published and published < cutoff:
                continue
            if self.url_include and not self.url_include.search(url):
                continue
            # 以下は MunicipalRSS.parse_feed と同じ詰め方（掲載日は開催日ではない）
            ev = Event.from_listing(title, raw_date, url, self.name)
            ev.prefecture = "島根県"
            ev.city = self.municipality
            ev.venue = None
            if not ev.date_start:
                ev.date_start = None
            ev.raw_date_text = ""
            ev.description = (item.get("description") or "").strip()[:400]
            ev.published_at = published
            ev.title = title
            events.append(ev)
        return events
