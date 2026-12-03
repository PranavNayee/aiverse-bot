"""2.5D cut-out animation renderer for kids-bot (1920x1080 @ 30fps, streamed into ffmpeg)."""
import math
import os
import subprocess
from PIL import Image, ImageDraw

import config as C
import characters
import captions
from util import log

W, H, FPS = C.WIDTH, C.HEIGHT, C.FPS
XFADE = 0.40


def _ease_out(p):
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def _parallax_crop(bg_im, st, dur, scene_idx):
    """Apply smooth alternating pan + subtle breathing zoom over the oversized scene background."""
    bw, bh = bg_im.size
    p = max(0.0, min(1.0, st / max(dur, 0.5)))
    zoom = 1.0 + 0.045 * (p if scene_idx % 2 == 0 else (1.0 - p))
    cw = W / zoom
    ch = H / zoom
    max_dx = max(0.0, bw - cw)
    max_dy = max(0.0, bh - ch)
    pan = p if scene_idx % 2 == 0 else (1.0 - p)
    x0 = max_dx * (0.18 + 0.64 * pan)
    y0 = max_dy * 0.45
    return bg_im.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def _draw_floating_sparkles(frame, t, palette, kind="star"):
    """Gentle slow-drifting pastel stars, music notes, or bubbles in the upper sky (no flashing)."""
    d = ImageDraw.Draw(frame, "RGBA")
    accent = palette.get("accent", (255, 210, 80))
    for i in range(6):
        cx = ((i * 340 + 120 + t * (16 + (i % 3) * 6)) % (W + 120)) - 60
        cy = 115 + (i % 3) * 62 + 14 * math.sin(math.tau * 0.35 * t + i)
        r = 12 + (i % 3) * 4
        if kind == "bubble":
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 72), outline=(255, 255, 255, 185), width=2)
            d.ellipse((cx - r * 0.5, cy - r * 0.5, cx - r * 0.15, cy - r * 0.15), fill=(255, 255, 255, 220))
        elif i % 3 == 1:
            # Cute floating eighth-note icon
            ncol = (255, 168, 198, 175) if i % 2 == 0 else (*accent[:3], 175)
            d.ellipse((cx - 10, cy + 4, cx + 6, cy + 16), fill=ncol)
            d.line([(cx + 5, cy + 10), (cx + 5, cy - 16), (cx + 18, cy - 11)], fill=ncol, width=4)
        else:
            pts = []
            for k in range(10):
                ang = math.radians(k * 36 - 90 + t * 18)
                rk = r if k % 2 == 0 else r * 0.45
                pts.append((cx + rk * math.cos(ang), cy + rk * math.sin(ang)))
            d.polygon(pts, fill=(*accent[:3], 140))


def _stage_positions(n_chars):
    if n_chars <= 1:
        return [(W * 0.5, 655, 1.18)]
    if n_chars == 2:
        return [(W * 0.35, 665, 1.12), (W * 0.65, 665, 1.12)]
    return [(W * 0.25, 675, 1.04), (W * 0.50, 650, 1.12), (W * 0.75, 675, 1.04)]


def render_song_video(song, timings, scene_paths, cast_map, palette, out_mp4, max_seconds=None):
    """Render the animated 1080p song segment piped directly into ffmpeg with timings['wav_path']."""
    scenes = timings["scenes"]
    audio_wav = timings["wav_path"]
    levels = timings["levels"]
    tempo_bpm = song.get("tempo_bpm", 96)

    full_dur = float(timings["duration"])
    total_dur = min(full_dur, float(max_seconds)) if max_seconds else full_dur
    n_frames = max(1, int(round(total_dur * FPS)))

    # Map scene_id -> storyboard metadata
    sb_map = {sc["scene_id"]: sc for sc in song["storyboard"]}
    bg_cache = {sid: Image.open(p).convert("RGB") for sid, p in scene_paths.items()}
    chunks = captions.make_caption_chunks(scenes)

    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", audio_wav,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(C.AUDIO_SR), "-ac", "2",
        "-t", f"{total_dur:.3f}",
        "-movflags", "+faststart",
        out_mp4,
    ]
    err_path = out_mp4 + ".err"
    errf = open(err_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)

    si = 0
    ci = 0
    prev_bg = None
    xfade_bg = None
    rc = -1

    try:
        for f in range(n_frames):
            t = f / FPS
            while si + 1 < len(scenes) and t >= scenes[si + 1]["start"]:
                si += 1
                xfade_bg = prev_bg

            sc_t = scenes[si]
            sb = sb_map.get(sc_t["scene_id"], song["storyboard"][min(si, len(song["storyboard"]) - 1)])
            st = max(0.0, t - sc_t["start"])

            bg_raw = bg_cache[sb["scene_id"]]
            bg_frame = _parallax_crop(bg_raw, st, sc_t["dur"], si)
            prev_bg = bg_frame

            if xfade_bg is not None and st < XFADE and si > 0:
                frame = Image.blend(xfade_bg, bg_frame, _ease_out(st / XFADE))
            else:
                xfade_bg = None
                frame = bg_frame.copy()

            float_kind = "bubble" if "bubble" in " ".join(sb.get("props", [])).lower() else "star"
            _draw_floating_sparkles(frame, t, palette, kind=float_kind)

            # Animated 2.5D character cast
            talk = float(levels[f]) if f < len(levels) else 0.0
            char_list = sb.get("characters") or list(cast_map.keys())[:2]
            char_list = [c for c in char_list if c in cast_map] or list(cast_map.keys())[:2]
            positions = _stage_positions(len(char_list))
            for idx, (cid, (cx, cy, sc_scale)) in enumerate(zip(char_list, positions)):
                # Lead character lip-syncs fully; companions smile/bob with subtle hum
                c_talk = talk if idx == 0 else talk * 0.25
                characters.draw_character(
                    frame,
                    cid,
                    t=t,
                    scene_t=st,
                    talk=c_talk,
                    cx=cx,
                    cy=cy,
                    action=sb.get("action", "bounce"),
                    scale=sc_scale,
                    cast_info=cast_map.get(cid),
                    offset=idx * 0.9,
                    tempo_bpm=tempo_bpm,
                )

            # Bouncing word-by-word captions
            while ci < len(chunks) and t > chunks[ci]["end"]:
                ci += 1
            cur_chunk = chunks[ci] if ci < len(chunks) and chunks[ci]["start"] <= t else None
            if cur_chunk is None and si == 0 and ci < len(chunks) and t < 0.8:
                cur_chunk = chunks[ci]
            captions.draw_captions(frame, cur_chunk, t, accent=(255, 224, 78))

            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        rc = proc.wait()
    except BrokenPipeError:
        rc = proc.wait()
    finally:
        errf.close()

    if rc != 0:
        msg = open(err_path, errors="ignore").read()[-800:]
        raise RuntimeError(f"ffmpeg animation render failed: {msg}")
    if os.path.exists(err_path):
        os.remove(err_path)
    log(f"Rendered animated song video: {out_mp4} ({total_dur:.1f}s @ {W}x{H})")
    return out_mp4
