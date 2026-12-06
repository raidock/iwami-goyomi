"""詳細ページからの日付抽出テスト。

実際に取得したページの構造を再現している。
- 江津 Go-Con2026: 見出しで区切られ、1ページに日付が7個ある
- 浜田 石央ふれあい余芸大会: 見出しがなく流し込み
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from datetime import date

from collector.extract import (TITLE_SOURCE, Extracted, apply_extracted,
                               drop_reversed_period, extract_dates)
from collector.models import Event

# 江津市 Go-Con2026（2026年5月18日掲載）の構造。日付が7個ある。
GOTSU_GOCON = """
<article>
  <p>掲載日：2026年5月18日更新</p>
  <h2>江津市ビジネスプランコンテスト（通称：Go-Con）の応募を開始します</h2>
  <h3>Go-Conの概要</h3>
  <h4>募集テーマ</h4>
  <p>江津市の課題解決につながるプロダクトやサービス</p>
  <h3>申し込み方法</h3>
  <h4>提出期限</h4>
  <p>8月3日（月曜日）</p>
  <p>正午必着</p>
  <h3>選考スケジュール</h3>
  <h4>公募期間</h4>
  <p>5月18日（月曜日）～8月3日（月曜日）</p>
  <h4>一次審査結果の通知</h4>
  <p>8月末頃を予定しています。</p>
  <h4>ブラッシュアップ勉強会について</h4>
  <p>9月28日（月曜日） 10月19日（月曜日） 11月16日（月曜日）</p>
  <h4>最終審査会（公開プレゼンテーション）</h4>
  <p>12月6日（日曜日）</p>
</article>
"""

# 浜田市 石央ふれあい余芸大会（2026年6月19日掲載）。見出しなしの流し込み。
HAMADA_YOGEI = """
<div>
  <p>登録日：2026年6月19日</p>
  <p>石央ふれあい余芸大会に出演してみませんか？</p>
  <p>12月13日（日） 午後1時～</p>
  <p>石央文化ホール</p>
  <p>7月31日（金）までに浜田ライオンズクラブ事務局へ TEL:0855-22-3759</p>
</div>
"""

# 表組みで日時が書かれている、よくある形
TABLE_STYLE = """
<table>
  <tr><th>日時</th><td>2026年9月13日（日曜日）午前10時から</td></tr>
  <tr><th>会場</th><td>浜田市世界こども美術館</td></tr>
  <tr><th>申込締切</th><td>2026年8月29日（金曜日）</td></tr>
</table>
"""

# 日付が1つもないページ（拾えないことを確認する）
NO_DATE = "<div><p>出前講座をご利用ください。ご希望の団体は担当課へご連絡ください。</p></div>"

# 浜田市「救命講習定期開催のお知らせ」（2026年7月23日掲載）の表。
# 見出しセルが th ではなく td。日付は和暦。前2回はすでに終了している。
HAMADA_KYUMEI = """
<div>
  <p>登録日：2026年7月23日</p>
  <table>
    <tr><td>講習種別</td><td>講習日時</td><td>会場</td><td>定員</td><td>申込 状況</td><td>申込方法</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和8年5月16日（土） 9：30～12：30</td><td>消防本部</td><td>24人</td><td>終了</td><td>電話またはFAX</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和8年7月15日（水） 13：30～16：30</td><td>消防本部</td><td>24人</td><td>終了</td><td>電話またはFAX</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和8年9月12日（土） 9：30～12：30</td><td>消防本部</td><td>24人</td><td>〇</td><td>電話またはFAX</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和8年11月18日（水） 13：30～16：30</td><td>消防本部</td><td>24人</td><td>〇</td><td>電話またはFAX</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和9年1月16日（土） 9：30～12：30</td><td>消防本部</td><td>24人</td><td>〇</td><td>電話またはFAX</td></tr>
    <tr><td>普通救命講習Ⅰ</td><td>令和9年3月17日（水） 13：30～16：30</td><td>消防本部</td><td>24人</td><td>〇</td><td>電話またはFAX</td></tr>
  </table>
</div>
"""

# 浜田市「山陰浜田港お魚料理教室」（2026年7月22日掲載）の表。
# 年が書かれておらず、第1回は掲載日より前に終わっている。
HAMADA_OSAKANA = """
<div>
  <p>登録日：2026年7月22日</p>
  <table>
    <tr><td></td><td>開催日</td><td>時間</td><td>会場</td><td>申込期間</td><td>備考</td></tr>
    <tr><td>第1回</td><td>6月20日(土)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>4月22日～5月22日</td><td></td></tr>
    <tr><td>第2回</td><td>7月18日(土)</td><td>16:00～19:00</td><td>いわみーる</td><td>5月20日～6月19日</td><td>特別講師</td></tr>
    <tr><td>第3回</td><td>8月22日(土)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>6月19日～7月24日</td><td>親子料理教室</td></tr>
    <tr><td>第4回</td><td>9月16日(水)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>7月22日～8月21日</td><td></td></tr>
    <tr><td>第5回</td><td>11月19日(木)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>9月18日～10月23日</td><td></td></tr>
    <tr><td>第6回</td><td>12月19日(土)</td><td>9:00～13:00</td><td>総合福祉センター</td><td>10月21日～11月20日</td><td></td></tr>
    <tr><td>第7回</td><td>1月20日(水)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>11月19日～12月18日</td><td></td></tr>
    <tr><td>第8回</td><td>2月18日(木)</td><td>10:00～13:00</td><td>総合福祉センター</td><td>12月22日～1月22日</td><td></td></tr>
  </table>
