"""筆王の住所録CSVから ContactXML 1.1a 形式のXMLを再構築する。

使い方:
    python fudeoh_xml_converter.py --input 住所録.csv --output contacts.xml

ContactXML 仕様書 Version 1.1a (2003-03-12, XML Consortium) に従って出力する。
  - 連名は共通拡張項目 NamesOfFamily（繰り返し可）。仕様に連名ごとの敬称の項目は無い
  - 本人の敬称は共通拡張項目 Suffix
  - 読み仮名(pronunciation)は全角カタカナ
  - 住所は AddressLine で Prefecture/City/Town/Number/Building に分割し、FullAddress も併記
"""
import argparse
import re
import unicodedata
import xml.etree.ElementTree as ET

from fudeoh_common import parse_row, read_fudeoh_csv

NS = "http://www.xmlns.org/2002/ContactXML"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
CREATOR = "http://localhost/fudeoh_exporter/1.0"  # 仕様上は提供側アプリ固有のURL
GENDER = {"男": "Male", "女": "Female"}


def _sub(parent, tag, text=None, **attrs):
    el = ET.SubElement(parent, tag, {k: v for k, v in attrs.items() if v})
    if text:
        el.text = text
    return el


def _ext(parent, name, value, **attrs):
    if value:
        _sub(parent, "ExtensionItem", value, extensionType="Common", name=name, **attrs)


def to_katakana(text):
    """ひらがな → 全角カタカナ（仕様では読み仮名は全角カタカナ）。"""
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def to_halfwidth(text):
    """英数字・記号を半角に寄せる（仕様の推奨）。数字の間の「ー」「－」はハイフンにする。"""
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"(?<=\d)[ー‐－―−](?=\d)", "-", text)


def zip7(z):
    digits = re.sub(r"\D", "", z)
    return f"{digits[:3]}-{digits[3:]}" if len(digits) == 7 else ""


def iso_date(d):
    # 筆王の日付 "2008/01/04" → "2008-01-04"
    m = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", d or "")
    return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" if m else ""


def contact_to_xml(parent, c, area_code=""):
    item = _sub(parent, "ContactXMLItem", lastModifiedDate=iso_date(c.updated))

    last_k, first_k = to_katakana(c.last_kana), to_katakana(c.first_kana)
    names = _sub(_sub(item, "PersonName"), "PersonNameItem", **{XML_LANG: "ja-JP"})
    _sub(names, "FullName", " ".join(x for x in (c.last, c.first) if x),
         pronunciation=" ".join(x for x in (last_k, first_k) if x))
    if c.first:
        _sub(names, "FirstName", c.first, pronunciation=first_k)
    if c.last:
        _sub(names, "LastName", c.last, pronunciation=last_k)

    street = to_halfwidth(c.street)
    building = to_halfwidth(c.building)
    m = re.match(r"^(\D*?)(\d.*)$", street)
    town, number = (m[1], m[2]) if m else (street, "")

    addr = _sub(_sub(item, "Address"), "AddressItem", locationType="Home", preference="True")
    _sub(addr, "AddressCode", "JP", codeDomain="Country")
    _sub(addr, "AddressCode", zip7(c.zip), codeDomain="ZIP7")
    if re.fullmatch(r"\d{5}", area_code or ""):
        _sub(addr, "AddressCode", area_code[:2], codeDomain="Prefecture")
        _sub(addr, "AddressCode", area_code, codeDomain="JIS5")
    _sub(addr, "FullAddress", " ".join(x for x in (c.pref, c.city, street, building) if x),
         **{XML_LANG: "ja-JP"})
    for kind, value in (("Prefecture", c.pref), ("City", c.city), ("Town", town),
                        ("Number", number), ("Building", building)):
        if value:
            _sub(addr, "AddressLine", value, addressLineType=kind, **{XML_LANG: "ja-JP"})

    phones = [(c.phone, "Phone"), (c.fax, "Fax"), (c.mobile, "Cellular")]
    phones = [(to_halfwidth(p), d) for p, d in phones if p]
    if phones:
        ph = _sub(item, "Phone")
        for number_, device in phones:
            _sub(ph, "PhoneItem", number_, phoneDevice=device, usage="Private")

    if c.email:
        _sub(_sub(item, "Email"), "EmailItem", c.email, emailDevice="PC", usage="Private")

    ext = ET.Element("Extension")
    _ext(ext, "Suffix", c.suffix)
    _ext(ext, "Gender", GENDER.get(c.gender, ""))
    _ext(ext, "Birthday", iso_date(c.birthday))
    _ext(ext, "Memo", c.memo)
    for j in c.joint:
        # 同姓の連名は名だけ、別姓なら「姓 名」
        _ext(ext, "NamesOfFamily", " ".join(x for x in (j.last, j.first) if x), **{XML_LANG: "ja-JP"})
    if len(ext):
        item.append(ext)


def main():
    p = argparse.ArgumentParser(description="筆王CSV → ContactXML 1.1a 変換")
    p.add_argument("--input", default="住所録.csv", help="筆王で出力したCSV")
    p.add_argument("--output", default="contacts.xml", help="出力するXML")
    p.add_argument("--encoding", default="UTF-8", help="出力文字コード（既定: UTF-8。Shift_JIS も可）")
    args = p.parse_args()

    rows, in_enc = read_fudeoh_csv(args.input)
    root = ET.Element("ContactXML", {"xmlns": NS, "version": "1.1", "creator": CREATOR})
    for row in rows:
        contact_to_xml(root, parse_row(row), (row.get("自宅 地区コード") or "").strip())

    tree = ET.ElementTree(root)
    ET.indent(tree)
    tree.write(args.output, encoding=args.encoding, xml_declaration=True)
    print(f"{args.input}（{in_enc}）から {len(rows)} 件を {args.output} に書き出しました")


if __name__ == "__main__":
    main()
