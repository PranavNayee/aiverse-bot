"""Final video composer for kids-bot: 2s intro + animated song + 4s outro, -14 LUFS mix.
Reuses Sheru-bot/stitch.py ffmpeg/ffprobe verification and segment stitching patterns."""
import math
import os
import shutil
import subprocess
from PIL import Image, ImageDraw

import config as C
import captions
import characters
import music
from util import ensure_cartoon_src, log

ensure_cartoon_src()
import soundtrack  # noqa: E402

W, H, FPS = C.WIDTH, C.HEIGHT, C.FPS


def _require(tool):
    if shutil.which(tool) is None:
        raise RuntimeError(f"'{tool}' not found on PATH; install ffmpeg.")


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-600:]}")
    return r


def probe_video(path):
    """Return {'duration': float, 'width': int, 'height': int, 'has_audio': bool} via ffprobe."""
    _require("ffprobe")
    r = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height",
            "-of", "json", path,
        ],
        capture_output=True, text=True, check=True,
    )
    import json
    info = json.loads(r.stdout)
    dur = float((info.get("format") or {}).get("duration") or 0.0)
    v_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    a_streams = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    vw = int(v_streams[0].get("width", 0)) if v_streams else 0
    vh = int(v_streams[0].get("height", 0)) if v_streams else 0
    return {"duration": dur, "width": vw, "height": vh, "has_audio": len(a_streams) > 0}


def _render_card_clip(seconds, draw_fn, chime_kind, melody_mode, out_mp4, tmp_dir):
    wav_path = os.path.join(tmp_dir, f"{chime_kind}.wav")
    pcm = music.synth_chime(seconds, kind=chime_kind, melody_mode=melody_mode, sr=C.AUDIO_SR)
    soundtrack.write_wav(wav_path, pcm, C.AUDIO_SR)

    n_frames = max(1, int(round(seconds * FPS)))
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", wav_path,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(C.AUDIO_SR), "-ac", "2",
        "-t", f"{seconds:.3f}",
        out_mp4,
    ]
    err_path = out_mp4 + ".err"
    errf = open(err_path, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)
    rc = -1
    try:
        for f in range(n_frames):
            frame = draw_fn(f / FPS, seconds)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        rc = proc.wait()
    except BrokenPipeError:
        rc = proc.wait()
    finally:
        errf.close()
    if rc != 0:
        raise RuntimeError(f"ffmpeg card render failed: {open(err_path, errors='ignore').read()[-600:]}")
    if os.path.exists(err_path):
        os.remove(err_path)
    return out_mp4


def _card_base(palette):
    sky = palette["sky"]
    im = Image.new("RGB", (W, H), sky)
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse((-180, int(H * 0.72), W + 180, int(H * 1.32)), fill=palette["ground"])
    d.rounded_rectangle((100, 76, W - 100, H - 76), radius=58, fill=(255, 255, 255, 224), outline=(*palette["accent"][:3], 255), width=8)
    # Soft pastel polka dots in card corners
    dot_cols = [(255, 188, 206, 170), (255, 228, 140, 170), (174, 228, 212, 170), (192, 206, 255, 170)]
    for i, (dx, dy) in enumerate(((175, 145), (235, 185), (W - 175, 145), (W - 235, 185), (185, H - 150), (W - 185, H - 150))):
        d.ellipse((dx - 16, dy - 16, dx + 16, dy + 16), fill=dot_cols[i % len(dot_cols)])
    return im