</div>
"""


def test_gotsu_picks_teishutsu_kigen_not_publication_date():
    """7個ある日付から「提出期限」の8月3日を選ぶ。掲載日5/18ではない。"""
    got = extract_dates(GOTSU_GOCON, ref=date(2026, 5, 18))
    assert got.deadline == date(2026, 8, 3), f"締切が違う: {got.deadline}"
    assert "提出期限" in got.deadline_source, got.deadline_source


def test_gotsu_does_not_pick_kenshu_dates_as_deadline():
    """勉強会(9/28)や結果通知(8月末)を締切と誤認しない。"""
    got = extract_dates(GOTSU_GOCON, ref=date(2026, 5, 18))
    assert got.deadline not in (date(2026, 9, 28), date(2026, 10, 19))


def test_hamada_flowing_text_gets_both():
    """見出しがない流し込みでも、開催日と締切を取り分ける。"""
    got = extract_dates(HAMADA_YOGEI, ref=date(2026, 6, 19))
    assert got.date_start == date(2026, 12, 13), f"開催日が違う: {got.date_start}"
    assert got.deadline == date(2026, 7, 31), f"締切が違う: {got.deadline}"


def test_table_style():
    got = extract_dates(TABLE_STYLE, ref=date(2026, 7, 1))
    assert got.date_start == date(2026, 9, 13), got.date_start
    assert got.deadline == date(2026, 8, 29), got.deadline


def test_table_columns_pick_next_session_not_the_first():
    """終わった回を飛ばして次回を選ぶ。5/16・7/15は終了済み。"""
    got = extract_dates(HAMADA_KYUMEI, ref=date(2026, 7, 23), today=date(2026, 7, 28))
    assert got.date_start == date(2026, 9, 12), f"次回が違う: {got.date_start}"
    assert got.session_count == 6, f"回数が違う: {got.session_count}"


def test_table_columns_do_not_set_date_end():
    """飛び石の6日間を「9月12日〜翌3月17日」と期間にしない（6か月続くと誤解される）。"""
    got = extract_dates(HAMADA_KYUMEI, ref=date(2026, 7, 23), today=date(2026, 7, 28))
    assert not hasattr(got, "date_end") or getattr(got, "date_end", None) is None


def test_table_columns_advance_as_sessions_pass():
    """今日が進めば次回も進む。全部過ぎたら最後の回を残す（勝手に消さない）。"""
    kw = dict(ref=date(2026, 7, 23))
    assert extract_dates(HAMADA_KYUMEI, today=date(2026, 9, 13), **kw).date_start \
        == date(2026, 11, 18)
    assert extract_dates(HAMADA_KYUMEI, today=date(2026, 9, 12), **kw).date_start \
        == date(2026, 9, 12), "当日は「次回」に含める"
    last = extract_dates(HAMADA_KYUMEI, today=date(2027, 6, 1), **kw)
    assert last.date_start == date(2027, 3, 17), "全部過ぎたら最後の回"


def test_table_without_year_reads_sessions_in_order():
    """年が無い列は「前の行より前に戻ったら翌年」と読む。

    掲載日基準の _to_date だけだと、掲載(7/22)より前に終わった第1回 6月20日を
    2027年と誤読し、回数も次回もずれる。
    """
    got = extract_dates(HAMADA_OSAKANA, ref=date(2026, 7, 22), today=date(2026, 7, 28))
    assert got.date_start == date(2026, 8, 22), f"次回が違う: {got.date_start}"
    assert got.session_count == 8, f"回数が違う: {got.session_count}"


def test_table_column_source_is_recorded():
    got = extract_dates(HAMADA_OSAKANA, ref=date(2026, 7, 22), today=date(2026, 7, 28))
    assert "開催日" in got.date_source and "全8回" in got.date_source, got.date_source


def test_vertical_table_still_uses_the_heading_path():
    """縦組みの表（th|td の2列）は従来どおり。回数は付けない。"""
    got = extract_dates(TABLE_STYLE, ref=date(2026, 7, 1), today=date(2026, 7, 1))
    assert got.date_start == date(2026, 9, 13)
    assert got.deadline == date(2026, 8, 29)
    assert got.session_count is None, "単発の催しに回数が付いた"


def test_multi_session_table_does_not_invent_a_deadline():
    """行ごとに違う「申込期間」を、催し全体の締切として取らない。

    お魚料理教室は回ごとに申込期間が別。列の最後（1月22日）を締切にすると、
    次回(8/22)の申込とは無関係の日付が出る。
    """
    got = extract_dates(HAMADA_OSAKANA, ref=date(2026, 7, 22), today=date(2026, 7, 28))
    assert got.deadline is None, f"無関係の締切を拾った: {got.deadline}（{got.deadline_source}）"


# はまナビ「どんちっちはまだ!スタンプラリー2026」（2026年7月21日掲載）。
# 【実施・応募期間】は、催しが8/1から12/15まで続き、応募もその日までという意味。
HAMANAVI_STAMP = """
<div>
  <p>スタンプ数に応じて抽選で総勢30名様に素敵な賞品が当たります！</p>
  <p>【実施・応募期間】 2026年8月1日（土）～12月15日（火）17：45まで</p>
  <p>【参加費】 無料</p>
  <p>【スタンプ設置施設】 全12ヶ所</p>
</div>
"""


# 浜田市の全ページ共通のフッター。32ページ中14ページで
# 「開庁時間」が日付を含む見出し節として拾われていた。
HAMADA_FOOTER = """
<div>
  <h3>開催日時</h3><p>2026年9月13日（日曜日）午前10時から</p>
  <div class="footer-content">
    <dl><dt>開庁時間</dt>
        <dd>月曜日～金曜日 （土曜日・日曜日・祝日及び12月29日～1月3日は閉庁）</dd></dl>
  </div>
  <div id="gnav"><a>12月1日 イベント一覧</a></div>
  <p class="footer-copyright">Copyright © Hamada City</p>
</div>
"""


def test_footer_and_nav_are_stripped_by_class():
    """枠の日付を拾わない。本文の日付は残る。"""
    got = extract_dates(HAMADA_FOOTER, ref=date(2026, 8, 1), today=date(2026, 8, 1))
    assert got.date_start == date(2026, 9, 13), f"本文の日付が消えた: {got.date_start}"
    assert got.deadline is None, f"枠から締切を拾った: {got.deadline}"


def test_stripping_matches_word_starts_not_substrings():
    """「innovation」を nav と読んで消さない（部分一致にしない）。"""
    html = ("<div class='innovation-section'>"
            "<h3>日時</h3><p>2026年9月13日（日曜日）</p></div>")
    got = extract_dates(html, ref=date(2026, 8, 1), today=date(2026, 8, 1))
    assert got.date_start == date(2026, 9, 13), "innovation を消してしまった"


def test_header_named_elements_are_kept():
    """header は除去しない。

    江津市の main_header には記事タイトルそのものが入る。タイトルに開催日を
    書く情報源があり（はまナビ「8月22日（土）有福温泉…」）、
    節の見出しを指す名前（section-header）も一般的。実測でも益がなかった。
    """
    html = ("<div class='main_header'><h1>夏祭りを開催します</h1></div>"
            "<div class='content_header'><h3>日時</h3><p>2026年9月13日</p></div>")
    got = extract_dates(html, ref=date(2026, 8, 1), today=date(2026, 8, 1))
    assert got.date_start == date(2026, 9, 13), "header を消して日付が取れなくなった"


# 大田市観光協会（ginzan-wm.jp）の実ページの構造。記事の下に「ほかの催し」の
# 一覧が div#sub_events_area で置かれ、他記事の見出しがそのまま入っている。
# 中の「【7月4日～8月30日まで】…」を締切として拾い、**全記事に同じ 2026-08-30**が
# 付いていた（4件中3件。残る1件は本文に本物の締切があり、そちらが先に当たっていた）。
GINZAN_SUB_EVENTS = """
<div id="main_content">
  <h1>島根の観光ビジネスを学ぶ！山陰ツーリズム人材育成塾</h1>
  <span><b>募集期間</b>：2026年6月25日（木）～ 7月17日（金）</span>
</div>
<div id="sub_events_area">
  <p class="events_order">※開催日順で掲載</p>
  <div class="event_box">
    <div class="txt">
      <p class="event_date">2026.7.4 - 8.30</p>
      <h3><a href="/events_post/kaigarashi-gurasuart/">【7月4日～8月30日まで】渚にほどける
          貝殻シーグラスアート作家 井上 麻菜美 個展</a></h3>
    </div>
  </div>
