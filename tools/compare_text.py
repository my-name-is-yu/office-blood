#!/usr/bin/env python3
"""Compares lines measured by office.text with those of LibreOffice's PDF output.

Usage: compare_text.py TEXT_MEASURE_BINARY WORK_DIR [-v]

Writes a DOCX with one paragraph per page, converts it with soffice, and reads line breaks and glyph positions back
with pdfplumber. A line counts as equal when it holds the same text; for those the difference in width and the
largest difference in the position of any character are printed.

Differences to expect, where office.text follows Word: a line does not end inside `https://`, space between scripts
takes no room at the end of a line, and a space after an ideograph has the width of the Latin font.
"""
import json
import os
import subprocess
import sys

import docx
import pdfplumber
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

WIDTH = 360.0
TEXTS = """本プロジェクトの目的は、PowerPointおよびExcelのファイルをPDFへ変換することです。処理時間は従来の1/10以下を目標とします。
The quick brown fox jumps over the lazy dog. AVATAR, Today, Yes: kerning pairs should be handled like Office does it.
2024年12月25日（水）に、東京都千代田区でWord 2021の新機能について説明会を開催しました。参加者は約120名でした。
売上高は前年同期比で12.5%増の3,450百万円、営業利益は8.3%増の456百万円となりました（連結）。
「ちょっと待ってください。」と彼は言った。「それは、JavaScriptではなくTypeScriptのコードですよ！」
Ｆｕｌｌ－ｗｉｄｔｈの文字と、half-widthの文字が混在する場合でも、行の折り返しは正しく計算される必要があります。
データベース・サーバー・ネットワークなどのインフラストラクチャーをクラウドコンピューティングへ移行する。
The committee's final report (published in March) recommends a well-known, long-term approach to e-mail security.
この製品はISO 9001およびISO 14001の認証を取得しており、EU圏内でもCEマークが付与されています。
お問い合わせ先：support@example.com、電話：03-1234-5678（平日9:00～17:00）までお気軽にご連絡ください。
Version 3.14.159 supports UTF-8, UTF-16 and Shift_JIS encodings; see https://example.com/docs/index.html for details.
「A」「B」「C」の3つの案を比較検討した結果、「B」案（コスト重視型）を採用することになりました。
機械学習（Machine Learning）と深層学習（Deep Learning）の違いを、図1-2と表3.4を用いて説明します。
請求書番号INV-2024-00123について、合計￥1,234,567（税込）を翌月末までにお振り込みください。
彼女は『Hello, world!』とだけ書かれたメモを残して、午後6時30分発のShinkansenに乗った。
Revenue grew 14% year-over-year, driven by APAC (Japan, Korea, Australia) and by new subscriptions in Q3 2024.
計画、実行、評価、改善（4段階）のPDCAサイクルを回し、継続的な品質向上を図っていきます。
東京オリンピックは1964年と2021年に開催されました。次回のロサンゼルス大会は2028年の予定です。
ユーザーインターフェースのデザインでは、アクセシビリティーとユーザビリティーの両立がもっとも重要です。
注意：本書の内容は予告なく変更されることがあります。最新情報はWebサイト（https://example.jp）をご覧ください。
In日本語text, words such as "computer" and漢字are mixed freely, and line breaking must follow both rules at once.
気温は最高で35度、湿度は80％を超え、熱中症警戒アラートが発令されました。こまめな水分補給を心がけましょう。
AIとIoTを活用したスマートファクトリーの実現に向け、2025年度までに10億円規模の設備投資を行う方針です。
株式会社サンプル（本社：大阪市、代表取締役社長：山田太郎）は、新サービス「CloudSync Pro」の提供を開始します。""".split("\n")
FONTS = [("Liberation Serif", "IPAGothic"), ("Liberation Sans", "IPAPGothic"), ("Carlito", "IPAGothic")]


def samples():
    for i, text in enumerate(TEXTS):
        latin, asian = FONTS[i % len(FONTS)]
        yield latin, asian, [10.5, 12, 11, 9][i % 4], i % 2 == 0, text


