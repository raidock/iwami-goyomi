"""詳細ページから開催日・申込締切を抜き出す。

実ページを読んで分かったこと（2026-07）:

1. 1ページに日付が7個あることがある（江津 Go-Con2026: 掲載日/提出期限/公募期間/
   結果通知/勉強会×3/最終審査会）。本文を正規表現でなめると必ず間違える。

2. 市によって書き方が違う。
   - 江津: 「#### 提出期限」→「8月3日（月曜日）」と見出しで区切られている
   - 浜田: 「12月13日（日） 午後1時～ … 7月31日（金）までに」と流し込み

   そこで2層構えにする。
     層1 見出しベース  … 見出しの語が日付の意味を教えてくれる（高精度）
     層2 文脈語ベース  … 「までに」「必着」「午後1時～」などの手がかり（流し込み用）

3. どこから取った日付かを必ず記録する。人が承認画面で見て誤りに気づけるようにする
   （根拠の見えない日付は、公開物では載せないほうがまし）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

from bs4 import BeautifulSoup

from .models import _to_date, today_jst, wareki_to_seireki

# ---------------------------------------------------------------- 見出しの語
DEADLINE_HEADS = [
    "提出期限", "応募期限", "申込期限", "申し込み期限", "申込締切", "応募締切",
    "締切", "締め切り", "受付期限", "募集期限", "エントリー期限",
    # 大田市「だれでも作品展」〇応募期日 令和8年10月3日(土）。「期限」の言い換え。
    # 公開165件で測って、当たったのはこの1件のみ・既存の締切への誤爆は0件
    # （2026-08-07）。マークつき平文（`_marked_sections`）は完全一致でしか
    # 見出しを認めないので、HELD_HEADS の裸の「期日」には元から当たらない。
    "応募期日",
]
PERIOD_HEADS = [                      # 期間の見出しは「終わり」が締切
    "公募期間", "募集期間", "申込期間", "申し込み期間", "受付期間", "応募期間",
    "エントリー期間",
]
HELD_HEADS = [
    "日時", "開催日", "開催日時", "開催期間", "とき", "期日", "開催場所と日時",
    # 実サイトで見つけた言い回し（2026-07）
    "開催月日",      # 浜田市 一斉相談会【開催月日】。「開催日」には部分一致しない
    "開催月日時",
    "実施日",        # 浜田市 危険物取扱者保安講習「対面講習の実施日・会場」
    "実施日時",
    "会期",          # 浜田市 世界こども美術館「会期 7月4日～9月27日」
    # 浜田市 お魚料理教室「◆日にち：令和８年９月１６日（水）」
    "日にち",
    # 邑南町観光協会「開催時期 2026年8月5日（水）～8月9日（日）」。
    # **SELF_PERIOD_HEADS にも入れること**（期間なので終わりの日が要る）。
    # 実ページ82件で測って、公開中72件への誤爆は0件
    "開催時期",
    # **「時間」は入れないこと。** 実ページ72件で測ったところ、
    # 足しても取れるようになるものは**0件**なのに、
    # 開庁時間 31ページ / 受付時間 6 / 開館時間 4 / 営業時間 2 / 相談時間 1
    # に部分一致する（HELD_HEADS は `any(k in name ...)` で部分一致するため）。
    # 利益ゼロで危険だけがある。
]
# 「◯◯期間」のうち、催しがその期間ずっと続くことを示す語。
# 「公募期間」「募集期間」は応募の受付窓であって開催期間ではない
# （江津 Go-Con の公募期間 5/18〜8/3 を開催日にしてはいけない）
PERIOD_EVENT_WORDS = ["実施", "開催"]
# それ自体が「催しが続く期間」を意味する見出し。「期間」の語を含まない。
# （かつて会期を PERIOD_EVENT_WORDS に入れていたが、あちらは「期間」を含む
#   見出しにしか効かないため一度も一致しない死にコードだった）
# 「開催時期」も同じ性質。邑南町観光協会が「2026年8月5日（水）～8月9日（日）」を
# この見出しで書く。**ここに入れないと終わりの日を落とす。**
# 「夏休みトロッコ 7/4～8/30」が 7/4 だけになり、翌日から過去扱いで消える
# （設計判断4「期間ものは終わりの日で見る」）
SELF_PERIOD_HEADS = ["会期", "開催時期"]
# 記号つきの平文ラベル（`_marked_sections`）で「これはラベルだ」と認める語。
# 既知のラベル語に限る。ここを緩めると箇条書きの飾りを節にしてしまう。
_ALL_HEADS = frozenset(HELD_HEADS + DEADLINE_HEADS + PERIOD_HEADS)

# ---------------------------------------------------------------- 日付の形
# 「8月3日（月曜日）」「12月13日（日）」「2026年8月3日」いずれも拾う。
# 「日」が抜けて「10月12（日）」と書かれることもある（邑南町観光協会で実例）。
# 「月DD」の直後が「（曜日）」なら、「日」が無くても日付として読む。
# **曜日1文字に絞ること。** 素朴な開き括弧だけを条件にすると、日付と無関係な
# 括弧書きまで拾う危険がある（実データでは踏んでいないが、絞める理由がある）。
# 公開162件で測って、この形は3件（うち1件は構造化された期間欄が別に勝つので
# 無変化）。誤爆0件・「8月2（土）3（日）」のような並びも見当たらなかった
# （2026-08-07）。
_DATE = re.compile(
    r"(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*"
    r"(?:日|(?=[（(][月火水木金土日][）)]))")
_DATE_SLASH = re.compile(r"(?:(\d{4})\s*/\s*)?(\d{1,2})\s*/\s*(\d{1,2})")

# はまナビなどが使う【日時】【場所】形式のラベル。見出しタグではないので別で拾う
_BRACKET_LABEL = re.compile(r"[【〔\[]\s*([^】〕\]]{1,12})\s*[】〕\]]")

# 役所のページでよく使う「あとから書き足した」注記。
#   募集期間：８月２６日まで！（７月３０日追記）
# 「（◯月◯日追記）」「※◯月◯日更新」の日付は、その節が書かれた時期の注記であって
# 期間の一部ではない。PERIOD_HEADS が「終わり」として dates[-1] を採る作りのため、
# ここを混ぜると本当の終わり（8/26）ではなく注記の日付（7/30）を締切にしてしまう
# （大田市「農業体験プログラム」で実際に発生。measurements/2026-08-07-28-undated-events.md）。
# 実ページ165件で測って、この形が出たのはこの1件だけだった。
_ANNOTATION_WORDS = ("追記", "更新", "修正", "訂正", "加筆")
_ANNOTATION_SPAN = re.compile(
    r"[（(]\s*\d{1,2}\s*月\s*\d{1,2}\s*日\s*(?:" + "|".join(_ANNOTATION_WORDS) + r")\s*[）)]"
    r"|※\s*\d{1,2}\s*月\s*\d{1,2}\s*日\s*(?:" + "|".join(_ANNOTATION_WORDS) + r")")

# 流し込み文中の手がかり。日付の「後ろ」に来る語
# 時刻は「午後5時」だけでなく「午後５時１５分まで」と分まで書かれることがある。
# 分を許していなかったため、浜田市お魚料理教室の申込締切
# 「８ 月２1 日（金） 午後５時１５分まで」が締切として拾えず、
# 代わりに下の _HELD_TAIL の「午後◯時」に当たって開催日にされていた。
#
# 24時間表記（13：00 / 13:00）も同じ形で書かれる。**両方に足す。**
# 締切側だけ足すと「17:15まで」が拾えず、開催側だけ足すと締切が開催日に化ける。
# 層2は日付ごとに締切を先に判定するので、両方にあれば順序で守れる。
_CLOCK = r"(?:正午|(?:午前|午後)?\s*\d{1,2}\s*時(?:\s*\d{1,2}\s*分)?|\d{1,2}\s*[:：]\s*\d{2})"
_DEADLINE_TAIL = re.compile(
    r"(?:（[^）]{0,6}）|\([^)]{0,6}\)|\s)*"
    + _CLOCK + r"?\s*"
    r"(?:まで|までに|必着|消印有効|締切|締め切り)")
# 日付の「後ろ」に開演時刻が来ていれば開催日
_HELD_TAIL = re.compile(
    r"(?:（[^）]{0,6}）|\([^)]{0,6}\)|\s)*"
    r"(?:(?:午前|午後)\s*\d{1,2}\s*時|\d{1,2}\s*[:：]\s*\d{2})|開演|開場|開催")


# タイトル（＋概要）から取った日付につける印。main.py の仕分けで立てる。
# これが立っているものは、詳細ページの本文抽出で上書きしない。
TITLE_SOURCE = "タイトル冒頭"


@dataclass
class Extracted:
    date_start: Optional[date] = None
    date_end: Optional[date] = None       # 切れ目なく続く期間の終わり
    deadline: Optional[date] = None
    date_source: str = ""        # どこから取ったか（承認画面に出す）
    deadline_source: str = ""
    session_count: Optional[int] = None   # 飛び石で複数回ある催しの回数
    other_dates: int = 0                  # 同じ催しの別日程の数（会場違いなど）


# 期間の終わりで**月が省かれる**書き方。「2026年7月1日（水）～29日（水）」。
# 美術館の企画展でよく使われる（浜田市世界こども美術館の実ページで確認）。
#
# これが読めないと期間の終わりが取れず、画面は「7月1日」とだけ出る。
# それだけなら表示の粗さで済むが、**取り込みの終了判定（ReviewQueue.is_finished）
# が始まりの日だけで判断してしまう。** 7/20〜8/20 の会期中の企画展が
# 「7/20で終わった」と見なされて取り込まれない。
#
# **`日` を必須にすること。** 省くと「9：30～17：00」の 17 を日として拾う。
# 曜日の括弧が挟まるので、そこだけ飛ばす。
#
# 先頭に `^` を書かないこと。`Pattern.match(text, pos)` は pos から当てるが、
# `^` は文字列の先頭だけを指すので、いつまでも一致しない（一度踏んだ）。
_RANGE_TAIL_DAY = re.compile(
    r"\s*(?:[（(][^）)]{0,6}[）)])?\s*[〜~～\-–—]\s*(\d{1,2})\s*日")


def _range_tail_day(text: str, pos: int, start: date) -> Optional[date]:
    """`start` の直後が「～29日」なら、その日を返す。

    月は書かれていないので `start` と同じ月とみなす。
    日が戻っていたら翌月（「1月28日～3日」は2月3日）。
    """
    m = _RANGE_TAIL_DAY.match(text, pos)
    if not m:
        return None
    day = int(m.group(1))
    year, month = start.year, start.month
    if day < start.day:                      # 月をまたいだ
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    try:
        return date(year, month, day)
    except ValueError:                       # 2月30日 のような書き間違い
        return None


def _find_dates(text: str, ref: Optional[date]) -> list[tuple[date, int]]:
    """テキスト中の日付を (日付, 出現位置) で返す。

    「（７月３０日追記）」のような後書きの注記日付は含めない。
    """
    annotated = [(m.start(), m.end()) for m in _ANNOTATION_SPAN.finditer(text)]
    out = []
    for m in _DATE.finditer(text):
        if any(a <= m.start() < b for a, b in annotated):
            continue
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        dt = date(int(y), mo, d) if y else _to_date(mo, d, ref)
        if dt:
            out.append((dt, m.end()))
            if end := _range_tail_day(text, m.end(), dt):
                out.append((end, m.end()))
    if not out:
        for m in _DATE_SLASH.finditer(text):
            y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
            if not 1 <= mo <= 12 or not 1 <= d <= 31:
                continue
            dt = date(int(y), mo, d) if y else _to_date(mo, d, ref)
            if dt:
                out.append((dt, m.end()))
    return out


def _column_dates(cells: list[str], ref: Optional[date]) -> list[date]:
    """表の1列を上から順に読み、各行の日付を返す。

    「第1回…第8回」のように行が時間順に並ぶので、年が書かれていない場合は
    **前の行より前に戻ったら翌年** と読む。掲載日を基準にする _to_date だけだと、
    掲載より前に終わった第1回（6月20日）を翌年と誤読する。
    年が明記されている行（和暦変換後の「2026年5月16日」など）はそれに従う。
    """
    base = ref.year if ref else today_jst().year
    out: list[date] = []
    prev: Optional[date] = None
    for cell in cells:
        m = _DATE.search(cell)
        if not m:
            continue
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        if y:
            year = int(y)
        elif prev is None:
            year = base
        else:
            year = prev.year + 1 if (mo, d) < (prev.month, prev.day) else prev.year
        try:
            dt = date(year, mo, d)
        except ValueError:
            continue
        # 先頭が掲載日より半年以上前になるのは、年の当てが外れている
        if prev is None and not y and ref and (ref - dt).days > 180:
            dt = date(year + 1, mo, d)
        out.append(dt)
        prev = dt
    return out


def _table_columns(soup: BeautifulSoup) -> list[tuple[str, list[str]]]:
    """見出しが横一列に並ぶ表を、(列見出し, その列の全セル) に分解する。

    _sections() は見出しの next_siblings を見るため、横組みの表では
    「講習日時」の隣にある同じ見出し行のセル（会場・定員…）しか拾えず、
    データ行に一度も届かない。浜田市は見出しセルが th ですらなく td のことも
    あるので、表そのものを列で読み直す。

    縦組み（<tr><th>日時</th><td>…</td></tr>）は既存の見出し経路が正しく扱うので、
    列が3つ以上あり、かつ見出し行に日付が無い表だけを対象にする。
    """
    out = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        head = rows[0].find_all(["th", "td"])
        if len(head) < 3:
            continue
        labels = [wareki_to_seireki(c.get_text(" ", strip=True)) for c in head]
        if any(_DATE.search(l) for l in labels):
            continue                      # 見出し行に日付がある＝縦組み
        body = [r.find_all(["th", "td"]) for r in rows[1:]]
        for j, label in enumerate(labels):
            if not label or len(label) > 24:
                continue
            col = [wareki_to_seireki(cells[j].get_text(" ", strip=True))
                   for cells in body if j < len(cells)]
            if col:
                out.append((label, col))
    return out


# class/id がこれらで始まる語を含む要素は、記事本文ではなくページの枠。
#
# 浜田市はフッターに「開庁時間 …12月29日～1月3日は閉庁」があり、32ページ中
# 14ページで「日付を含む見出し節」として拾われていた。いまは見出し語に当たらない
# ので無害だが、HELD_HEADS に「期間」のような短い語を足した瞬間に誤爆する。
#
# **header は入れない。** 江津市の main_header には記事タイトルそのものが入る。
# タイトルに開催日を書く情報源があり（はまナビ「8月22日（土）有福温泉…」）、
# 節の見出しを指す名前（main-header / section-header）も一般的。
# 実測でも header を除いて取れる日付は増えなかったので、危険なだけで益がない。
#
# **`sidebar` は入れてはいけない。** 実データ49ページで測ったとき、これだけが
# 公開中5件の開催日を消した（キッズフェス in GOTSU / 2026 江の川祭 ほか）。
# 江津市観光協会は記事本文を包む div に状態クラス `-sidebar-on` を付けている。
# 枠の名前と、枠の有無を示す名前は違う。`tests/test_extract.py` で固定している。
# 同じ理由で widget / recommend / breadcrumb / pickup も入れていない
# （損失は0だったが、直す実害も無かった。消せる範囲を広げるだけ損）。
#
# **`related` は未検証。** 実データ49ページで一度も踏まれていない（0件）。
# 関連記事一覧の名前として最も一般的なので入れているが、安全性は測れていない。
# 「測って安全と確認済み」ではないので、疑わしくなったら外してよい。
_NOISE_PARTS = ("footer", "copyright", "nav", "gnav", "related")
# 区切りをまたぐ名前は、区切りを取り払った全体の先頭で見る。
#
# 大田市観光協会（ginzan-wm.jp）は記事の下に「ほかの催し」の一覧を
# `div#sub_events_area` で置いている。中身は他の記事の見出しなので、
# そこの「【7月4日～8月30日まで】…」を拾って**全記事に同じ締切 2026-08-30**が
# 付いていた。関連記事一覧は本文ではないので、日付を見る前に落とす。
#
# 語に割ると sub / events / area で、どれも本文側にある普通の語だから
# 単語では拾えない（「events」を除去語にしたら催しの本文が消える）。
# かといって sub_events_area と名指しすると、このサイトのこのIDにしか効かない。
#
# subevents は実データで踏んで直った（偽締切3件が消え、本物の締切は残った）。
# **otherevents は未検証。** 49ページで一度も踏まれていない（0件）。
# 関連記事一覧の名前として一般的なので入れているが、安全性は測れていない。
_NOISE_JOINED = ("subevents", "otherevents",
                 # 「前後の記事」の送り（津和野町観光協会 `previous_next_post_image`）。
                 # **いまは実害0件**（公開中37ページで足しても差が出ない）。
                 # ただし中身は他記事のタイトルで、「6/2〜7/31 鷺舞企画展」のような
                 # **別の催しの日付**が並ぶ。大田市で踏んだ事故（関連記事の「〜まで」を
                 # 拾って全記事に同じ締切が付いた）と同じ入れ物なので、先に塞いでおく。
                 # `related_post`（関連記事）のほうは `_NOISE_PARTS` の `related` で
                 # 既に落ちている
                 "previousnextpost")
_NOISE_SPLIT = re.compile(r"[-_\s]+")


def _is_noise(value: str) -> bool:
    """class/id の値1つが「記事本文ではない枠」を指しているか。"""
    v = str(value).lower()
    # 区切りで分けた語の**先頭一致**。単純な部分一致だと「innovation」が nav に
    # 当たってしまい、逆に完全一致だと「navi」「navbar」「gnav」が漏れる
    if any(p.startswith(w) for p in _NOISE_SPLIT.split(v) for w in _NOISE_PARTS):
        return True
    # 区切りを取り払った全体の先頭一致（sub_events_area / subEventsArea / sub-events）
    return _NOISE_SPLIT.sub("", v).startswith(_NOISE_JOINED)


def _strip_chrome(soup: BeautifulSoup) -> None:
    """記事本文ではない枠（フッター・ナビ・著作権表示・関連記事一覧）を落とす。"""
    for el in soup.find_all(True):
        if el.decomposed or el.attrs is None:
            continue                       # 親ごと消えた要素は飛ばす
        vals = []
        cls = el.get("class")
        vals += cls if isinstance(cls, list) else ([cls] if cls else [])
        if el.get("id"):
            vals.append(el.get("id"))
        if any(_is_noise(v) for v in vals):
            el.decompose()


# サイトが機械可読な形で宣言している期間。class に period を含む要素で見る。
# 実ページ235件で当たったのは ginzan-wm.jp の `period_box` だけだった。
#
# **`<time datetime="...">` は使わない。** 江津市観光協会は記事の掲載日を
# `<time datetime="2026-07-08" class="c-postTitle__date">` で持っており、
# これを期間として読むと7件すべての開催日が掲載日に化ける
# （キッズフェス in GOTSU が 7/18 → 7/8 になる）。構造化されていることと、
# それが催しの期間を指していることは別。
_PERIOD_BOX = re.compile(r"period", re.I)


def _structured_period(soup: BeautifulSoup,
                       ref: Optional[date]) -> tuple[list[date], str]:
    """宣言された期間を (日付の並び, ラベル) で返す。無ければ空。

    ginzan-wm.jp は
      `<div class="period_box"><span>イベント期間</span>
        2026年07月18日(土) ～ 08月09日(日)</div>`
    を持つ。**人手で書かれた本文より信頼できる。** 本文側は
    「8月31（金）」のように日が落ちたり、第1弾・第2弾・注記を1つの節に
    まとめて書いたりするが、宣言はテンプレートが出すので崩れない。

    日付が入っていない宣言もある（「イベント期間 (木)」だけの実例が1件）。
    その場合は空を返し、既存の見出しベース・文脈語ベースに任せる。
    """
    for el in soup.find_all(attrs={"class": _PERIOD_BOX}):
        label = el.get_text(" ", strip=True)
        dates = [d for d, _ in _find_dates(wareki_to_seireki(label), ref)]
        if dates:
            return dates, label
    return [], ""


_LABEL_WS = re.compile(r"[\s　]+")


def _norm_label(label: str) -> str:
    """見出しの中の空白を取り除いて比べる。

    江津市観光協会は【日　時】のように全角空白で字間を空ける。
    そのままでは「日時」に一致せず、開催日を1件も取れなかった。
    比較にはこれを使い、date_source に出す文字は元のまま残す。
    """
    return _LABEL_WS.sub("", label)


def _is_event_period(label: str) -> bool:
    """催しがその期間ずっと続くことを示す見出しか。

    「実施・応募期間」は実施＝催しが8/1から12/15まで続くという意味なので、
    始まりが開催日、終わりが date_end。
    「公募期間」「募集期間」「申込期間」は応募の受付窓であって開催期間ではない。

    修飾語のない裸の「期間」も開催期間として扱う。実ページ32件で「期間」を
    含む見出しを数えたところ、応募の窓・雇用期間はすべて修飾語付き
    （公募期間／募集期間／実施・応募期間／雇用形態・期間）で、裸の「期間」は
    催しの開催期間だけだった（はまナビ 海開き 7/18〜8/23）。
    「期間」を HELD_HEADS に入れると「募集期間」にも部分一致してしまうため、
    ここで語全体が「期間」のときだけを見る。
    """
    if label == "期間" or any(k in label for k in SELF_PERIOD_HEADS):
        return True
    return "期間" in label and any(w in label for w in PERIOD_EVENT_WORDS)


# 記号つきの平文ラベル。「〇日 時　令和８年８月１日（土）」の形。
# 大田市最大の祭り「天領さん」は、見出しタグも【】も使わず、<p>の中に
# この形で書いていた（層1に届かず、日程が取れないまま公開された）。
#
# **記号の直後が既知のラベル語のときだけ**節として扱う。記号だけを手がかりに
# すると箇条書きの飾りを全部拾う。`・`（中黒）は本文のあらゆる場所に出るので入れない。
#
# 全角数字＋「．」（「１．開催日時」）も同じ扱いに含める。大田市「しまねふるさと
# フェア２０２７」が、書き手が手で振った番号付き平文段落でこの形を使っていた
# （「開催日時」自体は既に登録済みの見出し語で、番号の記号が拾えていなかった
# だけ）。公開162件で測って、当たったのはこの1件のみ・誤爆は0件
# （2026-08-08。measurements/2026-08-08-unstructured-headings.md）。
#
# **半角の「1.」は入れない。** 公開162件で測ったところ出現は3件のみで、
# いずれも本文の箇条書き（体験内容の種類）であり見出し語には一致しなかった。
# 効果が無いうえ、半角ピリオドは英数字の本文により広く出るので危険度が高い。
_MARK_RE = re.compile(r"(?:[〇◯○●◆◇■□▲△▼▽★☆]|[０-９]+．)")

# 記号の付かない「日時：…」を拾う（`_colon_sections`）。
# **長い語を先に並べる**（`開催日時` が `開催日` に食われないように）。
# 字間の空白は許す（「日 時：」と書くサイトがある）が、**ラベルの前には
# 区切りを要求する**（文中の括弧書きを拾わないため）。
_COLON_LABEL_RE = re.compile(
    r"(?:^|[\s　]|" + _MARK_RE.pattern + r")"
    r"(" + "|".join(r"\s*".join(re.escape(c) for c in h)
                    for h in sorted(_ALL_HEADS, key=len, reverse=True)) + r")"
    r"\s*[：:]")


def _match_head(chunk: str) -> Optional[tuple[str, int]]:
    """記号の直後がラベル語なら (ラベル語, 生の文字数) を返す。

    空白は無視して比べる。「日 時」「日　時」のように字間を空ける書き方が多い
    （江津市観光協会の【日　時】と同じ事情）。
    """
    seen = ""
    for i, ch in enumerate(chunk[:14]):
        if ch in " 　\t":
            continue
        seen += ch
        if seen in _ALL_HEADS:
            return seen, i + 1
    return None


def _marked_sections(text: str) -> list[tuple[str, str]]:
    """「〇日 時 …」「◆申込締切：…」の形から (ラベル, 中身) を取り出す。"""
    out, marks = [], list(_MARK_RE.finditer(text))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else min(len(text), m.end() + 160)
        chunk = text[m.end():end]
        if not (hit := _match_head(chunk)):
            continue
        label, used = hit
        out.append((label, chunk[used:].strip(" 　:：")[:160]))
    return out


def _colon_sections(text: str) -> list[tuple[str, str]]:
    """記号の付かない「日時：令和8年10月17日（土曜日）」から節を取り出す。

    邑南町公式はこの形で書く。`■イベント概要` の下に平文で流し込まれていて、
    記号（`_marked_sections`）にも【】（`_bracket_sections`）にも掛からない。

        ■イベント概要
        名称：はっしーマルシェ（久万林業まつり）
        日時：令和8年10月17日（土曜日）18日（日曜日）
        場所：久万公園（…）

    **既知のラベル語で終わるときだけ**節にする。ここを「含む」に緩めてはいけない。
    邑南町の全ページに `更新日：2026年7月27日`（ページの更新日）があるので、
    緩めると**全ページの開催日がページ更新日に化ける**。

    実データ（邑南町9ページ）で `ラベル：` は29種類あり、当たるのは `日時`
    `募集期間` だけだった。`更新日` `開庁時間` `ページID` `場所` `テーマ`
    `電話番号` は当たらない。

    **ラベルの前に区切りを要求する。** 空白か行頭か記号の直後だけを認める。
    要求しないと「説明会アンケート入力フォーム（**受付期間**：7月14日～8月16日）」
    のような**文中の括弧書き**を拾い、アンケートの期限が催しの締切になる（実測）。
    """
    out = []
    for m in _COLON_LABEL_RE.finditer(text):
        label = re.sub(r"\s+", "", m.group(1))
        out.append((label, text[m.end():m.end() + 160].strip()))
    return out


def _bracket_sections(text: str) -> list[tuple[str, str]]:
    """【日時】…【場所】… の形から (ラベル, 中身) を取り出す。"""
    out, marks = [], list(_BRACKET_LABEL.finditer(text))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else min(len(text), m.end() + 160)
        out.append((m.group(1), text[m.end():end].strip()[:160]))
    return out


# 通常点灯の行の先頭にある、年を明記した日付範囲と時刻範囲だけを読む。
# 1日だけの点灯式、離れた日程、年越しの臨時点灯を会期にしない。
_LIGHTING_DATE = r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日"
_LIGHTING_WEEKDAY = r"(?:\s*[（(][月火水木金土日][）)])?"
_LIGHTING_RANGE = re.compile(
    _LIGHTING_DATE + _LIGHTING_WEEKDAY + r"\s*[～〜]\s*"
    + _LIGHTING_DATE + _LIGHTING_WEEKDAY
    + r"\s*\d{1,2}[:：]\d{2}\s*[～〜]\s*\d{1,2}[:：]\d{2}\s*点灯"
)


def _venue_lighting_period(text: str) -> Optional[tuple[date, date]]:
    """複数会場にまたがり、終了日が共通の連続した点灯期間。"""
    windows = {}
    for label, body in _bracket_sections(text):
        match = _LIGHTING_RANGE.match(body)
        if not match:
            continue
        try:
            sy, sm, sd, ey, em, ed = map(int, match.groups())
            first, last = date(sy, sm, sd), date(ey, em, ed)
        except ValueError:
            return None
        if first >= last or label in windows:
            return None
        windows[label] = first, last
    if len(windows) < 2:
        return None
    starts, ends = zip(*windows.values())
    if len(set(ends)) != 1:
        return None
    return min(starts), ends[0]


def _sections(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """(見出し, その見出しに続く本文) の並びに分解する。"""
    heads = soup.find_all(["h2", "h3", "h4", "h5", "h6", "th", "dt", "strong", "b"])
    out = []
    for h in heads:
        label = h.get_text(" ", strip=True)
        if not label or len(label) > 24:
            continue
        # 見出しの直後にある文字列を集める
        chunks = []
        for sib in h.next_siblings:
            if getattr(sib, "name", None) in ("h2", "h3", "h4", "h5", "h6"):
                break
            txt = sib.get_text(" ", strip=True) if hasattr(sib, "get_text") else str(sib).strip()
            if txt:
                chunks.append(txt)
            if sum(len(c) for c in chunks) > 200:
                break
        # th/dt/strong は同じ行の隣を見る
        if not chunks and h.name in ("th", "dt", "strong", "b"):
            nxt = h.find_next(["td", "dd"]) if h.name in ("th", "dt") else h.next_sibling
            # 表のラベルを `<th>` ではなく `<td><strong>…</strong></td>` で書く
            # サイトがある（邑南町観光協会。同じ表の中で行ごとに th と td が混ざる）。
            # このとき値は**セルの外**の次の `<td>` にあるので、隣が空で、かつ
            # **セルの中にいるときだけ**そちらを見る。
            # `find_next` を無条件に使うと、本文中の `<strong>` が
            # ページ下部の無関係な表まで飛んで拾う。
            if nxt is None and h.name in ("strong", "b"):
                cell = h.find_parent(["td", "th"])
                if cell is not None:
                    nxt = cell.find_next(["td", "dd"])
            if nxt is not None:
                txt = nxt.get_text(" ", strip=True) if hasattr(nxt, "get_text") else str(nxt)
                if txt:
                    chunks.append(txt.strip())
        out.append((label, " ".join(chunks)[:200]))
    return out


def extract_dates(html: str, ref: Optional[date] = None,
                  today: Optional[date] = None) -> Extracted:
    """詳細ページのHTMLから開催日と締切を取り出す。

    ref には記事の掲載日を渡す（年の推定に使う）。
    today は「次回」の判定に使う。省略時は日本時間の今日（テストからは固定値を渡す）。
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    _strip_chrome(soup)
    got = Extracted()
    today = today or today_jst()

    # ---- 層0: 複数回が横組みの表で並ぶもの ------------------------------
    # 救命講習（年6回）やお魚料理教室（全8回）のように、飛び石の日程が
    # 表で並ぶ。期間ではないので date_end は使わず、次回と回数だけを持つ。
    for label, col in _table_columns(soup):
        if not any(k in _norm_label(label) for k in HELD_HEADS):
            continue
        dates = sorted(set(_column_dates(col, ref)))
        if not dates:
            continue
        future = [d for d in dates if d >= today]
        got.date_start = future[0] if future else dates[-1]
        if len(dates) > 1:
            got.session_count = len(dates)
            got.date_source = f"表「{label}」の列（全{len(dates)}回・次回）"
        else:
            got.date_source = f"表「{label}」の列"
        break

    # ---- 層0': サイトが宣言している期間 ---------------------------------
    # 見出しベースより優先する。構造化された宣言は、見出しの直下にある人手の
    # テキストより信頼できる（本文は「8月31（金）」と日を落とすことがある）。
    #
    # 層0（横組みの表）はそのまま先に見る。あちらは飛び石の複数回を数える別の
    # 役目で、宣言と両方を持つページは実データに無い。無いものに順序を決めない。
    if not got.date_start:
        declared, label = _structured_period(soup, ref)
        # **宣言が逆さまなら、その宣言ごと捨てる。**
        # 大田市観光協会のクロスカントリー大会は
        #   イベント期間 2026年07月14日(火) ～ 2025年10月04日(土)
        # と**サイト側が年を打ち間違えて**いた。終わりだけ捨てると
        # 開催日が 7/14 として残り、**過ぎた日付になるので畳まれて消える。**
        # 日付が無いほうがまだよい（「日程は詳細ページで」と出て、リンクは生きる）。
        #
        # 形式が正しくても中身が正しいとは限らない（設計判断14）。
        # 逆転しているという**それ自体が、その欄を信じてはいけない証拠**。
        if len(declared) > 1 and declared[-1] < declared[0]:
            print(f"  [warn] 期間の宣言が逆さまなので使いません: "
                  f"{declared[0]} 〜 {declared[-1]}（{label[:24]}）")
            declared = []
        if declared:
            # ラベルは日付の手前まで（「イベント期間 2026年07月…」→「イベント期間」）。
            # 既存の date_source と同じ読み方にする
            name = re.split(r"[\d０-９]", label, maxsplit=1)[0].strip(" 　:：")
            got.date_start = declared[0]
            got.date_source = f"構造化された期間欄「{name or '期間'}」"
            if len(declared) > 1:
                got.date_end = declared[-1]

    # ---- 層1: 見出しベース（【日時】形式も同じ扱い）---------------------
    plain = wareki_to_seireki(soup.get_text(" ", strip=True))
    sections = [(l, wareki_to_seireki(b)) for l, b in _sections(soup)]
    sections += _bracket_sections(plain)
    sections += _marked_sections(plain)
    # **いちばん後ろに置くこと。** 記号や【】や見出しタグで取れているページの
    # 挙動を変えないため（層1は先に見つけた節を採る）。
    # 平文の `ラベル：` は、他に手がかりが無いときの最後の受け皿
    sections += _colon_sections(plain)

    # 同じ日時ラベルの節が複数あるページは、**それぞれの最初の日付を集めて
    # 今日以降で最も早いものを採る。** 表で並ぶ複数回（救命講習）と同じ扱い。
    #
    # 大田市「天領さん」は3会場を「〇日 時」で3つ並べる（大田8/1・久手8/4・大森8/30）。
    # 先頭だけを採ると、8/2 には 8/1 が過去になって「終わった催し」に畳まれ、
    # まだ残っている久手8/4・大森8/30 ごと消える。
    #
    # **節ごとの最初の日付だけを見る。** 節の中の全日付を混ぜると、
    # 「※8月10日～8月17日は開催しません」のような注記の日付を拾う
    # （フォトフレーム第2弾で確認）。期間の節（開催期間など）は始まりと終わりの
    # 意味があるので、この経路には乗せない。
    if not got.date_start:
        firsts = []
        for label, body in sections:
            name = _norm_label(label)
            # HELD_HEADS の裸の「期日」は「応募期日」のような締切ラベルの部分文字列にも
            # 当たる。締切ラベルを開催日の候補に混ぜてはいけない
            # （tests/test_extract.py の test_oubo_kijitsu_is_a_deadline_not_an_event_date）。
            if (not any(k in name for k in HELD_HEADS) or _is_event_period(name)
                    or any(k in name for k in DEADLINE_HEADS)):
                continue
            if dates := _find_dates(body, ref):
                firsts.append((label, dates[0][0]))
        uniq = sorted({d for _, d in firsts})
        if len(firsts) >= 2 and len(uniq) >= 2:
            future = [d for d in uniq if d >= today]
            got.date_start = future[0] if future else uniq[-1]
            label = next(l for l, d in firsts if d == got.date_start)
            got.date_source = f"見出し「{label}」ほか{len(uniq) - 1}件"
            got.other_dates = len(uniq) - 1

    for label, body in sections:
        dates = _find_dates(body, ref)
        if not dates:
            continue
        name = _norm_label(label)            # 【日　時】を「日時」として比べる
        if not got.deadline and any(k in name for k in DEADLINE_HEADS):
            got.deadline = dates[0][0]
            got.deadline_source = f"見出し「{label}」"
        elif not got.deadline and any(k in name for k in PERIOD_HEADS):
            got.deadline = dates[-1][0]          # 期間は終わりが締切
            got.deadline_source = f"見出し「{label}」の終わり"

        # 締切を取ったかどうかとは独立に開催日を見る。ここを elif にしていたため、
        # 「実施・応募期間 8月1日〜12月15日」が締切に消費され、
        # スタンプラリーの開始日8/1が捨てられていた
        #
        # **ただし DEADLINE_HEADS に一致した節は別。** 「応募期日」は HELD_HEADS の
        # 裸の「期日」に部分一致するため、ガードしないと締切と同じ日を開催日にも
        # してしまう（大田市「だれでも作品展」で発生）。
        if (not got.date_start and any(k in name for k in HELD_HEADS)
                and not any(k in name for k in DEADLINE_HEADS)):
            got.date_start = dates[0][0]
            got.date_source = f"見出し「{label}」"
            if _is_event_period(name) and len(dates) > 1:
                got.date_end = dates[-1][0]
        elif not got.date_start and _is_event_period(name):
            got.date_start = dates[0][0]
            got.date_source = f"見出し「{label}」の始まり"
            if len(dates) > 1:
                got.date_end = dates[-1][0]

    if got.date_start and got.deadline:
        return got

    # 会場ごとの通常点灯が明記されていれば、時刻直前の最終日より期間を優先。
    if not got.date_start and (lighting := _venue_lighting_period(plain)):
        got.date_start, got.date_end = lighting
        got.date_source = "本文「会場別の点灯期間」"

    # ---- 層2: 文脈語ベース（流し込みの本文用）--------------------------
    text = plain
    for dt, pos in _find_dates(text, ref):
        tail = text[pos:pos + 24]
        # **「まで」と書いてある日付は、開催日には決してしない。**
        # elif にしていたため、締切が層1で既に取れていると、同じ日付が
        # 開催日の判定に落ちてきて「午後５時１５分まで」の「午後◯時」に当たり、
        # 申込締切が開催日として拾われていた（浜田市お魚料理教室 8/21）。
        # 締切が埋まっているかどうかとは無関係に、締切の日付は開催日にしない。
        if _DEADLINE_TAIL.match(tail):
            if not got.deadline:
                got.deadline = dt
                got.deadline_source = "本文「…までに/必着」"
        elif not got.date_start and _HELD_TAIL.match(tail):
            got.date_start = dt
            got.date_source = "本文「…時〜/開催」"
        if got.date_start and got.deadline:
            break
    return got