</div>
"""


def test_related_events_list_does_not_become_a_deadline():
    """関連記事一覧の日付を本文の日付と取り違えない。"""
    got = extract_dates(GINZAN_SUB_EVENTS, ref=date(2026, 6, 25), today=date(2026, 6, 25))
    assert got.deadline == date(2026, 7, 17), f"本物の締切が取れていない: {got.deadline}"
    assert got.deadline != date(2026, 8, 30), "ほかの催しの日付を締切にした"


def test_related_events_list_is_stripped_even_without_a_real_date():
    """本文に日付が無いページで、関連記事一覧から偽の締切を作らない。

    実際にはこちらが多数派だった（お知らせ記事に日付が無く、一覧だけがある）。
    """
    html = GINZAN_SUB_EVENTS.replace(
        "<span><b>募集期間</b>：2026年6月25日（木）～ 7月17日（金）</span>", "")
    got = extract_dates(html, ref=date(2026, 6, 25), today=date(2026, 6, 25))
    assert got.deadline is None, f"偽の締切が付いた: {got.deadline}"
    assert got.date_start is None, f"偽の開催日が付いた: {got.date_start}"


def test_sidebar_is_not_a_removal_word():
    """sidebar は除去語にしない。**入れると本文が丸ごと消える。**

    江津市観光協会は記事本文を包む div に `-sidebar-on` という状態クラスを
    付けている（サイドバー有りのレイアウト、の意）。実データで測ったところ、
    sidebar を除去語に足すと公開中の45件のうち5件で開催日が消えた。
    header を入れなかったのと同じ理由。**枠の名前と、枠の有無を示す名前は違う。**
    """
    html = ("<div class='l-container -sidebar-on'>"
            "<h3>日時</h3><p>2026年7月18日（土）10:00～</p></div>"
            "<aside class='l-sidebar'><p>2026年12月1日 バックナンバー</p></aside>")
    got = extract_dates(html, ref=date(2026, 6, 1), today=date(2026, 6, 1))
    assert got.date_start == date(2026, 7, 18), f"本文が消えた: {got.date_start}"


def test_fullwidth_space_in_the_label():
    """江津市観光協会は【日　時】と全角空白で字間を空ける。

    そのままだと「日時」に一致せず、開催日を1件も取れなかった。
    （江津駅前夜市場「夏祭り」。ページは（日）と書いているが2026-07-20は
    月曜＝海の日で、ページ側の曜日表記の誤り。日付はタイトルのR8.7.20と一致）
    """
    html = "<div><p>【日　時】2026年7月20日（日）17:00～21:00</p></div>"
    got = extract_dates(html, ref=date(2026, 6, 12), today=date(2026, 6, 12))
    assert got.date_start == date(2026, 7, 20), f"取れていない: {got.date_start}"


def test_kaisai_gappi_heading():
    """浜田市 一斉相談会の【開催月日】。「開催日」には部分一致しない。"""
    html = "<div><p>【開催月日】 2026年9月11日（金）</p><p>【場所と時間】浜田会場</p></div>"
    got = extract_dates(html, ref=date(2026, 7, 1), today=date(2026, 7, 1))
    assert got.date_start == date(2026, 9, 11), f"取れていない: {got.date_start}"


def test_jisshibi_heading():
    """浜田市 危険物取扱者保安講習の「対面講習の実施日・会場」。"""
    html = ("<div><h3>対面講習の実施日・会場</h3>"
            "<p>9月10日 (木)　浜田市下府町327番地114 島根県トラック協会</p></div>")
    got = extract_dates(html, ref=date(2026, 7, 16), today=date(2026, 7, 16))
    assert got.date_start == date(2026, 9, 10), f"取れていない: {got.date_start}"


def test_bare_kikan_is_an_event_period():
    """修飾語のない【期間】は開催期間（はまナビ 海開き）。"""
    html = ("<div><p>【期間】 2026年7月18日（土）～8月23日（日）</p>"
            "<p>【場所】 石見海浜公園 姉ヶ浜海水浴場</p></div>")
    got = extract_dates(html, ref=date(2026, 7, 14), today=date(2026, 7, 14))
    assert got.date_start == date(2026, 7, 18), f"開始が違う: {got.date_start}"
    assert got.date_end == date(2026, 8, 23), f"終わりが違う: {got.date_end}"


def test_qualified_kikan_is_still_not_an_event_period():
    """修飾語が付く「期間」は開催期間にしない。

    裸の「期間」だけを開催期間として扱う根拠は、実ページ32件で数えた結果
    応募の窓・雇用期間がすべて修飾語付きだったこと。ここが崩れると
    段階2で作った PERIOD_HEADS との区別も壊れる。
    """
    for label in ("募集期間", "公募期間", "申込期間", "雇用形態・期間"):
        html = f"<div><p>【{label}】 2026年7月1日～8月28日</p></div>"
        got = extract_dates(html, ref=date(2026, 6, 20), today=date(2026, 6, 20))
        assert got.date_start is None, f"「{label}」を開催日にした: {got.date_start}"


def test_kikan_is_not_added_to_held_heads():
    """「期間」を HELD_HEADS に入れると「募集期間」にも部分一致してしまう。"""
    from collector.extract import HELD_HEADS
    assert "期間" not in HELD_HEADS


def test_per_school_schedule_is_left_alone():
    """学校別の一覧は1つの日付に潰さない（段階1の複数日と同じ問題）。"""
    html = ("<div><h3>各小学校の健康診断日程</h3>"
            "<p>郷田小学校 10月22日(木曜日) 高角小学校 10月23日(金曜日)</p></div>")
    got = extract_dates(html, ref=date(2026, 7, 21), today=date(2026, 7, 21))
    assert got.date_start is None, f"学校別の日程を開催日にした: {got.date_start}"


# 浜田市「山陰浜田港お魚料理教室の開催について（受講者募集）」（2026年7月22日掲載）。
# 全角と半角が混ざり、締切の時刻に「分」まで書かれている。
# 締切として拾えず、開催日として自動公開されていた（2026-07 の実物で発見）。
HAMADA_OSAKANA_BOSHU = """
<div>
  <p>登録日：2026年7月22日</p>
  <p>◆日にち：令和８ 年９月１６日（水）</p>
  <p>◆時間：１０：００～１３：００</p>
  <p>◆申込締切：８ 月２1 日（金） 午後５時１５分まで</p>
</div>
"""

# 浜田市 世界こども美術館の企画展。「会期」は見出し要素として置かれている。
HAMADA_KAIKI = """
<div>
  <p>登録日：2026年6月30日</p>
  <strong>会期</strong>
  <p>7月4日（土）～９月27日（日）午前９時30分～午後5時
     休館日：毎週月曜日（但し7/20、8/10、9/21は開館）、7/21（火）、9/24（木）</p>
</div>
"""


def test_deadline_with_minutes_is_a_deadline_not_an_event_date():
    """「午後５時１５分まで」を締切として読む。

    分を許していなかったため締切に一致せず、代わりに _HELD_TAIL の
    「午後◯時」に当たって開催日として自動公開されていた。
    """
    got = extract_dates(HAMADA_OSAKANA_BOSHU, ref=date(2026, 7, 22),
                        today=date(2026, 7, 28))
    assert got.deadline == date(2026, 8, 21), f"締切が取れていない: {got.deadline}"
    assert got.date_start != date(2026, 8, 21), "締切を開催日にしている"


def test_kaiki_heading_is_an_event_period():
    """「会期」は催しが続く期間。始まりが開催日、終わりが date_end。"""
    got = extract_dates(HAMADA_KAIKI, ref=date(2026, 6, 30), today=date(2026, 7, 28))
    assert got.date_start == date(2026, 7, 4), f"会期の始まりが違う: {got.date_start}"
    assert got.date_end == date(2026, 9, 27), f"会期の終わりが違う: {got.date_end}"


# 邑南町観光協会（SWELLテーマ）の実ページ。**ラベルが `<th>` ではなく `<td>` で、
# 同じ表の中で行ごとに混ざる。** 値は次のセルにある。
OHNAN_KANKO = """
<table><tbody>
  <tr><th><span>名称</span></th><td>平和と 美術と 音楽と</td></tr>
  <tr><td><span><strong>開催時期</strong></span></td>
      <td>2026年8月5日（水）～8月9日（日）<br>10：00～17：00</td></tr>
  <tr><th><span>公式サイト等</span></th><td>https://example.com/</td></tr>
