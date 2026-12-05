"""Background scene generator and cache for kids-bot (16:9 warm baby-friendly picture-book scenes)."""
import math
import os
import random
from PIL import Image, ImageDraw

import config as C
from util import log

# Slightly larger than 1920x1080 so subtle parallax pan/zoom never clips edges
BG_W = int(C.WIDTH * 1.08)
BG_H = int(C.HEIGHT * 1.08)


def _lerp_col(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def _detect_setting(prompt_text):
    p = (prompt_text or "").lower()
    if any(w in p for w in ("bath", "tub", "bubble", "soap", "wash")):
        return "bath"
    if any(w in p for w in ("night", "moon", "bed", "sleep", "lullaby")):
        return "night"
    if any(w in p for w in ("pond", "duck", "water", "rain", "puddle")):
        return "pond"
    if any(w in p for w in ("brush", "teeth", "morning", "mirror")):
        return "morning_room"
    return "meadow"


def _draw_smiling_sun(d, sx, sy):
    # Soft warm sunbeams & glowing rings
    for i in range(12):
        ang = math.tau * i / 12
        x0, y0 = sx + 96 * math.cos(ang), sy + 96 * math.sin(ang)
        x1, y1 = sx + 124 * math.cos(ang), sy + 124 * math.sin(ang)
        d.line([(x0, y0), (x1, y1)], fill=(255, 224, 114, 180), width=10)
    for r, al in ((165, 34), (122, 68), (84, 255)):
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(255, 228, 118, al))
    # Cute baby-friendly face on the sun
    ink = (146, 98, 42, 220)
    for side in (-1, 1):
        d.arc((sx + side * 24 - 10, sy - 14, sx + side * 24 + 10, sy + 2), 195, 345, fill=ink, width=4)
        d.ellipse((sx + side * 34 - 10, sy + 4, sx + side * 34 + 10, sy + 18), fill=(255, 166, 154, 160))
    d.arc((sx - 14, sy + 4, sx + 14, sy + 24), 15, 165, fill=ink, width=4)


def _draw_cloud(d, cx, cy, s=1.0, col=(255, 255, 255, 232), smiling=False):
    for dx, dy, rx, ry in ((-58, 10, 44, 32), (0, -8, 56, 42), (60, 12, 42, 30), (0, 22, 92, 28)):
        d.ellipse((cx + dx * s - rx * s, cy + dy * s - ry * s, cx + dx * s + rx * s, cy + dy * s + ry * s), fill=col)
    if smiling:
        ink = (120, 134, 164, 210)
        for side in (-1, 1):
            d.ellipse((cx + side * 20 * s - 4 * s, cy + 2 * s - 4 * s, cx + side * 20 * s + 4 * s, cy + 2 * s + 4 * s), fill=ink)
            d.ellipse((cx + side * 30 * s - 8 * s, cy + 10 * s - 5 * s, cx + side * 30 * s + 8 * s, cy + 10 * s + 5 * s), fill=(255, 182, 198, 145))
        d.arc((cx - 10 * s, cy + 6 * s, cx + 10 * s, cy + 18 * s), 15, 165, fill=ink, width=max(2, int(3 * s)))


def _draw_prop(d, prop, cx, cy, s=1.0, accent=(255, 190, 80)):
    p = prop.lower()
    if p in ("star", "stars"):
        pts = []
        for i in range(10):
            ang = math.radians(i * 36 - 90)
            r = (32 if i % 2 == 0 else 15) * s
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=(255, 226, 112, 238), outline=(228, 174, 54, 255))
    elif p in ("bubble", "bubbles"):
        r = 36 * s
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(224, 248, 255, 120), outline=(255, 255, 255, 235), width=4)
        d.arc((cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4), 210, 320, fill=(255, 194, 230, 185), width=4)
        d.ellipse((cx - r * 0.55, cy - r * 0.55, cx - r * 0.14, cy - r * 0.14), fill=(255, 255, 255, 235))
    elif p in ("flower", "flowers"):
        d.line([(cx, cy + 10 * s), (cx, cy + 44 * s)], fill=(96, 176, 108, 255), width=max(3, int(5 * s)))
        petal_col = random.Random(int(cx + cy)).choice([(255, 174, 204, 245), (188, 176, 255, 245), (255, 200, 142, 245)])
        for k in range(5):
            a = math.tau * k / 5
            px, py = cx + 22 * s * math.cos(a), cy + 22 * s * math.sin(a)
            d.ellipse((px - 14 * s, py - 14 * s, px + 14 * s, py + 14 * s), fill=petal_col)
        d.ellipse((cx - 13 * s, cy - 13 * s, cx + 13 * s, cy + 13 * s), fill=(255, 224, 96, 255))
    else:
        r = 26 * s
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*accent[:3], 210), outline=(255, 255, 255, 225), width=3)