def write_docx(path):
    d = docx.Document()
    section = d.sections[0]
    section.page_width, section.left_margin, section.right_margin = Pt(WIDTH + 100), Pt(50), Pt(50)
    d.styles["Normal"].paragraph_format.space_after = Pt(0)
    for n, (latin, asian, size, kern, text) in enumerate(samples()):
        p = d.add_paragraph()
        p.paragraph_format.page_break_before = n > 0
        props = p._p.get_or_add_pPr()
        for name in ("w:overflowPunct", "w:autoSpaceDE", "w:autoSpaceDN"):
            e = OxmlElement(name)
            e.set(qn("w:val"), "0" if name == "w:overflowPunct" else "1")
            props.append(e)
        run = p.add_run(text)
        run.font.size = Pt(size)
        fonts = run._r.get_or_add_rPr().get_or_add_rFonts()
        for a in ("w:ascii", "w:hAnsi", "w:cs"):
            fonts.set(qn(a), latin)
        fonts.set(qn("w:eastAsia"), asian)
        if kern:
            e = OxmlElement("w:kern")
            e.set(qn("w:val"), "2")
            run._r.rPr.append(e)
    d.save(path)


def pdf_lines(path):
    out = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            rows = {}
            for c in page.chars:
                key = next((k for k in rows if abs(k - c["matrix"][5]) < 1), c["matrix"][5])
                rows.setdefault(key, []).append(c)
            lines = []
            for _, chars in sorted(rows.items(), reverse=True):
                chars.sort(key=lambda c: c["x0"])
                while chars and not chars[-1]["text"].strip():
                    chars.pop()
                text, places = "", []
                for c in chars:
                    places.append((len(text), c["x0"] - chars[0]["x0"]))
                    text += c["text"]
                lines.append((text, chars[-1]["x1"] - chars[0]["x0"], places))
            out.append(lines)
    return out


def main():
    binary, work = sys.argv[1], sys.argv[2]
    os.makedirs(work, exist_ok=True)
    path = os.path.join(work, "text.docx")
    write_docx(path)
    subprocess.run(["soffice", f"-env:UserInstallation=file://{os.path.abspath(work)}/profile", "--headless", "--convert-to",
                    "pdf", "--outdir", work, path], check=True, capture_output=True, timeout=100)
    theirs = pdf_lines(os.path.join(work, "text.pdf"))
    with open(os.path.join(work, "in.tsv"), "w") as f:
        for latin, asian, size, kern, text in samples():
            flags = "lsS" + ("k" if kern else "")
            f.write(f"{latin}\t{asian}\t{size}\t{WIDTH}\t{flags}\t{text}\n")
    ours = [json.loads(x) for x in subprocess.check_output([binary, os.path.join(work, "in.tsv")], text=True).splitlines()]
    same = total = 0
    widths, places = [], []
    for n, (a, b) in enumerate(zip(ours, theirs)):
        total += max(len(a["lines"]), len(b))
        for mine, (text, width, at) in zip(a["lines"], b):
            if mine["text"].replace(" ", "") != text.replace(" ", ""):
                print(f"{n + 1}: ours   {mine['text']}\n{n + 1}: theirs {text}")
                break
            same += 1
            widths.append(mine["width"] - width)
            by_char, k = {}, 0
            chars = mine["text"].encode()
            for offset, x in mine["x"]:
                by_char[len(chars[:offset].decode())] = x
            delta = max((abs(by_char[i] - x) for i, x in at if i in by_char), default=0.0)
            places.append(delta)
            if "-v" in sys.argv or abs(widths[-1]) > 0.5 or delta > 0.5:
                print(f"{n + 1}: width {mine['width']:.2f} against {width:.2f}, position off by {delta:.2f}: {text}")
    print(f"{same} of {total} lines break alike; width differs by at most {max(map(abs, widths)):.3f} pt, "
          f"on average {sum(map(abs, widths)) / len(widths):.3f}; positions by at most {max(places):.3f} pt")


main()
