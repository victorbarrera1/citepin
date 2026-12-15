"""Record docs/demo.gif from the real output of citepin.

Usage:  python scripts/demo_gif.py      (needs citepin, Pillow and pypdfium2)

Every command really runs inside examples/lease. The colored terminal output is
drawn frame by frame, and the last frames show the highlighted PDF that
``--highlight`` wrote, rendered with pdfium.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "lease"

DEMO = [
    ("# A chatbot summarized a lease. Is every quote and number really in it?", None),
    ("cat answer.md", None),
    ("citepin check lease.pdf answer.md --highlight", None),
]

WIDTH, HEIGHT = 1340, 720
MARGIN, LINE, SIZE = 22, 23, 16
BG, FG, PROMPT, GRAY = (24, 26, 33), (230, 232, 238), (126, 211, 133), (140, 146, 160)
ANSI = {
    "31": (240, 113, 120),
    "32": (126, 211, 133),
    "33": (236, 196, 107),
    "35": (200, 150, 240),
    "36": (110, 200, 230),
    "90": (130, 136, 150),
}
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]
ESCAPE = re.compile(r"\033\[([0-9;]*)m")

Span = tuple[str, tuple[int, int, int]]


def font() -> ImageFont.ImageFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, SIZE)
    return ImageFont.load_default()


def spans(line: str, default=FG) -> list[Span]:
    """Split a line with ANSI color codes into (text, rgb) pieces."""
    out: list[Span] = []
    color, pos = default, 0
    for match in ESCAPE.finditer(line):
        if match.start() > pos:
            out.append((line[pos : match.start()], color))
        codes = [c for c in match.group(1).split(";") if c and c != "1"]
        color = ANSI.get(codes[-1], default) if codes else default
        pos = match.end()
    if pos < len(line):
        out.append((line[pos:], color))
    return out


def execute(shown: str, actual: str | None) -> list[str]:
    command = actual or shown
    env = dict(os.environ, FORCE_COLOR="1", COLUMNS="140")
    env.pop("NO_COLOR", None)
    result = subprocess.run(command, shell=True, cwd=EXAMPLE, env=env, capture_output=True, text=True)
    return (result.stdout + result.stderr).rstrip("\n").splitlines()


def frame(screen: list[list[Span]], fnt, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for i, dot in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + i * 22, 12, MARGIN + i * 22 + 12, 24), fill=dot)
    visible = screen[-((HEIGHT - 52) // LINE) :]
    y = 44
    x = MARGIN
    for line in visible:
        x = MARGIN
        for text, color in line:
            draw.text((x, y), text, font=fnt, fill=color)
            x += fnt.getlength(text)
        y += LINE
    if cursor and visible:
        draw.rectangle((x + 2, y - LINE + 3, x + 11, y - 3), fill=GRAY)
    return img


def pdf_frame(fnt) -> Image.Image:
    """The three pages of the highlighted copy, top part, side by side."""
    import pypdfium2 as pdfium

    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for i, dot in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + i * 22, 12, MARGIN + i * 22 + 12, 24), fill=dot)
    draw.text(
        (MARGIN + 80, 10), "lease.citepin.pdf: each claim highlighted where it really is", font=fnt, fill=GRAY
    )
    pdf = pdfium.PdfDocument(str(EXAMPLE / "lease.citepin.pdf"))
    gap = 14
    width = (WIDTH - 2 * MARGIN - 2 * gap) // 3
    crops = []
    for index in range(3):
        page = pdf[index].render(scale=2, draw_annots=True).to_pil()
        box = (int(page.width * 0.1), int(page.height * 0.07), int(page.width * 0.9), int(page.height * 0.42))
        crop = page.crop(box)
        crops.append(crop.resize((width, int(crop.height * width / crop.width)), Image.Resampling.LANCZOS))
    top = 44 + (HEIGHT - 44 - crops[0].height - 40) // 2
    for index, crop in enumerate(crops):
        x = MARGIN + index * (width + gap)
        img.paste(crop, (x, top))
        draw.text((x, top + crop.height + 10), f"page {index + 1}", font=fnt, fill=GRAY)
    legend = [("verified", (126, 211, 133)), ("close", (236, 196, 107)), ("wrong page", (110, 200, 230))]
    x = WIDTH - MARGIN - 330
    for label, color in legend:
        draw.rectangle((x, 13, x + 14, 27), fill=color)
        draw.text((x + 20, 10), label, font=fnt, fill=FG)
        x += 40 + int(fnt.getlength(label))
    return img


def main() -> None:
    (EXAMPLE / "lease.citepin.pdf").unlink(missing_ok=True)
    fnt = font()
    frames: list[Image.Image] = []
    durations: list[int] = []
    screen: list[list[Span]] = []

    def snap(cursor: bool, ms: int) -> None:
        frames.append(frame(screen, fnt, cursor))
        durations.append(ms)

    for shown, actual in DEMO:
        is_comment = shown.startswith("#")
        color = GRAY if is_comment else FG
        screen.append([("$ ", PROMPT)])
        snap(True, 400)
        step = 3
        for i in range(step, len(shown) + step, step):
            screen[-1] = [("$ ", PROMPT), (shown[:i], color)]
            snap(True, 35)
        snap(True, 300)
        if not is_comment:
            screen.extend(spans(line) for line in execute(shown, actual))
            screen.append([])
            snap(False, 7000 if "citepin" in shown else 4000)
    frames.append(pdf_frame(fnt))
    durations.append(6000)

    target = ROOT / "docs" / "demo.gif"
    target.parent.mkdir(exist_ok=True)
    palette = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette[0].save(
        target, save_all=True, append_images=palette[1:], duration=durations, loop=0, optimize=True
    )
    (EXAMPLE / "lease.citepin.pdf").unlink(missing_ok=True)
    print(f"{target} ({target.stat().st_size // 1024} KB, {len(frames)} frames)", file=sys.stderr)


if __name__ == "__main__":
    main()