def _draw_rubber_duck(d, cx, cy, s=1.0):
    ink = (130, 92, 44, 255)
    d.ellipse((cx - 44 * s, cy - 12 * s, cx + 44 * s, cy + 38 * s), fill=(255, 226, 94, 255), outline=ink, width=4)
    d.ellipse((cx - 48 * s, cy - 48 * s, cx + 8 * s, cy + 6 * s), fill=(255, 226, 94, 255), outline=ink, width=4)
    d.polygon([(cx - 56 * s, cy - 22 * s), (cx - 42 * s, cy - 28 * s), (cx - 42 * s, cy - 14 * s)], fill=(255, 160, 74, 255), outline=ink)
    d.ellipse((cx - 32 * s, cy - 30 * s, cx - 22 * s, cy - 20 * s), fill=ink)
    d.ellipse((cx - 30 * s, cy - 28 * s, cx - 26 * s, cy - 24 * s), fill=(255, 255, 255, 240))


def _render_procedural_bg(scene_spec, palette, out_path, seed=42):
    rng = random.Random(seed + int(scene_spec.get("scene_id", 1)) * 17)
    setting = _detect_setting(scene_spec.get("visual_prompt", "") + " " + " ".join(scene_spec.get("props", [])))
    sky_top = palette["sky"]
    sky_bot = (254, 252, 244) if setting != "night" else (66, 78, 142)
    if setting == "night":
        sky_top = (42, 54, 110)

    im = Image.new("RGB", (BG_W, BG_H), sky_top)
    px = im.load()
    for y in range(BG_H):
        col = _lerp_col(sky_top, sky_bot, y / max(BG_H - 1, 1))
        for x in range(BG_W):
            px[x, y] = col

    d = ImageDraw.Draw(im, "RGBA")

    if setting == "night":
        for _ in range(30):
            sx, sy = rng.randint(80, BG_W - 80), rng.randint(60, int(BG_H * 0.56))
            _draw_prop(d, "star", sx, sy, s=rng.uniform(0.42, 0.85))
        mx, my = BG_W - 290, 200
        d.ellipse((mx - 88, my - 88, mx + 88, my + 88), fill=(255, 244, 180, 255))
        d.ellipse((mx - 52, my - 98, mx + 108, my + 66), fill=(*sky_top, 255))
        d.ellipse((mx - 42, my + 8, mx - 24, my + 20), fill=(255, 174, 188, 160))
    else:
        sx, sy = rng.choice([250, BG_W - 270]), 185
        _draw_smiling_sun(d, sx, sy)
        for ci in range(4):
            _draw_cloud(
                d,
                260 + ci * 470 + rng.randint(-50, 50),
                rng.randint(120, 265),
                rng.uniform(0.95, 1.32),
                smiling=(ci == 1),
            )

    gcol = palette["ground"]
    if setting == "bath":
        # Pastel tile wall + cheerful polka-dot border + bubble tub + tiny toy duck
        for ty in range(int(BG_H * 0.42), BG_H, 120):
            d.line([(0, ty), (BG_W, ty)], fill=(255, 255, 255, 110), width=4)
        for tx in range(0, BG_W, 180):
            d.line([(tx, int(BG_H * 0.42)), (tx, BG_H)], fill=(255, 255, 255, 85), width=4)
        d.rounded_rectangle((110, BG_H - 375, BG_W - 110, BG_H + 80), radius=130, fill=(255, 255, 255, 244), outline=(172, 214, 236, 255), width=10)
        d.rounded_rectangle((150, BG_H - 332, BG_W - 150, BG_H + 60), radius=100, fill=(176, 234, 252, 235))
        # Fluffy foam mounds along tub rim
        for fx in range(210, BG_W - 180, 130):
            r = rng.randint(42, 62)
            d.ellipse((fx - r, BG_H - 355 - r // 2, fx + r, BG_H - 355 + r), fill=(255, 255, 255, 235))
        _draw_rubber_duck(d, BG_W - 310, BG_H - 330, s=1.05)
        for _ in range(20):
            _draw_prop(d, "bubble", rng.randint(120, BG_W - 120), rng.randint(140, BG_H - 220), s=rng.uniform(0.65, 1.5))
    elif setting == "morning_room":
        # Cozy pastel nursery wall + bunting flags + sunny window + soft rug
        d.rectangle((0, int(BG_H * 0.64), BG_W, BG_H), fill=(246, 214, 174, 255))
        d.ellipse((BG_W // 2 - 460, int(BG_H * 0.72), BG_W // 2 + 460, int(BG_H * 0.96)), fill=(255, 236, 206, 245), outline=(255, 184, 152, 255), width=10)
        wx, wy = BG_W // 2, 330
        d.rounded_rectangle((wx - 245, wy - 170, wx + 245, wy + 170), radius=46, fill=(202, 240, 255, 240), outline=(255, 255, 255, 255), width=14)
        d.line([(wx, wy - 170), (wx, wy + 170)], fill=(255, 255, 255, 255), width=10)
        d.line([(wx - 245, wy), (wx + 245, wy)], fill=(255, 255, 255, 255), width=10)
        # Cute pastel bunting triangles along top corners
        bunt_cols = [(255, 178, 198, 230), (255, 224, 132, 230), (168, 226, 208, 230)]
        for bi in range(12):
            bx = 90 + bi * 165
            d.polygon([(bx, 18), (bx + 90, 18), (bx + 45, 76)], fill=bunt_cols[bi % len(bunt_cols)])
    else:
        # Soft rolling storybook hills + wildflowers + rounded pastel trees
        d.ellipse((-260, int(BG_H * 0.56), int(BG_W * 0.62), int(BG_H * 1.18)), fill=_lerp_col(gcol, (255, 255, 255), 0.28))
        d.ellipse((int(BG_W * 0.36), int(BG_H * 0.54), BG_W + 280, int(BG_H * 1.22)), fill=_lerp_col(gcol, (255, 255, 255), 0.16))
        d.ellipse((-200, int(BG_H * 0.68), BG_W + 200, int(BG_H * 1.35)), fill=gcol)
        if setting == "pond":
            d.ellipse((BG_W // 2 - 430, int(BG_H * 0.72), BG_W // 2 + 430, int(BG_H * 0.96)), fill=(154, 222, 248, 245), outline=(224, 248, 255, 255), width=8)
            _draw_rubber_duck(d, BG_W // 2 + 240, int(BG_H * 0.78), s=0.95)
        for tx in (165, BG_W - 185):
            d.rounded_rectangle((tx - 22, int(BG_H * 0.56), tx + 22, int(BG_H * 0.74)), radius=14, fill=(176, 130, 96, 255))
            d.ellipse((tx - 98, int(BG_H * 0.42), tx + 98, int(BG_H * 0.62)), fill=_lerp_col(gcol, (48, 146, 82), 0.32))
            d.ellipse((tx - 68, int(BG_H * 0.44), tx + 20, int(BG_H * 0.54)), fill=(214, 246, 206, 90))
        # Cute little wildflowers across the foreground grass
        for fx in range(140, BG_W - 100, 210):
            _draw_prop(d, "flower", fx + rng.randint(-35, 35), int(BG_H * 0.78) + rng.randint(-18, 26), s=rng.uniform(0.65, 0.9))

    # Subtle scene props near edges so stage center stays clear
    for i, prop in enumerate((scene_spec.get("props") or [])[:4]):
        px_pos = 210 + i * 480 + rng.randint(-45, 45)
        py_pos = int(BG_H * 0.75) + rng.randint(-25, 35)
        _draw_prop(d, prop, min(BG_W - 120, max(120, px_pos)), py_pos, s=1.0, accent=palette["accent"])

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    im.save(out_path, quality=92)
    return out_path


def generate_scenes(song, palette, work_dir, provider=None, seed=42):
    """Ensure cached background PNGs exist for every storyboard scene. Returns {scene_id: path}.
    Tries free AI image provider (Pollinations/HF FLUX.1-schnell) when configured, failing fast
    to procedural storybook backgrounds if unreachable or disabled."""
    scenes_dir = os.path.join(work_dir, "scenes")
    os.makedirs(scenes_dir, exist_ok=True)
    prov = (provider or C.IMAGE_PROVIDER or "auto").strip().lower()
    sd = C.KIDS_SEED if seed is None else int(seed)
    out = {}
    ai_disabled = prov == "procedural"
    ai_count = 0

    for sc in song["storyboard"]:
        sid = sc["scene_id"]
        path = os.path.join(scenes_dir, f"scene_{sid:02d}.png")
        if os.path.exists(path) and os.path.getsize(path) > 10_000:
            out[sid] = path
            continue
        if not ai_disabled:
            try:
                import ai_images
                raw_path = os.path.join(scenes_dir, f"scene_{sid:02d}_raw.png")
                prompt = (
                    f"{C.KIDS_STYLE_PROMPT}, {sc['visual_prompt']}, empty background stage without characters, "
                    f"wide 16:9 composition, palette {palette['name']}"
                )
                ai_images.generate_ai_image(prompt, raw_path, provider=prov, seed=sd + sid, width=1280, height=720)
                im = Image.open(raw_path).convert("RGB").resize((BG_W, BG_H), Image.LANCZOS)
                im.save(path, quality=92)
                out[sid] = path
                ai_count += 1
                continue
            except Exception as e:
                log(f"AI scene {sid} fallback to procedural ({e})")
                ai_disabled = True  # fail-fast: don't hammer unreachable/rate-limited endpoint 18x
        _render_procedural_bg(sc, palette, path, seed=sd)
        out[sid] = path

    log(f"Prepared {len(out)} scene backgrounds (ai={ai_count}, procedural={len(out) - ai_count})")
    return out
