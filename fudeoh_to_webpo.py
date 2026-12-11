"""筆王の住所録CSVを、ウェブポの取り込み用CSV（webpo_format.txt のヘッダー）に変換する。

使い方:
    python fudeoh_to_webpo.py --input 住所録.csv --output webpo.csv
    python fudeoh_to_webpo.py --input 住所録.csv --output webpo_sjis.csv --encoding cp932

入力は筆王が出力したままの Shift_JIS(CP932) でも、UTF-8 でも読めます。
"""
import argparse
import csv
import sys

from fudeoh_common import parse_row, read_fudeoh_csv

WEBPO_JOINT_MAX = 3
WEBPO_HEADERS = [
    "姓", "名", "姓ふりがな", "名ふりがな", "敬称",
    "自宅郵便番号", "自宅都道府県", "自宅市区町村", "自宅番地等", "自宅建物名",
] + [f"自宅連名{i}{k}" for i in range(1, WEBPO_JOINT_MAX + 1) for k in ("姓", "名", "敬称")]


def contact_to_webpo(c, fill_joint_surname=False):
    row = {
        "姓": c.last, "名": c.first,
        "姓ふりがな": c.last_kana, "名ふりがな": c.first_kana,
        "敬称": c.suffix,
        "自宅郵便番号": c.zip,
        "自宅都道府県": c.pref, "自宅市区町村": c.city,
        "自宅番地等": c.street, "自宅建物名": c.building,
    }
    for i, j in enumerate(c.joint[:WEBPO_JOINT_MAX], start=1):
        row[f"自宅連名{i}姓"] = j.last or (c.last if fill_joint_surname else "")
        row[f"自宅連名{i}名"] = j.first
        row[f"自宅連名{i}敬称"] = j.suffix
    return row


def main():
    p = argparse.ArgumentParser(description="筆王CSV → ウェブポCSV 変換")
    p.add_argument("--input", default="住所録.csv", help="筆王で出力したCSV")
    p.add_argument("--output", default="webpo.csv", help="出力するウェブポ用CSV")
    p.add_argument("--encoding", default="utf-8-sig",
                   help="出力文字コード（既定: utf-8-sig = BOM付きUTF-8。Shift_JISが必要なら cp932）")
    p.add_argument("--fill-joint-surname", action="store_true",
                   help="連名の姓が空（同姓）のとき、本人の姓を入れる")
    args = p.parse_args()

    rows, in_enc = read_fudeoh_csv(args.input)
    print(f"{args.input} を {in_enc} として読み込みました（{len(rows)}件）")

    out_rows = []
    for n, row in enumerate(rows, start=2):  # 2 = ヘッダーの次の行
        c = parse_row(row)
        name = f"{c.last} {c.first}"
        if c.destination and c.destination != "自宅":
            print(f"  注意 {n}行目 {name}: 送り先が「{c.destination}」ですが、自宅住所で出力します", file=sys.stderr)
        if len(c.joint) > WEBPO_JOINT_MAX:
            print(f"  注意 {n}行目 {name}: 連名が{len(c.joint)}件あります（ウェブポは{WEBPO_JOINT_MAX}件まで）", file=sys.stderr)
        if not (c.pref and c.city):
            print(f"  注意 {n}行目 {name}: 住所を分解できませんでした（都道府県='{c.pref}' 市区町村='{c.city}'）", file=sys.stderr)
        out_rows.append(contact_to_webpo(c, args.fill_joint_surname))

    try:
        with open(args.output, "w", newline="", encoding=args.encoding) as f:
            w = csv.DictWriter(f, fieldnames=WEBPO_HEADERS, quoting=csv.QUOTE_ALL)
            w.writeheader()
            w.writerows(out_rows)
    except UnicodeEncodeError as e:
        sys.exit(f"{args.encoding} で表せない文字があります: {e.object[e.start:e.end]!r}  --encoding utf-8-sig を試してください")
    print(f"{args.output} に {args.encoding} で {len(out_rows)} 件書き出しました")


if __name__ == "__main__":
    main()