</tbody></table>
"""


def test_label_cell_written_as_td_is_still_read():
    """`<td><strong>開催時期</strong></td>` を見出しとして読む。

    `<strong>` は隣の兄弟しか見ていなかったため、値（次の `<td>`）に届かず、
    本文の別経路が終わりの日だけを拾って **8/9 だけ**になっていた。
    """
    got = extract_dates(OHNAN_KANKO, ref=date(2026, 7, 20), today=date(2026, 7, 20))
    assert got.date_start == date(2026, 8, 5), f"開始日が違う: {got.date_start}"
    assert got.date_end == date(2026, 8, 9), f"終わりが違う: {got.date_end}"
    assert "開催時期" in got.date_source, got.date_source


def test_kaisai_jiki_is_an_event_period():
    """**「開催時期」は期間。** 終わりを落とすと会期の途中で消える。

    「夏休みトロッコ 7/4〜8/30」の終わりを落とすと、7/5 から過去扱いになり、
    まだ2か月ある催しが畳まれる（設計判断4）。
    """
    from collector.extract import HELD_HEADS, SELF_PERIOD_HEADS
    assert "開催時期" in HELD_HEADS
    assert "開催時期" in SELF_PERIOD_HEADS, "期間として読まないと終わりの日を落とす"


def test_kaiki_survives_until_the_end_of_the_period():
    """会期の途中なら「これから」に残る（期間ものは終わりの日で見る）。"""
    from collector.models import Event
    from collector.publish import is_past
    got = extract_dates(HAMADA_KAIKI, ref=date(2026, 6, 30), today=date(2026, 7, 28))
    ev = _ev(date_start=got.date_start, date_end=got.date_end)
    ev.kind = "催し"
    assert not is_past(ev, date(2026, 7, 28)), "開催中なのに終了扱いになった"
    assert is_past(ev, date(2026, 9, 28)), "会期を過ぎても終了にならない"


def test_kaiki_is_not_left_in_period_event_words():
    """会期は PERIOD_EVENT_WORDS では一度も一致しない（死にコードだった）。"""
    from collector.extract import PERIOD_EVENT_WORDS, _is_event_period
    assert "会期" not in PERIOD_EVENT_WORDS
    assert _is_event_period("会期"), "会期が期間として扱われていない"


def test_period_heading_gives_both_the_start_and_the_deadline():
    """「実施・応募期間」から開始日と締切の両方を取る。

    if/elif で排他にしていたため、締切に消費されて開始日8/1が捨てられていた。
    """
    got = extract_dates(HAMANAVI_STAMP, ref=date(2026, 7, 21), today=date(2026, 7, 28))
    assert got.date_start == date(2026, 8, 1), f"開始日が取れていない: {got.date_start}"
    assert got.date_end == date(2026, 12, 15), f"終わりが違う: {got.date_end}"
    assert got.deadline == date(2026, 12, 15), f"締切が違う: {got.deadline}"


def test_koubo_kikan_is_not_an_event_period():
    """「公募期間」は応募の受付窓であって開催期間ではない。

    Go-Con の公募期間 5/18〜8/3 を開催日にすると、催しが5月に始まったことになる。
    """
    got = extract_dates(GOTSU_GOCON, ref=date(2026, 5, 18))
    assert got.date_start != date(2026, 5, 18), "公募期間の始まりを開催日にした"
    assert got.date_end is None, f"公募期間を開催期間にした: {got.date_end}"
    assert got.deadline == date(2026, 8, 3), "締切は従来どおり取れること"


def test_boshu_kikan_on_an_event_is_not_the_event_date():
    """種別が「催し」でも、募集期間の始まりは開催日ではない。

    さざんか祭り（開催10/31）に【募集期間】7/1〜8/28 があっても、
    date_start=7/1 にしてはいけない。日付の意味は見出しが決める。
    """
    html = ("<div><p>さざんか祭りを開催します</p>"
            "<p>【募集期間】 2026年7月1日～8月28日</p></div>")
    got = extract_dates(html, ref=date(2026, 6, 20), today=date(2026, 7, 28))
    assert got.date_start is None, f"募集期間を開催日にした: {got.date_start}"
    assert got.deadline == date(2026, 8, 28)


def test_annotation_date_is_not_the_deadline():
    """役所が付け足す「（◯月◯日追記）」は締切の一部に数えない。

    大田市「農業体験プログラム」の実例（2026-08-07 に発見）:
      募集期間：８月２６日まで！（７月３０日追記）
    PERIOD_HEADS は「終わり」を締切に採る作りのため、あとから書き足された
    注記の日付（追記日＝7/30）を拾い、本当の締切（8/26）を取りこぼしていた。
    """
    html = ("<p>募集期間：８月２６日まで！（７月３０日追記） "
            "（面談や面接の状況により募集を早期に締め切り、中止する可能性があります）</p>")
    got = extract_dates(html, ref=date(2026, 7, 30))
    assert got.deadline == date(2026, 8, 26), f"注記の日付を締切にした: {got.deadline}"


def test_annotation_after_a_shikaku_mark_is_also_excluded():
    """「※◯月◯日更新」も同じ言い回しとして注記から外す。"""
    html = "<p>開催期間：7月1日～7月31日 ※8月5日更新</p>"
    got = extract_dates(html, ref=date(2026, 6, 20))
    assert got.date_end == date(2026, 7, 31), f"注記の日付を期間の終わりにした: {got.date_end}"


def test_deadline_note_is_hidden_when_it_equals_the_period_end():
    """期間の終わりと締切が同じ日なら、締切の注記を二重に出さない。"""
    from collector.publish import _deadline_note
    ev = _ev(date_start=date(2026, 8, 1), date_end=date(2026, 12, 15))
    ev.kind, ev.deadline = "催し", date(2026, 12, 15)
    assert _deadline_note(ev, date(2026, 7, 28)) == "", "締切が二重に出ている"
    ev.deadline = date(2026, 8, 20)          # 別の日なら出す
    assert "8/20" in _deadline_note(ev, date(2026, 7, 28))


def test_oubo_kijitsu_is_a_deadline_not_an_event_date():
    """「応募期日」は締切。「期限」の言い換えで、大田市「だれでも作品展」の実例。

    HELD_HEADS には裸の「期日」があるが、`_marked_sections` は見出し語との
    完全一致でしか節を認めないので、「応募期日」はそちらには当たらない
    （当たるなら date_start に化けてしまう）。
    """
    html = "<p>〇応募期日 令和8年10月3日(土）（フェスタ当日10：00）まで</p>"
    got = extract_dates(html, ref=date(2026, 7, 20))
    assert got.deadline == date(2026, 10, 3), f"締切が取れていない: {got.deadline}"
    assert got.date_start is None, f"締切を開催日にした: {got.date_start}"


def test_deadline_is_told_by_the_note_not_by_a_tag():
    """締切は注記で具体的に伝える。タグでは伝えない（「締切あり」は廃止した）。

    かつて `_card()` は会期末と同じ日の「締切あり」タグだけを隠していたが、
    タグ自体を廃止したので抑制も消した。**隠していたのは誤爆の半分だけ**で、
    `deadline` が取れなかった側（今井美術館の個展）は素通りしていた。
    """
    from collector.publish import _card
    ev = _ev(date_start=date(2026, 7, 4), date_end=date(2026, 8, 30))
    ev.kind, ev.deadline, ev.tags = "催し", date(2026, 8, 1), ["要申込"]
    card = _card(ev, date(2026, 7, 30))
    assert "申込締切 8/1" in card, "締切は注記で具体的に出す"
    assert "要申込" in card, "申込が要ることは要申込タグが伝える"
    # 分類器が付けなくなったので、カードにも出ない
    assert "締切あり" not in card


def test_empty_category_does_not_leave_a_dot():
    """カテゴリが空のとき中黒を出さない（「大田市 ・掲載 …」と浮いていた）。"""
    from collector.publish import _card
    ev = _ev(date_start=date(2026, 8, 29))
    ev.city, ev.category, ev.published_at = "大田市", None, date(2026, 7, 22)
    html = _card(ev, date(2026, 7, 30))
    assert ">・掲載" not in html, "中黒が浮いている"
    assert "掲載 2026/07/22" in html
    ev.category = "学び・講座"                 # あるときは従来どおり
    assert "学び・講座・掲載 2026/07/22" in _card(ev, date(2026, 7, 30))


def _ev(**kw):
    base = dict(title="t", prefecture="島根県", date_start=None, date_end=None,
                url="https://example.invalid/x", source="hamanavi")
    base.update(kw)
    return Event(**base)


def test_title_date_is_not_overwritten_by_the_body():
    """タイトル由来の開催日は本文抽出に譲らない。

    タイトルの日付は書いた人が記事の主題として選んだもの。本文には関連する
    日付が何個も混ざる（Go-Conは1ページに7個）。設計判断10と同じ理屈。
    """
    ev = _ev(date_start=date(2026, 8, 22))
    ev.date_source = TITLE_SOURCE
    body = extract_dates(HAMADA_YOGEI, ref=date(2026, 6, 19))
    assert body.date_start == date(2026, 12, 13), "前提が変わっている"
    apply_extracted(ev, body)
    assert ev.date_start == date(2026, 8, 22), f"タイトルの日付が消えた: {ev.date_start}"
    assert ev.date_source == TITLE_SOURCE
    assert ev.deadline == date(2026, 7, 31), "締切は本文から取ってよい"


def test_body_date_is_used_when_the_title_had_none():
    """タイトルに日付が無ければ、従来どおり本文から取る。"""
    ev = _ev()
    apply_extracted(ev, extract_dates(HAMADA_YOGEI, ref=date(2026, 6, 19)))
    assert ev.date_start == date(2026, 12, 13)
    assert ev.date_source == "本文「…時〜/開催」"


def test_no_date_returns_nothing():
    got = extract_dates(NO_DATE, ref=date(2026, 7, 10))
    assert got.date_start is None and got.deadline is None


# ginzan-wm.jp 夏休みイベント第2弾の実ページ。終わりの「8月31（金）」は
# **日が抜けていて**日付として読めない。そのため同じ節の最後の日付である
# 注記の「8月17日」が終わりに採られ、公開画面に「8月18日（火）〜8月17日」と出た。
GINZAN_REVERSED_PERIOD = """
<div id="main_content">
  <h3><span style="font-family: arial;">■ 開催期間</span></h3>
  <ul><li><p><span style="font-family: arial;">2026年8月18日（火）～ 8月31（金）
    ※8月10日～8月17日の期間中は開催いたしませんのでご注意ください。</span></p></li></ul>
  <h3><span>■ イベント詳細</span></h3>
  <ul><li><p>受付時間 ：09:00 ～ 15:00　料金 ：1個 1,500円</p></li></ul>
