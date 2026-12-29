"""Render the Chinese leaderboard using the English figure's validated input."""

import argparse
import json
import os
from pathlib import Path
import subprocess

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

import ranking

HERE = Path(__file__).resolve().parent
WIDTH = 558
NORMAL, BOLD = ranking.FONT, ranking.BOLD
CJK, CJK_BOLD = "ZH", "ZHMedium"
INK, MUTED, GRID = ranking.INK, ranking.MUTED, ranking.GRID


def register_fonts():
    """Use built-in macOS Simplified Chinese faces or supplied TrueType fonts."""
    for face in NORMAL, BOLD:
        file = Path(reportlab.__file__).parent / "fonts" / f"{face}.ttf"
        pdfmetrics.registerFont(TTFont(face, str(file)))
    custom = os.environ.get("GLE_CJK_FONT")
    for key, variant in ((CJK, "Light"), (CJK_BOLD, "Medium")):
        path = Path(custom) if custom else Path(f"/System/Library/Fonts/STHeiti {variant}.ttc")
        index = int(os.environ.get("GLE_FONT_INDEX", "0")) if custom else 1
        if not path.is_file():
            raise FileNotFoundError("Provide GLE_CJK_FONT and GLE_FONT_INDEX for a Chinese TrueType face")
        pdfmetrics.registerFont(TTFont(key, str(path), subfontIndex=index))


def render(rows, pdf_path, png_path=None):
    ranking.validate(rows)
    register_fonts()
    labels = {"open": "开放权重", "closed": "闭源", "unknown": "权重状态未确认"}
    unknown = [r["name"] for r in rows if r["access"] == "unknown"]
    if unknown and all("MiniMax M4" in name for name in unknown):
        labels["unknown"] = "权重待发布"
    left, right = 175, 325
    name_size = 9.35
    names = [ranking.lines(r["name"], 103 * 8.25 / name_size) for r in rows]
    sizes = [23 + 11 * (len(label) - 1) for label in names]
    top, footer = 70, 37
    height = top + sum(sizes) + footer
    pdf = Canvas(str(pdf_path), pagesize=(WIDTH, height), pageCompression=1,
                 invariant=1, initialFontName=NORMAL)
    pdf.setTitle("中文公文拟稿模型排名")
    pdf.setAuthor("Anonymous")

    def text(x, y, value, size=9.3, face=CJK, color=INK, align="left"):
        if any(ord(c) not in pdfmetrics.getFont(face).face.charWidths for c in value):
            raise ValueError(f"missing glyph in {value}")
        pdf.setFont(face, size)
        pdf.setFillColor(HexColor(color))
        f = {"left": pdf.drawString, "center": pdf.drawCentredString,
             "right": pdf.drawRightString}[align]
        f(x, height - y - size * .34, value)

    def line(x, y, x2, y2, color, width=.5):
        pdf.setLineWidth(width)
        pdf.setStrokeColor(HexColor(color))
        pdf.line(x, height - y, x2, height - y2)

    def rect(x, y, w, h, color):
        pdf.setFillColor(HexColor(color))
        pdf.rect(x, height - y - h, w, h, fill=1, stroke=0)

    def symbol(x, y, category):
        color = ranking.CATEGORIES[category][0]
        if category == "open":
            pdf.setFillColor(HexColor(color))
            pdf.circle(x, height - y, 3, fill=1, stroke=0)
        elif category == "closed":
            rect(x - 2.7, y - 2.7, 5.4, 5.4, color)
        else:
            pdf.saveState()
            pdf.translate(x, height - y)
            pdf.rotate(45)
            rect(-2.5, height - 2.5, 5, 5, color)
            pdf.restoreState()

    def axis(proportion):
        return left + (right - left) * proportion

    rect(0, 0, WIDTH, height, "#ffffff")
    text(5, 13, "中文公文拟稿模型排名", 15.2, CJK_BOLD)
    text(WIDTH - 5, 13.5, "Gongwen’s Last Exam", 9.7, BOLD, MUTED, "right")
    text(5, 34, "6 个文种，30 个事项，每个配置共写 120 篇。", 9.2, CJK, MUTED)
    x = WIDTH - 5
    for category, label in reversed(labels.items()):
        if any(r["access"] == category for r in rows):
            text(x, 34, label, 9, CJK, INK, "right")
            x -= pdfmetrics.stringWidth(label, CJK, 9) + 7
            symbol(x, 34, category)
            x -= 18

    rect(3, 47, WIDTH - 6, 23, "#f0f4f7")
    for x, header in ((16, "名次"), (359, "通过率"), (413, "95% 区间"),
                      (466, "双票通过"), (504, "待核"), (535, "四稿全过")):
        text(x, 58, header, 8.7, CJK_BOLD, INK, "center")
    text(39, 58, "模型与档位", 8.7, CJK_BOLD)
    for i in range(5):
        x = axis(i / 4)
        text(x, 58, f"{25*i}%", 7.9, NORMAL, MUTED, "center")
        line(x, top, x, height - footer, GRID if i else "#98aeb9", .45 if i else .7)
    y = top
    for row, title, size in zip(rows, names, sizes, strict=True):
        mid = y + size / 2
        text(16, mid, str(row["rank"]), 9.5, BOLD, INK, "center")
        symbol(31, mid, row["access"])
        for i, part in enumerate(title):
            text(39, mid + 11 * (i - (len(title) - 1) / 2), part, name_size, NORMAL)
        if row["domestic"]:
            text(155, mid, "国产", 8.2, CJK_BOLD, MUTED, "center")
        rate = row["P"] / 120
        rect(left, mid - 5.5, axis(rate) - left, 11, ranking.CATEGORIES[row["access"]][0])
        lo, hi = axis(row["lo"]), axis(row["hi"])
        for shade, stroke in (("#ffffff", 2.2), (INK, 1.05)):
            line(lo, mid, hi, mid, shade, stroke)
            for x in lo, hi:
                line(x, mid - 3, x, mid + 3, shade, stroke)
        text(376, mid, f"{rate:.1%}", 9.8, BOLD, INK, "right")
        text(413, mid, f"{100*row['lo']:.1f}–{100*row['hi']:.1f}", 9, NORMAL, MUTED, "center")
        text(485, mid, f"{row['P']}/120", 9.25, NORMAL, INK, "right")
        text(504, mid, str(row["U"]), 9.25, NORMAL, INK, "center")
        text(552, mid, f"{row['four']}/30", 9.25, NORMAL, INK, "right")
        y += size

    line(3, y, WIDTH - 3, y, "#91a9b7", .65)
    text(5, y + 11, "按两名模型评委均判通过的篇数排名。待核稿计入总篇数。同一事项的四个版本全部通过，才计入“四稿全过”。", 8.65, CJK, MUTED)
    text(5, y + 25, "横条上的线段表示通过率的 95% 描述区间。按文种分层，有放回地抽取完整事项，共重复 10,000 次。", 8.65, CJK, MUTED)
    pdf.showPage()
    pdf.save()
    if png_path is not None:
        png = subprocess.check_output(["pdftoppm", "-png", "-singlefile", "-r", "360", str(pdf_path)])
        Path(png_path).write_bytes(png)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ranking.DEFAULT)
    parser.add_argument("--pdf", type=Path, default=HERE / "ranking_zh.pdf")
    parser.add_argument("--png", type=Path, default=HERE / "ranking_zh.png")
    parser.add_argument("--no-png", action="store_true")
    args = parser.parse_args()
    render(json.loads(args.input.read_text(encoding="utf-8")), args.pdf,
           None if args.no_png else args.png)
