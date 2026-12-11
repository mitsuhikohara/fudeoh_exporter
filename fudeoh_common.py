"""筆王CSVの読み込みと、宛先データへの分解（ウェブポ用CSV / ContactXML 共通）。"""
import csv
import re
import unicodedata
from dataclasses import dataclass, field

# JIS都道府県コード順（地区コードの上2桁 = 都道府県コード）
PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県", "岐阜県",
    "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県", "福岡県", "佐賀県", "長崎県",
    "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]
PREF_RE = re.compile("^(" + "|".join(PREFECTURES) + ")")

# 政令指定都市（「〇〇市〇〇区」までを市区町村とする）
DESIGNATED_CITIES = [
    "札幌市", "仙台市", "さいたま市", "千葉市", "横浜市", "川崎市", "相模原市",
    "新潟市", "静岡市", "浜松市", "名古屋市", "京都市", "大阪市", "堺市",
    "神戸市", "岡山市", "広島市", "北九州市", "福岡市", "熊本市",
]
# 名前に「市」を含む市（最短一致で誤分割しないように先に判定）
CITIES_WITH_SHI = ["四日市市", "廿日市市", "市川市", "市原市", "野々市市"]

MUNICIPALITY_PATTERNS = [
    re.compile(r"^([^市区]+?郡[^市]+?[町村])"),  # 〇〇郡〇〇町/村
    re.compile("^((?:" + "|".join(DESIGNATED_CITIES) + r")[^区]{1,4}?区)"),  # 政令市+区
    re.compile("^(" + "|".join(CITIES_WITH_SHI) + ")"),
    re.compile(r"^([^市]+?市)"),  # 〇〇市
    re.compile(r"^([^区]+?区)"),  # 東京23区
    re.compile(r"^(.+?[町村])"),  # その他の町村
]

SPACE_RE = re.compile(r"[ 　]+")


def read_fudeoh_csv(path):
    """筆王のCSV（Shift_JIS/CP932 または UTF-8）を読み込んで dict のリストを返す。"""
    for enc in ("utf-8-sig", "cp932"):
        try:
            with open(path, newline="", encoding=enc) as f:
                return list(csv.DictReader(f)), enc
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path} の文字コードを判別できませんでした（UTF-8 / CP932 以外）")


def split_name(text):
    """'姓 名'（半角/全角スペース区切り）を (姓, 名) に分ける。区切りが無ければ全体を姓とする。"""
    text = (text or "").strip(" 　")
    parts = SPACE_RE.split(text, maxsplit=1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return text, ""


def to_hiragana(text):
    """半角/全角カタカナのフリガナを、ひらがなに変換する（半角濁点も結合される）。"""
    text = unicodedata.normalize("NFKC", text or "")
    return "".join(
        chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in text
    )


def split_address(addr1, addr2, addr3, area_code):
    """筆王の住所1〜3を (都道府県, 市区町村, 番地等, 建物名) に分解する。

    筆王の住所2は「番地」の場合（住所1が市区町村で終わる）と
    「建物名」の場合（住所1に番地まで入っている）があるので、それで振り分ける。
    """
    addr1, addr2, addr3 = (a.strip(" 　") for a in (addr1 or "", addr2 or "", addr3 or ""))

    m = PREF_RE.match(addr1)
    if m:
        pref, rest = m.group(1), addr1[m.end():]
    else:
        rest = addr1
        code = (area_code or "").strip()
        pref = PREFECTURES[int(code[:2]) - 1] if code[:2].isdigit() and 1 <= int(code[:2]) <= 47 else ""

    city = ""
    for pat in MUNICIPALITY_PATTERNS:
        m = pat.match(rest)
        if m:
            city, rest = m.group(1), rest[m.end():]
            break

    if rest:  # 住所1に番地まで含まれる → 住所2以降は建物名
        street = rest
        building = " ".join(a for a in (addr2, addr3) if a)
    else:     # 住所1は市区町村まで → 住所2が番地、住所3が建物名
        street = addr2
        building = addr3
    return pref, city, street, building


@dataclass
class JointName:
    last: str
    first: str
    suffix: str


@dataclass
class Contact:
    last: str
    first: str
    last_kana: str
    first_kana: str
    suffix: str
    zip: str
    pref: str
    city: str
    street: str
    building: str
    joint: list = field(default_factory=list)
    phone: str = ""
    mobile: str = ""
    fax: str = ""
    email: str = ""
    gender: str = ""
    birthday: str = ""
    updated: str = ""
    memo: str = ""
    destination: str = ""


def parse_row(row, max_joint=8):
    last, first = split_name(row.get("氏名", ""))
    last_kana, first_kana = split_name(to_hiragana(row.get("フリガナ", "")))
    pref, city, street, building = split_address(
        row.get("自宅 住所1"), row.get("自宅 住所2"), row.get("自宅 住所3"), row.get("自宅 地区コード")
    )
    joint = []
    for i in range(1, max_joint + 1):
        raw = row.get(f"自宅連名 {i}", "") or ""
        if not raw.strip(" 　"):
            continue  # 名前が空の連名（敬称だけ入っている枠）は無視
        # 筆王の連名は「姓 名」形式。同姓のときは姓が空で「 かおる」のようになる。
        # 区切りが無い場合は名だけとみなす。
        parts = SPACE_RE.split(raw.rstrip(" 　"), maxsplit=1)
        j_last, j_first = (parts[0], parts[1]) if len(parts) == 2 else ("", parts[0])
        joint.append(JointName(j_last, j_first, (row.get(f"自宅連名敬称 {i}") or "").strip()))

    return Contact(
        last=last, first=first, last_kana=last_kana, first_kana=first_kana,
        suffix=(row.get("敬称") or "").strip(),
        zip=(row.get("自宅 7桁〒") or row.get("自宅 5桁〒") or "").strip(),
        pref=pref, city=city, street=street, building=building, joint=joint,
        phone=(row.get("自宅 電話") or "").strip(),
        mobile=(row.get("自宅 携帯電話") or "").strip(),
        fax=(row.get("自宅 FAX") or "").strip(),
        email=(row.get("自宅 電子メール") or "").strip(),
        gender=(row.get("性別") or "").strip(),
        birthday=(row.get("生年月日") or "").strip(),
        updated=(row.get("更新日") or row.get("登録日") or "").strip(),
        memo=(row.get("メモ") or "").strip(),
        destination=(row.get("送り先設定番号") or "").strip(),
    )