</div>
"""


# 同じページ（ginzan-wm.jp 夏休みイベント第1弾）の2つの書き方。
# 人手の本文は第1弾・第2弾・注記を1つの節にまとめて書くので、節の最後の日付
# （注記の8月17日）を終わりに採ると8日ずれる。テンプレートが出す period_box は崩れない。
GINZAN_DECLARED_PERIOD = """
<div id="main_content">
  <div class="period_box"> <span>イベント期間</span>2026年07月18日(土) ～ 08月09日(日) </div>
  <h3><span style="font-family: arial;">■ 開催期間</span></h3>
  <ul>
    <li><p><span>2026年7月18日（土）～ 8月9日（日）第1弾</span></p></li>
    <li><p><span>2026年8月18日（火）～ 8月31日（月）第2弾<br/>
      ※8月10日～8月17日の期間中は開催いたしませんのでご注意ください。</span></p></li>
  </ul>
</div>
"""

# 江津市観光協会。<time datetime> は**記事の掲載日**であって催しの期間ではない。
# これを構造化された期間として読むと、7件すべての開催日が掲載日に化ける。
GOTSU_KANKO_POST_TIME = """
<div>
  <h1 class="c-postTitle">キッズフェス in GOTSU（2026.7.18開催）</h1>
  <time datetime="2026-07-08" class="c-postTitle__date u-thin">2026 7/08</time>
  <p>【日　時】2026年7月18日（土）10:00～15:00</p>
</div>
"""


# 大田市「第４４回「天領さん」」の実ページ。見出しタグも【】も使わず、
# <p> の中に「〇日　時」と記号つきの平文ラベルで書いている。
# 層1に届かず、大田市最大の夏祭りが「日程は詳細ページで」のまま公開された。
ODA_TENRYO = """
<div id="main_content">
  <p>第４４回「天領さん」は以下のとおり開催されます</p>
  <p>大田会場「大田会場チラシ」をダウンロードする（JPG：679kB）</p>
  <p>〇日　時　　2026年８月１日（土）　１３：００～２１：００<br>
     〇場　所　　大田市民会館駐車場<br>
     〇内　容　　１３：００　ウォーターサバゲー、屋台村</p>
  <p>久手会場（港まつり）</p>
  <p>〇日　時　　2026年８月４日（火）　１７：３０～２１：３０<br>
     〇場　所　　久手港周辺</p>
  <p>大森会場</p>
  <p>〇日　時　　2026年８月３０日（日）　１０：００～１５：００<br>
     〇場　所　　石見銀山世界遺産センター</p>
</div>
"""

# 浜田市「お魚料理教室（受講者募集）」の実ページ。◆ラベルで書かれている。
# 8月21日は**申込締切**であって開催日ではない（開催日は9月16日）。
# 以前ここで「午後５時１５分まで」を開催日として拾い、自動公開する事故を起こした。
HAMADA_SAKANA = """
<div>
  <p>◆日にち：2026年９月１６日（水）</p>
  <p>◆時間：１０：００～１３：００</p>
  <p>◆申込締切：８ 月２1 日（金） 午後５時１５分まで</p>
  <p>◆申込先・問合せ先：浜田市水産業振興協会</p>
