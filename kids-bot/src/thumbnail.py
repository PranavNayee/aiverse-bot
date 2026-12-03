"""Bright 1280x720 YouTube thumbnail generator for kids-bot."""
import os
from PIL import Image, ImageDraw

import config as C
import captions
import characters
from util import log

TW, TH = 1280, 720


def _short_title(title):
    words = [w for w in (title or "Happy Kids Song").split() if w.strip()]
    return " ".join(words[:5])


def generate_thumbnail(song, scene_paths, cast_names, cast_map, palette, out_jpg):
    """Create a bright, high-contrast 1280x720 thumbnail with characters and short title."""
    # Use the brightest daytime scene background as backdrop if available
    bg_path = next(iter(scene_paths.values()), None) if scene_paths else None
    if bg_path and os.path.exists(bg_path):
        im = Image.open(bg_path).convert("RGB").resize((TW, TH), Image.LANCZOS)
    else:
        im = Image.new("RGB", (TW, TH), palette["sky"])
        d0 = ImageDraw.Draw(im)
        d0.ellipse((-120, int(TH * 0.68), TW + 120, int(TH * 1.35)), fill=palette["ground"])

    # Soft sunlit radial wash on left side so title pops with high contrast
    overlay = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle((36, 36, TW - 36, TH - 36), radius=42, outline=(255, 255, 255, 235), width=10)
    od.rounded_rectangle((62, 118, 700, 580), radius=44, fill=(32, 38, 78, 178), outline=(255, 224, 96, 235), width=6)
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")

    # Place 1-2 adorable characters large on the right half
    show_chars = [c for c in cast_names if c in cast_map][:2] or list(cast_map.keys())[:2]
    positions = [(985, 430, 1.35)] if len(show_chars) == 1 else [(840, 445, 1.08), (1085, 430, 1.12)]
    for idx, (cid, (cx, cy, sc)) in enumerate(zip(show_chars, positions)):
        characters.draw_character(
            im,
            cid,
            t=0.4,
            scene_t=0.4,
            talk=0.6 if idx == 0 else 0.0,
            cx=cx,
            cy=cy,
            action="wave",
            scale=sc,
            cast_info=cast_map.get(cid),
            offset=idx * 0.5,
        )

    # Channel badge + big high-contrast short title on the left card
    d = ImageDraw.Draw(im, "RGBA")
    f_badge = captions.get_font(30)
    d.rounded_rectangle((94, 146, 368, 202), radius=28, fill=(255, 214, 78, 255))
    d.text((231, 174), C.CHANNEL_NAME.upper(), font=f_badge, fill=(38, 38, 66, 255), anchor="mm")

    short = _short_title(song.get("title", ""))
    words = short.split()
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [short]
    lines = [ln for ln in lines if ln]

    f_title = captions.get_font(86 if max(len(l) for l in lines) <= 12 else 72)
    y_start = 315 if len(lines) == 2 else 375
    for idx, ln in enumerate(lines):
        col = (255, 228, 88, 255) if idx == 0 else (255, 255, 255, 255)
        d.text(
            (381, y_start + idx * 108),
            ln,
            font=f_title,
            fill=col,
            anchor="mm",
            stroke_width=8,
            stroke_fill=(24, 26, 52),
        )

    os.makedirs(os.path.dirname(os.path.abspath(out_jpg)), exist_ok=True)
    im.save(out_jpg, quality=94)
    log(f"Generated 1280x720 thumbnail: {out_jpg}")
    return out_jpg
