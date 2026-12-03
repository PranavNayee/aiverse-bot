"""Original 2D cartoon cast generator and animator for kids-bot (cute baby-friendly storybook style).

Original characters (no resemblance to any existing channel):
  - pip_bunny : Pip, a chubby cream-white baby bunny with one floppy ear and sky-blue overalls
  - milo_bear : Milo, a round honey-caramel baby bear cub in a cozy mint sweater
  - tara_bird : Tara, a plump periwinkle-blue baby songbird with a buttercup tummy

Supports:
  - Procedural 2x supersampled plush/pastel vector sprites (articulated blink, eyebrows,
    singing tongue mouth, squash-and-stretch bounce, grounded floor shadow)
  - Cached PNG cast sheets in kids-bot/assets/cast/ (with M3 AI image + cutout hooks)
"""
import functools
import math
import os
from PIL import Image, ImageDraw

import config as C
from util import log

SS = 2
CW, CH = 360, 410
CHEEK = (255, 148, 176, 145)
CHEEK_INNER = (255, 182, 202, 165)
ARM_STEPS = 24

CAST_SPECS = {
    "pip_bunny": {
        "display_name": "Pip",
        "species": "bunny",
        "prompt": "chibi cute baby bunny wearing pastel sky-blue overalls with a tiny yellow star badge, soft plush 2D storybook cartoon, big glossy eyes, rosy cheeks, plain white background",
        "ink": (86, 70, 82, 255),
        "fur": (255, 250, 242, 255),
        "highlight": (255, 255, 255, 165),
        "shade": (240, 226, 212, 255),
        "ear_inner": (255, 192, 204, 255),
        "outfit": (132, 206, 250, 255),
        "outfit_shade": (106, 182, 232, 255),
        "accent": (255, 218, 96, 255),
        "iris": (92, 118, 172, 255),
    },
    "milo_bear": {
        "display_name": "Milo",
        "species": "bear",
        "prompt": "chibi cute round baby bear cub wearing a mint-green cozy sweater with a tiny yellow heart badge, soft plush 2D storybook cartoon, big glossy eyes, rosy cheeks, plain white background",
        "ink": (82, 58, 44, 255),
        "fur": (236, 186, 134, 255),
        "highlight": (252, 224, 188, 140),
        "shade": (208, 154, 102, 255),
        "ear_inner": (254, 228, 198, 255),
        "outfit": (136, 222, 186, 255),
        "outfit_shade": (106, 196, 158, 255),
        "accent": (255, 210, 104, 255),
        "iris": (110, 74, 52, 255),
    },
    "tara_bird": {
        "display_name": "Tara",
        "species": "bird",
        "prompt": "chibi cute plump baby periwinkle songbird with a buttercup-yellow tummy and coral feet, soft plush 2D storybook cartoon, big glossy eyes, rosy cheeks, plain white background",
        "ink": (68, 72, 114, 255),
        "fur": (162, 184, 248, 255),
        "highlight": (214, 226, 255, 150),
        "shade": (134, 156, 224, 255),
        "ear_inner": (255, 234, 148, 255),
        "outfit": (255, 234, 144, 255),
        "outfit_shade": (244, 212, 108, 255),
        "accent": (255, 156, 142, 255),
        "iris": (78, 86, 142, 255),
    },
}


def _p(*xy):
    return [v * SS for v in xy]


def _capsule(d, a, b, width, fill, outline):
    (x0, y0), (x1, y1) = a, b
    r = width / 2
    d.line(_p(x0, y0, x1, y1), fill=outline, width=int((width + 7) * SS))
    for x, y in (a, b):
        d.ellipse(_p(x - r - 3.5, y - r - 3.5, x + r + 3.5, y + r + 3.5), fill=outline)
    d.line(_p(x0, y0, x1, y1), fill=fill, width=int(width * SS))
    for x, y in (a, b):
        d.ellipse(_p(x - r, y - r, x + r, y + r), fill=fill)