</div>
"""


def test_marked_plain_label_is_read_as_a_section():
    """記号つきの平文ラベル「〇日　時」を見出しと同じに扱う。"""
    got = extract_dates(ODA_TENRYO, ref=date(2026, 6, 17), today=date(2026, 6, 17))
    assert got.date_start == date(2026, 8, 1), got.date_start
    assert "日時" in got.date_source, got.date_source


def test_repeated_labels_take_the_next_future_date():
    """同じラベルの節が複数あるなら、今日以降でいちばん早い日を採る。

    天領さんは3会場を「〇日 時」で3つ並べる（大田8/1・久手8/4・大森8/30）。
    先頭だけを採ると、8/2 には 8/1 が過去になって「終わった催し」に畳まれ、
    まだ残っている久手8/4・大森8/30 ごと消える。
    """
    ref = date(2026, 6, 17)
    for today, want in ((date(2026, 7, 30), date(2026, 8, 1)),
                        (date(2026, 8, 1), date(2026, 8, 1)),
                        (date(2026, 8, 2), date(2026, 8, 4)),
                        (date(2026, 8, 5), date(2026, 8, 30)),
                        (date(2026, 8, 31), date(2026, 8, 30))):   # 全部過ぎたら最後の日
        got = extract_dates(ODA_TENRYO, ref=ref, today=today)
        assert got.date_start == want, f"{today} で {got.date_start}（期待 {want}）"
    got = extract_dates(ODA_TENRYO, ref=ref, today=date(2026, 7, 30))
    assert "ほか" in got.date_source, got.date_source


def test_other_dates_is_counted_and_shown():
    """別日程の数を数え、「ほか」と出す。**「全N回」とは別物。**

    救命講習の全6回は同じ催しの繰り返し。天領さんは1つの祭りが
    大田8/1・久手8/4・大森8/30 と会場を変えて開かれる。
    「全3回」と書くと同じものが3回あると誤解される。
    """
    from collector.publish import _when_html
    got = extract_dates(ODA_TENRYO, ref=date(2026, 6, 17), today=date(2026, 7, 30))
    assert got.other_dates == 2, got.other_dates
    assert got.session_count is None, "会場違いを回数にしている"
    ev = _ev(date_start=got.date_start)
    apply_extracted(ev, got)
    assert ev.other_dates == 2
    html = _when_html(ev, date(2026, 7, 30))
    assert "ほか" in html and "全" not in html, html


def test_sessions_win_over_other_dates():
    """回数と別日程が両方立ったら「全N回」を出す（回数のほうが具体的）。"""
    from collector.publish import _when_html
    ev = _ev(date_start=date(2026, 9, 12))
    ev.session_count, ev.other_dates = 6, 2
    html = _when_html(ev, date(2026, 7, 30))
    assert "（全6回）" in html and "ほか" not in html, html


def test_single_label_is_unchanged():
    """節が1つなら従来どおり（未来の日でなくてもその日を採る）。"""
    html = "<div><p>〇日　時　　2026年7月10日（金）　10：00～</p></div>"
    got = extract_dates(html, ref=date(2026, 6, 1), today=date(2026, 8, 1))
    assert got.date_start == date(2026, 7, 10), got.date_start
    assert "ほか" not in got.date_source, got.date_source


def test_period_sections_are_not_merged():
    """期間の節はこの経路に乗せない。注記の日付を拾ってしまうため。

    「■ 開催期間 …第1弾 …第2弾 ※8月10日～8月17日は開催しません」の節から
    最も早い未来の日を選ぶと、注記の 8/10 が開催日になる。
    """
    got = extract_dates(GINZAN_DECLARED_PERIOD, ref=date(2026, 6, 15),
                        today=date(2026, 7, 30))
    assert got.date_start == date(2026, 7, 18), got.date_start
    assert got.date_end == date(2026, 8, 9), got.date_end


def test_marked_label_requires_a_known_head():
    """記号だけでは節にしない。ラベル語を伴うときだけ（飾りを全部拾わない）。"""
    html = ("<div><p>〇内　容　１３：００　ウォーターサバゲー</p>"
            "<p>〇場　所　2026年8月1日の会場は市民会館</p></div>")
    got = extract_dates(html, ref=date(2026, 6, 17), today=date(2026, 6, 17))
    assert got.date_start is None, f"飾りを節にした: {got.date_source}"


def test_nakaguro_is_not_a_label_mark():
    """`・`（中黒）は記号に入れない。本文のあらゆる場所に出る。"""
    html = "<div><p>持ち物・日時のご案内は2026年8月1日に掲載します</p></div>"
    got = extract_dates(html, ref=date(2026, 6, 17), today=date(2026, 6, 17))
    assert got.date_start is None, f"中黒を節の印にした: {got.date_source}"


# 大田市「しまねふるさとフェア２０２７の出展者を募集します」の実ページ構造。
# 見出しタグは <h2>開催要項</h2> だけで、書き手が手で振った全角数字の番号付き
# 平文段落（<p>１．イベント名</p><p>…</p>）が続く。「開催日時」自体は既に
# 登録済みの見出し語だが、番号の記号（「１．」）が _MARK_RE に無く、
# 層1に届かず「日程は詳細ページで」のまま公開されていた（2026-08-08）。
ODA_FURUSATO_FAIR = """
<div class="contentBody">
  <h2>開催要項</h2>
  <p>１．イベント名</p>
  <p>しまねふるさとフェア２０２７</p>
  <p>２．主催</p>
  <p>広島地区観光・物産情報発信事業実行委員会</p>
  <p>３．開催日時</p>
  <p>2027年1月23日（土）10時～17時、1月24日（日）10時～16時30分</p>
  <p>４．会場</p>
  <p>ひろしまゲートパークプラザ（広島市中区基町5-25）（屋外のみ）</p>
  <h2>提出締め切り</h2>
  <p>特産品販売ブース・飲食ブース出展申込（事業者→市）：令和８年８月１８日（火）</p>
