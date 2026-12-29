"""Render the matched 120-prompt leaderboard as an embedded-font PDF and a PNG."""

import argparse
import json
import math
from pathlib import Path
import subprocess

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parent / "experiments" / "expanded" / "ranking.json"
WIDTH = 454
FONT, BOLD = "Vera", "VeraBd"
INK, MUTED, GRID = "#142e44", "#486073", "#d4dee4"
CATEGORIES = {
    "open": ("#007a71", "Open weights"),
    "closed": ("#465fa5", "Closed weights"),
    "unknown": ("#727b86", "Weight release pending"),
}
FIELDS = {"rank", "name", "access", "domestic", "P", "F", "U", "four", "lo", "hi"}


def validate(rows):
    """Reject inconsistent scores, out-of-order records and broken ties."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty array")
    names = set()
    prior, rank = 121, 0
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError(f"row {pos} has unexpected fields")
        name = row["name"]
        if not (type(name) is str and name.strip() == name and name and name.isprintable()
                and name not in names and type(row["access"]) is str and row["access"] in CATEGORIES
                and type(row["domestic"]) is bool):
            raise ValueError(f"invalid or repeated profile at row {pos}")
        names.add(name)
        if any(type(row[k]) is not int or row[k] < 0 for k in ("rank", "P", "F", "U", "four")):
            raise ValueError(f"invalid count at row {pos}")
        p = row["P"]
        if (p + row["F"] + row["U"] != 120 or p > prior
                or not max(0, p - 90) <= row["four"] <= p // 4):
            raise ValueError(f"inconsistent pass or case count at row {pos}")
        if p < prior:
            rank = pos
        if row["rank"] != rank:
            raise ValueError(f"incorrect rank at row {pos}")
        prior = p
        lo, hi = row["lo"], row["hi"]
        if (not all(type(v) in (float, int) and math.isfinite(v) for v in (lo, hi))
                or not 0 <= lo <= p / 120 <= hi <= 1):
            raise ValueError(f"invalid interval at row {pos}")


def lines(name, width):
    """Wrap labels without shortening model identifiers or dropping suffixes."""
    result = []
    while pdfmetrics.stringWidth(name, FONT, 8.25) > width:
        end = 1
        while pdfmetrics.stringWidth(name[:end + 1], FONT, 8.25) <= width:
            end += 1
        split = name.rfind(" ", 1, end + 1)
        if split < end / 2:
            split = name.rfind("-", 1, end) + 1 or end
        result.append(name[:split])
        name = name[split:].lstrip()
    return result + [name]


def render(rows, pdf_path, png_path=None):
    validate(rows)
    for face in FONT, BOLD:
        path = Path(reportlab.__file__).parent / "fonts" / f"{face}.ttf"
        pdfmetrics.registerFont(TTFont(face, str(path)))
    supported = pdfmetrics.getFont(FONT).face.charWidths
    if any(ord(c) not in supported for row in rows for c in row["name"]):
        raise ValueError("use model names supported by the embedded Vera font")
    left, right = 148, 296
    show_country = {r["domestic"] for r in rows} == {True, False}
    labels = [lines(r["name"], 99 if show_country else 112) for r in rows]
    sizes = [21 + 10 * (len(label) - 1) for label in labels]
    top = 61
    height = top + sum(sizes) + 20
    canvas = Canvas(str(pdf_path), pagesize=(WIDTH, height), pageCompression=1,
                    invariant=1, initialFontName=FONT)
    canvas.setAuthor("Anonymous")
    canvas.setTitle("Gongwen's Last Exam — Writing results")
    canvas.setLineCap(0)

    def text(x, y, s, size=8, font=FONT, color=INK, align="left"):
        canvas.setFont(font, size)
        canvas.setFillColor(HexColor(color))
        f = {"center": canvas.drawCentredString, "left": canvas.drawString,
             "right": canvas.drawRightString}[align]
        f(x, height - y - size * .34, s)

    def line(x, y, x2, y2, color, weight=.45):
        canvas.setStrokeColor(HexColor(color))
        canvas.setLineWidth(weight)
        canvas.line(x, height - y, x2, height - y2)

    def symbol(x, y, access):
        canvas.setFillColor(HexColor(CATEGORIES[access][0]))
        y = height - y
        if access == "open":
            canvas.circle(x, y, 2.9, fill=1, stroke=0)
        elif access == "closed":
            canvas.rect(x - 2.55, y - 2.55, 5.1, 5.1, fill=1, stroke=0)
        else:
            canvas.saveState()
            canvas.translate(x, y)
            canvas.rotate(45)
            canvas.rect(-2.3, -2.3, 4.6, 4.6, fill=1, stroke=0)
            canvas.restoreState()

    def scale(fraction):
        return left + fraction * (right - left)

    canvas.setFillColor(HexColor("#ffffff"))
    canvas.rect(0, 0, WIDTH, height, fill=1, stroke=0)
    text(3, 12, "Gongwen’s Last Exam", 12.4, BOLD)
    text(451, 12.6, "120 drafts per profile   /   30 cases", 8.1,
         color=MUTED, align="right")
    x = 6
    for access, (_, label) in CATEGORIES.items():
        if any(r["access"] == access for r in rows):
            symbol(x, 30.5, access)
            text(x + 6, 30.5, label, 7.65)
            x += 22 + pdfmetrics.stringWidth(label, FONT, 7.65)
    if show_country:
        text(451, 30.5, "CN marks models from China", 7.65, color=MUTED, align="right")

    line(2, 41, 452, 41, GRID)
    text(9, 50.8, "#", 7.7, BOLD, align="center")
    text(29, 50.8, "Model / profile", 7.7, BOLD)
    for i in range(5):
        x = scale(i / 4)
        text(x, 50.8, f"{25*i}%", 7.1, color=MUTED, align="center")
        line(x, top - 1, x, height - 20, GRID if i else "#9db1bd", .4 if i else .6)
    for x, title in [(331, "Pass rate"), (389, "95% interval"), (436, "Cases")]:
        text(x, 50.8, title, 7.6, BOLD, align="center")
    line(2, 60, 452, 60, "#92a6b4", .65)
    y = top
    for r, label, size in zip(rows, labels, sizes, strict=True):
        middle = y + size / 2
        text(9, middle, str(r["rank"]), 8.15, BOLD, MUTED, "center")
        symbol(21.2, middle, r["access"])
        for i, part in enumerate(label):
            text(29, middle + (i - (len(label) - 1) / 2) * 10, part, 8.25)
        if show_country and r["domestic"]:
            text(136, middle, "CN", 6.6, BOLD, MUTED, "center")
        p = r["P"] / 120
        low, high = scale(r["lo"]), scale(r["hi"])
        canvas.setFillColor(HexColor(CATEGORIES[r["access"]][0]))
        canvas.rect(left, height - middle - 5, scale(p) - left, 10, fill=1, stroke=0)
        # A white underlay preserves the contrast of the interval over the bar.
        for color, weight in (("#ffffff", 2), (INK, .9)):
            line(low, middle, high, middle, color, weight)
            for x in (low, high):
                line(x, middle - 2.65, x, middle + 2.65, color, weight)
        text(347, middle, f"{100*p:.1f}%", 8.4, BOLD, align="right")
        text(389, middle, f"{100*r['lo']:.1f}–{100*r['hi']:.1f}", 8, FONT, MUTED, "center")
        text(449, middle, f"{r['four']}/30", 8.25, align="right")
        y += size

    line(2, y, 452, y, "#92a6b4", .65)
    text(3, y + 10.5,
         "Both reviewers must pass a draft. Whiskers show 95% bootstrap intervals. Cases require four passes.",
         7.55, color=MUTED)
    canvas.showPage()
    canvas.save()
    if png_path is not None:
        data = subprocess.check_output(["pdftoppm", "-singlefile", "-png", "-r", "360", str(pdf_path)])
        Path(png_path).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT)
    parser.add_argument("--pdf", type=Path, default=HERE / "ranking.pdf")
    parser.add_argument("--png", type=Path, default=HERE / "ranking.png")
    parser.add_argument("--no-png", action="store_true", help="skip the Poppler step")
    args = parser.parse_args()
    render(json.loads(args.input.read_text(encoding="utf-8")), args.pdf,
           None if args.no_png else args.png)