def _draw_face(d, cx, cy, spec, mouth, blink, expr):
    ink = spec["ink"]
    species = spec["species"]

    # Expressive tiny curved eyebrows
    brow_lift = -5 if (expr == "surprised" or mouth >= 2) else (-2 if expr == "happy" else 0)
    for side in (-1, 1):
        bx = cx + side * 38
        by = cy - 28 + brow_lift
        d.arc(_p(bx - 12, by - 6, bx + 12, by + 8), 200, 340, fill=ink, width=3 * SS)

    # Big glossy kawaii baby eyes (wide-set, lower on face)
    for side in (-1, 1):
        ex = cx + side * 38
        ey = cy - 2
        if blink:
            d.arc(_p(ex - 16, ey - 8, ex + 16, ey + 12), 15, 165, fill=ink, width=5 * SS)
        elif expr == "happy":
            d.arc(_p(ex - 17, ey - 13, ex + 17, ey + 16), 195, 345, fill=ink, width=5 * SS)
        else:
            r = 19 if expr == "surprised" else 17
            # Outer dark pupil + soft iris ring + double sparkle catchlight
            d.ellipse(_p(ex - r, ey - r, ex + r, ey + r), fill=ink)
            d.arc(_p(ex - r + 2, ey - r + 2, ex + r - 2, ey + r - 2), 20, 160, fill=spec["iris"], width=3 * SS)
            d.ellipse(_p(ex - r * 0.58, ey - r * 0.62, ex + r * 0.08, ey + r * 0.04), fill=(255, 255, 255, 250))
            d.ellipse(_p(ex + r * 0.16, ey + r * 0.18, ex + r * 0.50, ey + r * 0.52), fill=(255, 255, 255, 220))

    # Soft layered rosy cheeks
    for side in (-1, 1):
        kx = cx + side * 56
        ky = cy + 20
        d.ellipse(_p(kx - 17, ky - 11, kx + 17, ky + 11), fill=CHEEK)
        d.ellipse(_p(kx - 10, ky - 6, kx + 10, ky + 6), fill=CHEEK_INNER)

    # Cute nose or rounded baby beak
    if species == "bunny":
        d.ellipse(_p(cx - 8, cy + 8, cx + 8, cy + 20), fill=(255, 148, 174, 255))
        d.ellipse(_p(cx - 4, cy + 10, cx + 1, cy + 14), fill=(255, 224, 232, 230))
    elif species == "bear":
        d.ellipse(_p(cx - 32, cy + 4, cx + 32, cy + 44), fill=spec["ear_inner"])
        d.ellipse(_p(cx - 12, cy + 8, cx + 12, cy + 23), fill=ink)
        d.ellipse(_p(cx - 6, cy + 10, cx, cy + 14), fill=(255, 255, 255, 170))
    elif species == "bird":
        open_px = mouth * 4
        d.chord(_p(cx - 16, cy + 5, cx + 16, cy + 24), 170, 10, fill=(255, 184, 78, 255), outline=ink, width=3 * SS)
        if open_px > 0:
            d.chord(_p(cx - 13, cy + 12, cx + 13, cy + 22 + open_px), 0, 180, fill=(244, 118, 134, 255), outline=ink, width=3 * SS)
        else:
            d.arc(_p(cx - 12, cy + 11, cx + 12, cy + 21), 15, 165, fill=ink, width=3 * SS)
        return

    # Mouth: sweet cat/baby smile when closed, round happy mouth + tongue when singing
    my = cy + 28
    if mouth <= 0:
        d.arc(_p(cx - 15, my - 10, cx, my + 7), 10, 170, fill=ink, width=4 * SS)
        d.arc(_p(cx, my - 10, cx + 15, my + 7), 10, 170, fill=ink, width=4 * SS)
    else:
        mw = 18 + mouth * 3.5
        mh = 10 + mouth * 5.0
        d.ellipse(_p(cx - mw / 2, my - mh / 2, cx + mw / 2, my + mh / 2), fill=(214, 78, 108, 255), outline=ink, width=3 * SS)
        d.chord(_p(cx - mw * 0.38, my - mh * 0.1, cx + mw * 0.38, my + mh * 0.55), 0, 180, fill=(255, 162, 184, 255))