</div>
"""


def test_zenkaku_numbered_label_is_read_as_a_section():
    """全角数字＋「．」（「３．開催日時」）も記号つきラベルと同じに扱う。

    大田市「しまねふるさとフェア２０２７」の実例。「開催日時」は既に
    登録済みの見出し語で、番号の記号だけが _MARK_RE に無かった。
    """
    got = extract_dates(ODA_FURUSATO_FAIR, ref=date(2026, 6, 30), today=date(2026, 6, 30))
    assert got.date_start == date(2027, 1, 23), f"開始日が取れていない: {got.date_start}"
    assert got.deadline == date(2026, 8, 18), f"締切が違う: {got.deadline}"


def test_hankaku_numbered_label_is_not_a_mark():
    """半角の「1.」は記号に含めない。公開162件で測って効果0・本文の
    箇条書きに広く出るため危険度が高いと判断した（2026-08-08）。
    """
    html = "<div><p>1. 開催日時</p><p>2026年8月1日</p></div>"
    got = extract_dates(html, ref=date(2026, 6, 17), today=date(2026, 6, 17))
    assert got.date_start is None, f"半角の番号を節の印にした: {got.date_source}"


def test_deadline_label_does_not_become_the_held_date():
    """◆申込締切の日付を開催日にしない。

    層1で締切が取れると、層2で同じ日付が開催日の判定に落ちてきて
    「午後５時１５分まで」の「午後◯時」に当たっていた。
    """
    got = extract_dates(HAMADA_SAKANA, ref=date(2026, 7, 15), today=date(2026, 7, 15))
    assert got.deadline == date(2026, 8, 21), got.deadline
    assert got.date_start != date(2026, 8, 21), "締切が開催日になっている"


def test_hiragana_date_label_is_read():
    """`◆日にち：` を開催日のラベルとして読む（実ページで9/16が取れていなかった）。"""
    got = extract_dates(HAMADA_SAKANA, ref=date(2026, 7, 15), today=date(2026, 7, 15))
    assert got.date_start == date(2026, 9, 16), got.date_start


def test_jikan_is_not_a_held_head():
    """**「時間」をラベル語にしないこと。**

    HELD_HEADS は `any(k in name ...)` で部分一致するので、「時間」を足すと
    開庁時間・受付時間・開館時間・営業時間・相談時間に当たる。
    実ページ72件で測ったところ、足しても取れるようになるものは**0件**だった。
    利益ゼロで危険だけがある（`公募` `補助金` を入れなかったのと同じ判断）。
    """
    from collector.extract import HELD_HEADS
    assert "時間" not in HELD_HEADS
    # 「◆時間：１０：００～」があっても開催日は日にちのほうから取る
    got = extract_dates(HAMADA_SAKANA, ref=date(2026, 7, 15), today=date(2026, 7, 15))
    assert got.date_start == date(2026, 9, 16), got.date_start


def test_24h_clock_after_a_date_means_held():
    """「10月3日（土）11：00～15：00」の24時間表記を開催の手がかりにする。"""
    html = "<div><p>〇開催日：2026年10月3日（土）11：00～15：00</p></div>"
    got = extract_dates(html, ref=date(2026, 6, 23), today=date(2026, 6, 23))
    assert got.date_start == date(2026, 10, 3), got.date_start


def test_24h_clock_before_made_means_deadline():
    """「7月28日（火）17：00までに」は締切。開催日にしない。

    24時間表記を開催側だけに足すと、締切が開催日に化ける。
    両方に足したうえで、層2が締切を先に見ることで順序を守っている。
    """
    html = "<div><p>7月28日（火）17：00までに、石州和紙会館までお申し込みください。</p></div>"
    got = extract_dates(html, ref=date(2026, 7, 1), today=date(2026, 7, 1))
    assert got.deadline == date(2026, 7, 28), got.deadline
    assert got.date_start is None, f"締切を開催日にした: {got.date_start}"
    # 半角コロンでも同じ
    html2 = html.replace("17：00", "17:15")
    got2 = extract_dates(html2, ref=date(2026, 7, 1), today=date(2026, 7, 1))
    assert got2.deadline == date(2026, 7, 28) and got2.date_start is None


def test_declared_period_beats_the_body():
    """サイトが宣言している期間を、人手の本文より優先する。"""
    got = extract_dates(GINZAN_DECLARED_PERIOD, ref=date(2026, 6, 15),
                        today=date(2026, 6, 15))
    assert got.date_start == date(2026, 7, 18), got.date_start
    assert got.date_end == date(2026, 8, 9), f"注記の日付を終わりにしている: {got.date_end}"
    assert "構造化された期間欄" in got.date_source, got.date_source


def test_declaration_without_dates_falls_through():
    """日付の入っていない宣言（実例「イベント期間 (木)」）は見出しに任せる。"""
    html = ("<div><div class='period_box'><span>イベント期間</span>(木)</div>"
            "<h3>開催日</h3><p>2026年7月2日（木）</p></div>")
    got = extract_dates(html, ref=date(2026, 6, 12), today=date(2026, 6, 12))
    assert got.date_start == date(2026, 7, 2), got.date_start
    assert got.date_source == "見出し「開催日」", got.date_source


def test_post_time_element_is_not_a_period():
    """`<time datetime>` を期間として読まない。**掲載日が開催日に化ける。**

    江津市観光協会は記事の掲載日を `<time datetime="2026-07-08"
    class="c-postTitle__date">` で持っている。構造化されていることと、
    それが催しの期間を指していることは別。
    """
    got = extract_dates(GOTSU_KANKO_POST_TIME, ref=date(2026, 7, 8),
                        today=date(2026, 7, 8))
    assert got.date_start == date(2026, 7, 18), f"掲載日を拾った: {got.date_start}"


def test_reversed_period_drops_the_end():
    """期間が逆転していたら終わりを捨てて単日にする（出口での検証）。"""
    got = extract_dates(GINZAN_REVERSED_PERIOD, ref=date(2026, 6, 15),
                        today=date(2026, 6, 15))
    assert got.date_start == date(2026, 8, 18), got.date_start
    assert got.date_end == date(2026, 8, 17), "前提が変わっている（注記を拾わなくなった）"
    ev = _ev()
    apply_extracted(ev, got)
    assert ev.date_start == date(2026, 8, 18), ev.date_start
    assert ev.date_end is None, f"逆転した終わりが残っている: {ev.date_end}"


def test_same_day_period_is_kept():
    """始まりと終わりが同じ日は捨てない（1日だけの催し）。"""
    ev = _ev()
    got = Extracted(date_start=date(2026, 8, 1), date_end=date(2026, 8, 1),
                    date_source="見出し「開催期間」")
    apply_extracted(ev, got)
    assert ev.date_end == date(2026, 8, 1), "同日を捨ててしまった"


def test_normal_period_is_untouched():
    """正常な期間は影響を受けない（スタンプラリー 8/1〜12/15）。"""
    ev = _ev()
    apply_extracted(ev, extract_dates(HAMANAVI_STAMP, ref=date(2026, 7, 21),
                                      today=date(2026, 7, 21)))
    assert ev.date_start == date(2026, 8, 1)
    assert ev.date_end == date(2026, 12, 15), ev.date_end


def test_reversed_period_is_dropped_even_without_extraction():
    """すでに持っている値が逆転していても捨てる（保存済みデータの検証）。"""
    ev = _ev(date_start=date(2026, 8, 18), date_end=date(2026, 8, 17))
    assert drop_reversed_period(ev) is True
    assert ev.date_end is None
    assert drop_reversed_period(ev) is False, "2度目は何もしない"


def test_source_is_recorded():
    """どこから取ったかが必ず残る（人が承認画面で誤りに気づけるように）。"""
    got = extract_dates(GOTSU_GOCON, ref=date(2026, 5, 18))
    assert got.deadline_source, "根拠が記録されていない"


# --- 期間の終わりで月が省かれる形（2026-08 追加）----------------------------
# 浜田市世界こども美術館の企画展はこう書く。実ページ3件で確認:
#   ブルーインパルス写真展   2026年7月1日（水）～29日（水）
#   浜田のチカラ展           2026年6月6日（土）～28日（日）
#   陶芸作品展示会           2026年6月5日（金）～28日（日）
#
# **表示が粗くなるだけでは済まない。** 取り込みの終了判定
# （ReviewQueue.is_finished）が始まりの日だけで判断するので、
# 会期中の企画展が「始まった日に終わった」ことにされて取り込まれない。

_KIKAKU = ("<html><body><h3>【期間】</h3>"
           "<p>2026年7月1日（水）～29日（水） 9：30～17：00 ※月曜休館</p>"
           "</body></html>")


def test_period_end_without_month():
    got = extract_dates(_KIKAKU, ref=date(2026, 6, 4))
    assert got.date_start == date(2026, 7, 1), got.date_start
    assert got.date_end == date(2026, 7, 29), f"会期末が取れていない: {got.date_end}"


def test_time_range_is_not_a_date():
    """**`日` を必須にする。** 省くと「9：30～17：00」の 17 を日として拾う。"""
    got = extract_dates(
        "<html><body><h3>【日時】</h3><p>2026年8月3日（月） 9：30～17：00</p>"
        "</body></html>", ref=date(2026, 7, 1))
    assert got.date_start == date(2026, 8, 3)
    assert got.date_end is None, f"時刻を日付にしている: {got.date_end}"


def test_middle_dot_is_not_a_range():
    """「7月18日（土）・25日（土）」は2日開催であって期間ではない。"""
    from collector.extract import _find_dates
    got = _find_dates("2026年7月18日（土）・25日（土） 18：30～21：00", date(2026, 7, 6))
    assert [d for d, _ in got] == [date(2026, 7, 18)], got


def test_reversed_declaration_is_thrown_away_whole():
    """**宣言が逆さまなら、その宣言ごと捨てる。**

    大田市観光協会のクロスカントリー大会は、サイト側が年を打ち間違えていた:
      イベント期間 2026年07月14日(火) ～ 2025年10月04日(土)
    終わりだけ捨てると開催日が 7/14 になり、**過ぎた日付なので畳まれて消える。**
    本文には「〇 日 に ち 令和８年１０月４日（日）」と正しく書いてある。

    形式が正しくても中身が正しいとは限らない（設計判断14）。
    """
    html = ("<html><body>"
            "<div class='period_box'><span>イベント期間</span>"
            "<span>2026年07月14日(火) ～ 2025年10月04日(土)</span></div>"
            "<p>〇 日 に ち 令和８年１０月４日（日）</p>"
            "<p>〇 申込締切 令和８年８月２１日（金）</p>"
            "</body></html>")
    got = extract_dates(html, ref=date(2025, 6, 12))
    assert got.date_start == date(2026, 10, 4), f"{got.date_start} / {got.date_source}"
    assert got.deadline == date(2026, 8, 21), got.deadline
    assert "構造化" not in got.date_source, got.date_source


def test_sane_declaration_is_still_used():
    """逆さまでない宣言はこれまでどおり最優先（回帰よけ）。"""
    html = ("<html><body><div class='period_box'><span>イベント期間</span>"
            "<span>2026年07月18日(土) ～ 08月09日(日)</span></div></body></html>")
    got = extract_dates(html, ref=date(2026, 7, 1))
    assert got.date_start == date(2026, 7, 18)
    assert got.date_end == date(2026, 8, 9)
    assert "構造化" in got.date_source, got.date_source


# --- 記号の付かない「ラベル：値」（2026-08 / 邑南町公式）--------------------
# 邑南町公式は ■イベント概要 の下に平文で流し込む。
#   名称：はっしーマルシェ（久万林業まつり）
#   日時：令和8年10月17日（土曜日）18日（日曜日）
#   場所：久万公園（…）
# 記号にも【】にも見出しタグにも掛からないので、専用の受け皿が要る。

_OHNAN = ("<html><body><p>■イベント概要 "
          "名称：はっしーマルシェ（久万林業まつり） "
          "日時：令和8年10月17日（土曜日）18日（日曜日） "
          "場所：久万公園（愛媛県上浮穴郡久万高原町菅生2番耕地1644番地1）</p>"
          "<p>■申込締切 ・令和8年8月10日（月曜日）</p></body></html>")


def test_plain_colon_label():
    got = extract_dates(_OHNAN, ref=date(2026, 7, 27))
    assert got.date_start == date(2026, 10, 17), f"{got.date_start} / {got.date_source}"
    assert got.deadline == date(2026, 8, 10), got.deadline


def test_page_update_date_is_never_the_event_date():
    """**邑南町の全ページに「更新日：」がある。**

    ラベルの一致を緩めると、全ページの開催日がページ更新日に化ける。
    ここが落ちたら、その緩め方は間違っている。
    """
    html = ("<html><body><p>はっしーマルシェ出展者募集のお知らせ "
            "ページID：0009240 更新日：2026年7月27日更新 印刷ページ表示</p>"
            "<p>開庁時間：午前8時30分から午後5時15分まで</p></body></html>")
    got = extract_dates(html, ref=date(2026, 7, 27))
    assert got.date_start is None, f"更新日を開催日にした: {got.date_start}"
    assert got.deadline is None, f"開庁時間を締切にした: {got.deadline}"


def test_colon_label_needs_a_boundary():
    """文中の括弧書きは拾わない（実データ・邑南町 町政運営説明会）。

    「説明会アンケート入力フォーム（受付期間：7月14日～8月16日）」の
    アンケート期限が、催しの申込締切になっていた。
    """
    html = ("<html><body><p>説明会の資料を掲載します。"
            "説明会アンケート入力フォーム（受付期間：7月14日～8月16日）＜外部リンク＞"
            "</p></body></html>")
    got = extract_dates(html, ref=date(2026, 6, 17))
    assert got.deadline is None, f"文中の括弧書きを拾った: {got.deadline}"


def test_colon_label_tolerates_spacing():
    """「日 時：」のように字間を空ける書き方がある（記号ラベルと同じ事情）。"""
    html = "<html><body><p>ご案内 日 時：2026年9月5日（金） 会場：中央公民館</p></body></html>"
    got = extract_dates(html, ref=date(2026, 8, 1))
    assert got.date_start == date(2026, 9, 5), got.date_start


def test_related_and_prevnext_lists_are_removed():
    """他記事の一覧は本文から外す。**別の催しの日付が紛れ込むため。**

    大田市観光協会で踏んだ事故（関連記事の「〜まで」を拾い、全記事に同じ締切
    2026-08-30 が付いた）と同じ入れ物。津和野町観光協会は2種類持っている。
    """
    from collector.extract import _is_noise
    for v in ("related_post",                # 関連記事（`related` で既に落ちる）
              "previous_next_post_image",    # 前後の記事の送り
              "sub_events_area", "other_events", "footer"):
        assert _is_noise(v), v
    # **本文の入れ物を巻き込まないこと**（`-sidebar-on` で5件消しかけた前例）
    for v in ("post_image", "article", "entry_content", "-sidebar-on", "left_col"):
        assert not _is_noise(v), v


def test_range_tail_crossing_the_month():
    from collector.extract import _find_dates
    got = [d for d, _ in _find_dates("2026年1月28日（水）～3日（火）", date(2026, 1, 1))]
    assert got == [date(2026, 1, 28), date(2026, 2, 3)], got


def test_missing_hi_before_a_weekday_paren_is_still_a_date():
    """「10月12（日）」のように「日」が抜けても、直後が（曜日）なら日付として読む。

    邑南町観光協会「市木市」の実例。4-a。
    """
    html = "<p>開催 日時 10月12（日）10：00～15：00</p>"
    got = extract_dates(html, ref=date(2025, 10, 2))
    assert got.date_start == date(2025, 10, 12), f"取れていない: {got.date_start}"


def test_missing_hi_only_at_the_start_of_a_range():
    """「7月17（金）～8月31日（月）」— 始まりだけ「日」が抜けている実例。

    邑南町観光協会「おおなん夏得キャンペーン」。修正前は「日」が無い7/17を
    読み飛ばし、後ろの8/31日を開催日にしていた（開始と終わりが入れ替わる）。
    """
    html = ("<table><tr><th>開催日時</th>"
            "<td>2026年7月17（金）～8月31日（月）</td></tr></table>")
    got = extract_dates(html, ref=date(2026, 7, 1))
    assert got.date_start == date(2026, 7, 17), f"開始日が違う: {got.date_start}"


def test_weekday_paren_needs_a_single_weekday_character():
    """開き括弧の中身が曜日1文字でなければ、「日」の省略を認めない。

    素朴に開き括弧だけを条件にすると、日付と無関係な括弧書きまで拾う
    （例:「10月12（市木地区）」のような注記）。
    """
    from collector.extract import _find_dates
    got = _find_dates("10月12（市木地区）で開催", date(2025, 10, 2))
    assert got == [], f"曜日でない括弧まで日付にした: {got}"


if __name__ == "__main__":
    import traceback
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    ok = 0
    for fn in fns:
        try:
            fn(); print(f"PASS {fn.__name__}"); ok += 1
        except Exception:
            print(f"FAIL {fn.__name__}"); traceback.print_exc()
    print(f"\n{ok}/{len(fns)} passed")
    if ok == len(fns):
        g = extract_dates(GOTSU_GOCON, ref=date(2026, 5, 18))
        h = extract_dates(HAMADA_YOGEI, ref=date(2026, 6, 19))
        print(f"\n江津Go-Con : 締切={g.deadline}（{g.deadline_source}）")
        print(f"浜田余芸大会: 開催={h.date_start}（{h.date_source}） "
              f"締切={h.deadline}（{h.deadline_source}）")
    sys.exit(0 if ok == len(fns) else 1)


_TSUWANO_LIGHTING = """
<p>殿町通りは11月21日（土）から、津和野駅は12月19日（土）から点灯スタートです。</p>
<p><strong>【殿町通り】</strong><br>
<strong>2026年11月21日(土) ～ 2027年2月28日(日)　18:00～22:00点灯</strong></p>
<p><strong>【津和野駅】</strong><br>
<strong>2026年12月19日(土) ～ 2027年2月28日(日)　18:00～22:00点灯</strong><br>
<strong>※初日の12月19日は点灯式を実施いたします。</strong></p>
<p><strong>【年越し点灯】</strong><br>
<strong>両会場ともに　2026年12月31日(木)18:00 ～ 2027年1月1日(金)06:00　終夜点灯</strong></p>
"""


def test_tsuwano_venue_lighting_using_the_common_end():
    got = extract_dates(_TSUWANO_LIGHTING, ref=date(2026, 11, 6), today=date(2026, 12, 5))
    assert (got.date_start, got.date_end) == (date(2026, 11, 21), date(2027, 2, 28))
    assert got.date_source == "本文「会場別の点灯期間」"
    assert got.session_count is None
    assert got.other_dates == 0


def test_lighting_on_two_discrete_nights_does_not_create_a_range():
    html = """
    <p>【第1回】2026年12月5日(土)　18:00～22:00点灯</p>
    <p>【第2回】2026年12月19日(土)　18:00～22:00点灯</p>
    """
    got = extract_dates(html, ref=date(2026, 11, 6), today=date(2026, 12, 5))
    assert got.date_start == date(2026, 12, 5)
    assert got.date_end is None


def test_separate_lighting_ranges_do_not_become_one_period():
    html = """
    <p>【会場A】2026年12月5日(土) ～ 2026年12月6日(日)　18:00～22:00点灯</p>
    <p>【会場B】2026年12月19日(土) ～ 2026年12月20日(日)　18:00～22:00点灯</p>
    """
    got = extract_dates(html, ref=date(2026, 11, 6), today=date(2026, 12, 5))
    assert got.date_end is None
