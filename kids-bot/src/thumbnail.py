"""Bright 1280x720 YouTube thumbnail generator for kids-bot."""
import os
from PIL import Image, ImageDraw

import config as C
import captions
import characters
from util import log

TW, TH = 1280, 720


def _short_title(title):
    words = [w for w in (title or "Happy Song").split() if w.strip()]
    return " ".join(words[:3])


def generate_thumbnail(song, scene_paths, cast_names, cast_map, palette, out_jpg):
    """Create a bright, high-contrast 1280x720 thumbnail: 1 big happy face, <=3-word title, yellow badge."""
    bg_path = next(iter(scene_paths.values()), None) if scene_paths else None
    if bg_path and os.path.exists(bg_path):
        im = Image.open(bg_path).convert("RGB").resize((TW, TH), Image.LANCZOS)
    else:
        im = Image.new("RGB", (TW, TH), palette["sky"])
        d0 = ImageDraw.Draw(im)
        d0.ellipse((-120, int(TH * 0.68), TW + 120, int(TH * 1.35)), fill=palette["ground"])

    overlay = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle((36, 36, TW - 36, TH - 36), radius=42, outline=(255, 255, 255, 235), width=10)
    od.rounded_rectangle((62, 118, 710, 585), radius=44, fill=(32, 38, 78, 185), outline=(255, 224, 96, 240), width=6)
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")

    # One big happy character featured prominently on the right
    lead_char = next((c for c in cast_names if c in cast_map), None) or next(iter(cast_map.keys()))
    characters.draw_character(
        im,
        lead_char,
        t=0.4,
        scene_t=0.4,
        talk=0.75,
        cx=985,
        cy=445,
        action="wave",
        scale=1.55,
        cast_info=cast_map.get(lead_char),
        offset=0.0,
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