@functools.lru_cache(maxsize=2048)
def procedural_sprite(char_id, mouth=0, blink=False, expr="normal", arm_q=0, scale=1.0):
    """Render a 2x supersampled plush baby-friendly transparent RGBA character sprite."""
    spec = CAST_SPECS.get(char_id, CAST_SPECS["pip_bunny"])
    ink = spec["ink"]
    im = Image.new("RGBA", (CW * SS, CH * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    cx = CW / 2
    ang_r = -25 + 150 * (arm_q / max(ARM_STEPS - 1, 1))
    ang_l = 205 - 35 * (arm_q / max(ARM_STEPS - 1, 1))

    # Bunny fluffy tail peeking out behind body
    if spec["species"] == "bunny":
        d.ellipse(_p(cx + 42, 310, cx + 82, 350), fill=spec["fur"], outline=ink, width=4 * SS)

    # Left chubby stubby arm/wing behind torso
    a_l = math.radians(ang_l)
    _capsule(d, (cx - 50, 274), (cx - 50 + 44 * math.cos(a_l), 274 - 44 * math.sin(a_l)), 28, spec["fur"], ink)

    # Chubby little feet / booties
    foot_col = spec["accent"] if spec["species"] == "bird" else spec["shade"]
    for fx in (cx - 32, cx + 32):
        d.ellipse(_p(fx - 25, 344, fx + 25, 380), fill=foot_col, outline=ink, width=4 * SS)
        if spec["species"] != "bird":
            d.ellipse(_p(fx - 12, 354, fx + 12, 370), fill=spec["ear_inner"])

    # Chubby baby torso (compact & round compared to big head)
    d.ellipse(_p(cx - 66, 240, cx + 66, 362), fill=spec["fur"], outline=ink, width=5 * SS)
    if spec["species"] == "bird":
        d.ellipse(_p(cx - 48, 256, cx + 48, 352), fill=spec["outfit"])
        d.ellipse(_p(cx - 34, 266, cx + 18, 306), fill=(255, 248, 200, 140))
    else:
        d.chord(_p(cx - 64, 246, cx + 64, 360), 348, 192, fill=spec["outfit"], outline=ink, width=4 * SS)
        # Cute overall straps & star/heart chest badge
        for sx in (cx - 34, cx + 22):
            d.rounded_rectangle(_p(sx, 244, sx + 14, 274), radius=6 * SS, fill=spec["outfit"], outline=ink, width=3 * SS)
        d.ellipse(_p(cx - 14, 290, cx + 14, 318), fill=spec["accent"], outline=ink, width=3 * SS)

    # Right chubby waving arm/wing in front
    a_r = math.radians(ang_r)
    _capsule(d, (cx + 50, 274), (cx + 50 + 46 * math.cos(a_r), 274 - 46 * math.sin(a_r)), 28, spec["fur"], ink)

    # Ears / feather tuft behind head
    if spec["species"] == "bunny":
        # Left tall ear, right gently floppy ear for irresistible baby charm
        d.ellipse(_p(cx - 58, 24, cx - 14, 134), fill=spec["fur"], outline=ink, width=5 * SS)
        d.ellipse(_p(cx - 46, 40, cx - 26, 120), fill=spec["ear_inner"])
        d.ellipse(_p(cx + 14, 42, cx + 62, 136), fill=spec["fur"], outline=ink, width=5 * SS)
        d.ellipse(_p(cx + 26, 56, cx + 50, 122), fill=spec["ear_inner"])
    elif spec["species"] == "bear":
        for side in (-1, 1):
            ex = cx + side * 66
            d.ellipse(_p(ex - 27, 74, ex + 27, 128), fill=spec["fur"], outline=ink, width=5 * SS)
            d.ellipse(_p(ex - 15, 86, ex + 15, 116), fill=spec["ear_inner"])
    elif spec["species"] == "bird":
        d.ellipse(_p(cx - 16, 60, cx + 10, 104), fill=spec["fur"], outline=ink, width=4 * SS)
        d.ellipse(_p(cx + 2, 68, cx + 26, 106), fill=spec["accent"], outline=ink, width=4 * SS)

    # Big cute round baby head (~55% of sprite visual weight)
    hy = 176
    d.ellipse(_p(cx - 90, hy - 80, cx + 90, hy + 78), fill=spec["fur"], outline=ink, width=5 * SS)
    # Soft plush forehead highlight
    d.ellipse(_p(cx - 54, hy - 68, cx + 22, hy - 34), fill=spec["highlight"])

    _draw_face(d, cx, hy + 6, spec, mouth, blink, expr)

    out_w = max(1, int(round(CW * scale)))
    out_h = max(1, int(round(CH * scale)))
    return im.resize((out_w, out_h), Image.LANCZOS)


def _blink_at(t, offset=0.0):
    period = 3.4
    k = (t + offset) % period
    n = int((t + offset) // period)
    if k < 0.13:
        return True
    return n % 3 == 1 and 0.28 < k < 0.38


def ensure_cast(cast_names, cast_dir=None, provider=None, seed=None):
    """Ensure cached base PNG sprites exist for the cast and return {char_id: {'path', 'mode'}}.

    When provider is auto|pollinations|hf, tries generating a consistent character sheet on a
    plain background using the fixed KIDS_STYLE_PROMPT + seed, removes its background into a
    cutout PNG, and caches it for reuse across episodes. Falls back cleanly to procedural sprites.
    """
    cdir = cast_dir or C.CAST_DIR
    os.makedirs(cdir, exist_ok=True)
    prov = (provider or C.IMAGE_PROVIDER or "auto").strip().lower()
    sd = C.KIDS_SEED if seed is None else int(seed)
    result = {}
    for idx, cid in enumerate(cast_names):
        cutout_path = os.path.join(cdir, f"{cid}_cutout.png")
        raw_path = os.path.join(cdir, f"{cid}_raw.png")
        proc_path = os.path.join(cdir, f"{cid}.png")

        if prov != "procedural":
            if os.path.exists(cutout_path) and os.path.getsize(cutout_path) > 4000:
                result[cid] = {"path": cutout_path, "mode": "cutout"}
                continue
            try:
                import ai_images
                spec = CAST_SPECS.get(cid, CAST_SPECS["pip_bunny"])
                prompt = f"{C.KIDS_STYLE_PROMPT}, {spec['prompt']}, isolated character, centered, plain white background"
                ai_images.generate_ai_image(prompt, raw_path, provider=prov, seed=sd + idx * 13, width=768, height=768)
                ai_images.remove_background(raw_path, cutout_path)
                result[cid] = {"path": cutout_path, "mode": "cutout"}
                log(f"Cached AI character cutout: {cutout_path}")
                continue
            except Exception as e:
                log(f"AI character fallback to procedural for {cid} ({e})")

        if not os.path.exists(proc_path):
            im = procedural_sprite(cid, mouth=0, blink=False, expr="happy", arm_q=16, scale=1.0)
            im.save(proc_path)
            log(f"Cached procedural character sheet: {proc_path}")
        result[cid] = {"path": proc_path, "mode": "procedural"}
    return result


@functools.lru_cache(maxsize=64)
def _load_cutout(path, scale_q):
    im = Image.open(path).convert("RGBA")
    k = min(CW / max(im.width, 1), CH / max(im.height, 1)) * (scale_q / 100.0)
    return im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)


def draw_character(frame, char_id, t, scene_t, talk, cx, cy, action="bounce", scale=1.0,
                   cast_info=None, offset=0.0, tempo_bpm=96):
    """Composite an animated squishy character + grounded floor shadow onto `frame` centred at (cx, cy)."""
    beat_hz = max(1.0, tempo_bpm / 60.0)
    phase = math.pi * beat_hz * t + offset
    hop_wave = abs(math.sin(phase))
    bob = 13.0 * hop_wave + 4.0 * talk
    sway_deg = 3.8 * math.sin(math.tau * 0.55 * t + offset)
    if action == "hop":
        bob += 18.0 * abs(math.sin(phase * 1.15))
    elif action == "sway":
        sway_deg = 6.5 * math.sin(math.tau * 0.7 * t + offset)

    # Gentle squash & stretch synced to the bounce
    stretch_y = 1.0 + 0.045 * math.sin(phase * 2.0)
    squash_x = 1.0 / math.sqrt(stretch_y)

    # Grounded soft floor shadow (shrinks gently when character hops up)
    shadow_scale = max(0.72, 1.0 - bob / 95.0)
    sw = int(95 * scale * shadow_scale)
    sh = int(20 * scale * shadow_scale)
    sy = int(cy + (CH * scale * 0.45))
    sd = ImageDraw.Draw(frame, "RGBA")
    sd.ellipse((cx - sw, sy - sh, cx + sw, sy + sh), fill=(54, 62, 88, 52))

    mode = (cast_info or {}).get("mode", "procedural")
    if mode == "cutout" and os.path.exists(cast_info.get("path", "")):
        base = _load_cutout(cast_info["path"], int(round(scale * 100)))
        im = base.resize(
            (max(1, int(base.width * squash_x)), max(1, int(base.height * stretch_y))),
            Image.BILINEAR,
        )
        if abs(sway_deg) > 0.3:
            im = im.rotate(sway_deg, resample=Image.BILINEAR, expand=True)
    else:
        if action in ("wave", "clap"):
            arm_val = 0.65 + 0.33 * (0.5 + 0.5 * math.sin(math.tau * 1.4 * t + offset))
        else:
            arm_val = 0.48 + 0.18 * math.sin(math.tau * 0.8 * t + offset) + 0.12 * talk
        arm_q = max(0, min(ARM_STEPS - 1, int(round(arm_val * (ARM_STEPS - 1)))))
        mouth = 0 if talk < 0.07 else min(4, 1 + int(talk * 4))
        expr = "happy" if (action in ("wave", "clap") or talk > 0.55) else "normal"
        im = procedural_sprite(char_id, mouth, _blink_at(t, offset), expr, arm_q, scale)
        im = im.resize(
            (max(1, int(im.width * squash_x)), max(1, int(im.height * stretch_y))),
            Image.BILINEAR,
        )
        if abs(sway_deg) > 0.4:
            im = im.rotate(sway_deg, resample=Image.BILINEAR, expand=True)

    x = int(round(cx - im.width / 2))
    y = int(round(cy - im.height / 2 - bob))
    frame.paste(im, (x, y), im)