def _make_intro(title, cast_names, cast_map, palette, melody_mode, out_mp4, tmp_dir):
    base = _card_base(palette)
    f_brand = captions.get_font(42)
    f_title = captions.get_font(86)

    def draw(t, dur):
        frame = base.copy()
        d = ImageDraw.Draw(frame, "RGBA")
        # Channel pill
        d.rounded_rectangle((W // 2 - 220, 145, W // 2 + 220, 225), radius=40, fill=(*palette["accent"][:3], 255))
        d.text((W // 2, 185), C.CHANNEL_NAME, font=f_brand, fill=(44, 42, 68, 255), anchor="mm")
        # Song title with gentle spring pop
        pop = min(1.0, t / 0.35)
        y_off = (1.0 - (1.0 - pop) ** 3)
        d.text((W // 2, 340 + (1.0 - y_off) * 24), title, font=f_title, fill=(44, 42, 68, 255), anchor="mm")
        # Smiling cast waving hello
        xs = [W * 0.38, W * 0.62] if len(cast_names) <= 2 else [W * 0.30, W * 0.50, W * 0.70]
        for i, cid in enumerate(cast_names[:len(xs)]):
            characters.draw_character(frame, cid, t=t, scene_t=t, talk=0.0, cx=xs[i], cy=670,
                                      action="wave", scale=0.95, cast_info=cast_map.get(cid), offset=i * 0.6)
        return frame

    return _render_card_clip(C.INTRO_SECONDS, draw, "intro", melody_mode, out_mp4, tmp_dir)


def _make_outro(cast_names, cast_map, palette, melody_mode, out_mp4, tmp_dir):
    base = _card_base(palette)
    f_head = captions.get_font(74)
    f_sub = captions.get_font(42)
    f_btn = captions.get_font(46)

    def draw(t, dur):
        frame = base.copy()
        d = ImageDraw.Draw(frame, "RGBA")
        d.text((W // 2, 235), "Great Singing Today!", font=f_head, fill=(44, 42, 68, 255), anchor="mm")
        d.text((W // 2, 315), f"Subscribe to {C.CHANNEL_NAME} for more gentle songs", font=f_sub, fill=(84, 88, 120, 255), anchor="mm")
        pulse = 1.0 + 0.03 * math.sin(math.tau * 1.1 * t)
        bw, bh = 380 * pulse, 92 * pulse
        d.rounded_rectangle((W // 2 - bw / 2, 855 - bh / 2, W // 2 + bw / 2, 855 + bh / 2),
                            radius=46, fill=(244, 114, 134, 255), outline=(44, 42, 68, 255), width=5)
        d.text((W // 2, 855), "SUBSCRIBE", font=f_btn, fill=(255, 255, 255, 255), anchor="mm")

        xs = [W * 0.38, W * 0.62] if len(cast_names) <= 2 else [W * 0.30, W * 0.50, W * 0.70]
        for i, cid in enumerate(cast_names[:len(xs)]):
            characters.draw_character(frame, cid, t=t, scene_t=t, talk=0.0, cx=xs[i], cy=595,
                                      action="wave", scale=0.90, cast_info=cast_map.get(cid), offset=i * 0.7)
        return frame

    return _render_card_clip(C.OUTRO_SECONDS, draw, "outro", melody_mode, out_mp4, tmp_dir)


def compose_final_video(song, song_mp4, cast_names, cast_map, palette, melody_mode, out_mp4, work_dir):
    """Assemble intro (2s) + animated song + outro (4s) and normalize audio to -14 LUFS."""
    _require("ffmpeg")
    _require("ffprobe")
    os.makedirs(work_dir, exist_ok=True)
    comp_tmp = os.path.join(work_dir, "compose_tmp")
    os.makedirs(comp_tmp, exist_ok=True)

    intro_mp4 = _make_intro(song["title"], cast_names, cast_map, palette, melody_mode,
                            os.path.join(comp_tmp, "intro.mp4"), comp_tmp)
    outro_mp4 = _make_outro(cast_names, cast_map, palette, melody_mode,
                            os.path.join(comp_tmp, "outro.mp4"), comp_tmp)

    list_txt = os.path.join(comp_tmp, "list.txt")
    with open(list_txt, "w", encoding="utf-8") as f:
        for p in (intro_mp4, song_mp4, outro_mp4):
            f.write(f"file '{os.path.abspath(p)}'\n")

    joined = os.path.join(comp_tmp, "joined.mp4")
    _run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", list_txt,
        "-c", "copy", joined,
    ])

    # Normalize final mix to ~-14 LUFS with stereo AAC 44.1 kHz
    os.makedirs(os.path.dirname(os.path.abspath(out_mp4)), exist_ok=True)
    _run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", joined,
        "-c:v", "copy",
        "-af", f"loudnorm=I={C.TARGET_LUFS}:TP=-1.5:LRA=11,aresample={C.AUDIO_SR}",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(C.AUDIO_SR), "-ac", "2",
        "-movflags", "+faststart",
        out_mp4,
    ])

    info = probe_video(out_mp4)
    log(f"Final composed video: {out_mp4} ({info['duration']:.2f}s, {info['width']}x{info['height']}, audio={info['has_audio']})")
    return info
