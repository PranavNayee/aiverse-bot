"""Big, bright, bouncing word-by-word lyric captions in a kid-friendly font (1920x1080)."""
import functools
import math
import os
import re
from PIL import Image, ImageDraw, ImageFont

import config as C

_FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Kohinoor.ttc",
]


@functools.lru_cache(maxsize=64)
def get_font(size, hindi=False):
    size = max(12, int(size))
    paths = list(_FONT_PATHS)
    if hindi:
        paths = [p for p in paths if "Devanagari" in p or "Kohinoor" in p] + paths
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def _has_devanagari(text):
    return bool(re.search(r"[\u0900-\u097F]", text or ""))


def make_caption_chunks(scenes):
    """Build one clean caption chunk per scene line/phrase from music timings."""
    chunks = []
    for sc in scenes:
        ws = sc.get("words") or []
        if not ws:
            continue
        # Group into chunks of <= 6 words or <= 38 chars so every word fits comfortably on one 1080p line
        cur = []
        for w in ws:
            cand = " ".join(x[2] for x in cur + [w])
            if cur and (len(cur) >= 6 or len(cand) > 38):
                chunks.append(cur)
                cur = []
            cur.append(w)
        if cur:
            chunks.append(cur)

    out = []
    for i, c in enumerate(chunks):
        nxt = chunks[i + 1][0][0] if i + 1 < len(chunks) else c[-1][1] + 0.5
        out.append({
            "start": max(0.0, c[0][0] - 0.08),
            "end": min(nxt - 0.02, c[-1][1] + 0.65),
            "words": c,
        })
    return out


@functools.lru_cache(maxsize=512)
def _layout_chunk(texts_tuple, base_size=56):
    hindi = any(_has_devanagari(t) for t in texts_tuple)
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    max_w = C.WIDTH - 240
    for size in range(base_size, 34, -4):
        f = get_font(size, hindi=hindi)
        sp = d.textlength(" ", font=f) + 8
        widths = [d.textlength(w, font=f) * 1.06 for w in texts_tuple]
        total_w = sum(widths) + sp * max(len(texts_tuple) - 1, 0)
        if total_w <= max_w:
            return f, size, sp, tuple(widths), total_w
    f = get_font(34, hindi=hindi)
    sp = d.textlength(" ", font=f) + 8
    widths = [d.textlength(w, font=f) * 1.06 for w in texts_tuple]
    return f, 34, sp, tuple(widths), sum(widths) + sp * max(len(texts_tuple) - 1, 0)


def draw_captions(frame, chunk, t, accent=(255, 212, 74), cy=945):
    """Draw a soft rounded caption pill with big bouncing word-by-word highlights."""
    if not chunk:
        return
    words = chunk["words"]
    if not words:
        return

    texts = tuple(w[2] for w in words)
    f, size, sp, widths, total_w = _layout_chunk(texts)
    hindi = any(_has_devanagari(x) for x in texts)

    # Gentle entrance lift (no flashing)
    age = max(0.0, t - chunk["start"])
    enter = min(1.0, age / 0.16)
    lift_y = (1.0 - (1.0 - enter) ** 3)

    d = ImageDraw.Draw(frame, "RGBA")
    pad_x, pad_y = 48, 24
    x0 = (C.WIDTH - total_w) / 2 - pad_x
    x1 = (C.WIDTH + total_w) / 2 + pad_x
    y0 = cy - size * 0.72 - pad_y + (1.0 - lift_y) * 14
    y1 = cy + size * 0.72 + pad_y + (1.0 - lift_y) * 14

    # Soft navy-indigo pill backdrop for high readability on bright pastel scenes
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=38,
        fill=(32, 38, 76, 195),
        outline=(255, 255, 255, 190),
        width=4,
    )

    x = (C.WIDTH - total_w) / 2
    base_y = cy + (1.0 - lift_y) * 14
    for i, (ws, we, word_txt) in enumerate(words):
        ww = widths[i]
        active = ws <= t <= we + 0.06
        spoken = t > we + 0.06
        if active:
            prog = min(1.0, max(0.0, (t - ws) / max(we - ws, 0.12)))
            bounce = math.sin(math.pi * prog) * 12.0
            wf = get_font(int(size * 1.14), hindi=hindi)
            col = (*accent[:3], 255)
            wy = base_y - bounce
            cx_w = x + ww / 2
            d.text((cx_w, wy), word_txt, font=wf, fill=col, anchor="mm", stroke_width=6, stroke_fill=(28, 30, 58))
        else:
            col = (255, 255, 255, 255) if spoken else (228, 234, 255, 220)
            d.text((x + ww / 2, base_y), word_txt, font=f, fill=col, anchor="mm", stroke_width=5, stroke_fill=(28, 30, 58))
        x += ww + sp