def apply_extracted(ev, got: Extracted) -> None:
    """詳細ページの抽出結果をイベントに反映する。

    **タイトル由来の開催日は本文抽出で上書きしない。**
    タイトルの日付は、書いた人がその記事の主題として選んだもの。対して本文には
    関連する日付が何個も混ざる（江津 Go-Con は1ページに7個）。
    カテゴリをタイトル優先で決めているのと同じ理屈（設計判断10）。

    取れなかったときに既存を消さないのは呼び出し側と同じ約束。
    """
    if got.date_start and ev.date_source != TITLE_SOURCE:
        ev.date_start = got.date_start
        ev.date_source = got.date_source
        ev.session_count = got.session_count
        ev.other_dates = got.other_dates
        if got.date_end:
            ev.date_end = got.date_end
    if got.deadline:
        ev.deadline = got.deadline
        ev.deadline_source = got.deadline_source
    drop_reversed_period(ev)


def drop_reversed_period(ev) -> bool:
    """期間の終わりが始まりより前なら、終わりを捨てる。単日として扱う。

    **抽出の失敗ではなく、結果の検証。** どんな抽出器でも起こりうるので出口に置く。

    実例（ginzan-wm.jp 夏休みイベント第2弾）:
      「■ 開催期間 2026年8月18日（火）～ 8月31（金）
        ※8月10日～8月17日の期間中は開催いたしませんのでご注意ください。」
    終わりの「8月31（金）」は**日が抜けていて**日付として読めないため、
    同じ節の最後の日付である注記の「8月17日」を終わりに採ってしまい、
    公開画面に「8月18日（火）〜8月17日」と出た。

    入口（「8月31」を日付として読む）は直さない。`8月31日〜9月1日` の一部を
    誤読しかねないため。注記の切り落としも、他のページで本物の日付を消す危険がある。

    捨てたことは必ず警告に出す。**抽出がおかしいことに気づける必要がある。**
    """
    if ev.date_start and ev.date_end and ev.date_end < ev.date_start:
        print(f"  [warn] 期間が逆転しているため終わりを捨てました: {ev.title[:24]} "
              f"{ev.date_start.month}/{ev.date_start.day} → "
              f"{ev.date_end.month}/{ev.date_end.day}")
        ev.date_end = None
        return True
    return False
