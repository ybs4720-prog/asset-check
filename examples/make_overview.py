"""Draws docs/fail_pass_overview.png from examples/output.txt and the contact sheets.

    python examples/make_overview.py      (needs Pillow; run make_examples.py first)
"""
import os
import textwrap

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "docs", "fail_pass_overview.png")

BG = (24, 26, 30)
PANEL = (34, 37, 43)
TEXT = (210, 214, 220)
DIM = (130, 136, 146)
RED = (240, 96, 96)
YELLOW = (230, 190, 90)
GREEN = (110, 210, 120)

THUMB = 300
PAD = 24
TEXT_W = 1080
ROW_H = THUMB + 2 * 12
WIDTH = PAD * 3 + THUMB + TEXT_W

NOTES = {
    "crate_fixed": "# the same crate: scale applied (Ctrl+A > Scale), loose vertices deleted",
    "lantern_fixed": "# the same lantern: Mesh > Normals > Recalculate Outside, UV > Smart UV Project",
    "sword_fixed": "# the same sword rebuilt low-poly (no blade cuts, 16-sided grip, 16x8 pommel), 2 slots, 2048 px",
}


def font(size):
    for name in ("consola.ttf", "DejaVuSansMono.ttf", "Menlo.ttc", "LiberationMono-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def read_runs():
    """Split output.txt into one block per example."""
    with open(os.path.join(HERE, "output.txt"), encoding="utf-8") as fp:
        blocks = fp.read().strip().split("\n\n")
    runs = []
    for block in blocks:
        lines = block.splitlines()
        name = lines[0].split()[3].replace(".blend", "")
        runs.append((name, lines))
    return runs


def color_for(line):
    if line.startswith(("$", "#", "exit code")):
        return DIM
    if "[FAIL]" in line or line.startswith("asset-check: FAIL"):
        return RED
    if "[WARN]" in line:
        return YELLOW
    if line.startswith("asset-check: PASS"):
        return GREEN
    return TEXT


def main():
    runs = read_runs()
    f_title = font(30)
    f_text = font(17)
    line_h = 23
    chars = TEXT_W // 10 - 4
    height = PAD * 2 + 60 + len(runs) * (ROW_H + PAD)
    img = Image.new("RGB", (WIDTH, height), BG)
    d = ImageDraw.Draw(img)
    fails = sum(1 for _, lines in runs if "asset-check: FAIL" in lines[1])
    passes = len(runs) - fails
    d.text((PAD, PAD), "asset-check on the examples/ files:  %d FAIL  ->  %d PASS" % (fails, passes),
           font=f_title, fill=TEXT)
    y = PAD + 60
    for name, lines in runs:
        d.rounded_rectangle((PAD, y, WIDTH - PAD, y + ROW_H), radius=10, fill=PANEL)
        sheet = Image.open(os.path.join(HERE, name + "_sheet.png")).convert("RGB").resize((THUMB, THUMB))
        img.paste(sheet, (PAD + 12, y + 12))
        ty = y + 16
        x = PAD * 2 + THUMB + 8
        if name in NOTES:
            lines = [NOTES[name]] + lines
        for line in lines:
            for part in textwrap.wrap(line, chars, subsequent_indent="        ") or [""]:
                d.text((x, ty), part, font=f_text, fill=color_for(line))
                ty += line_h
        y += ROW_H + PAD
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT, optimize=True)
    print("written:", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
