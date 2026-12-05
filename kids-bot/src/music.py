"""Song audio & word-timestamp generator for kids-bot.

Fallback chain (MUSIC_PROVIDER=auto|acestep|tts_bed):
  1. acestep  - Optional open-source lyrics-to-song model (MIT / Apache-2.0) via imported
                Kaggle/Colab WAV or local/remote ACE-Step endpoint.
  2. tts_bed  - Pure-NumPy cheerful toddler instrumental bed + slow, cheerful Edge TTS
                sung-style vocals with exact WordBoundary timestamps (reusing voice.py
                and soundtrack.py). Includes a deterministic offline chime-guide fallback
                if Edge TTS is unreachable without internet.
"""
import os
import random
import subprocess
import numpy as np
import requests

import config as C
from util import ensure_cartoon_src, log, write_json

ensure_cartoon_src()
import soundtrack  # noqa: E402
import voice       # noqa: E402

SR = C.AUDIO_SR

# Original cheerful toddler song presets (key MIDI root, chord progression, verse/chorus motifs)
_MODES = {
    "bounce_c": {
        "root": 60,  # C4
        "chords": [[60, 64, 67], [67, 71, 74], [57, 60, 64], [65, 69, 72]],  # C G Am F
        "verse": [0, 2, 4, 2, 7, 4, 2, 0],
        "chorus": [4, 7, 9, 7, 4, 2, 4, 0],
    },
    "skip_f": {
        "root": 65,  # F4
        "chords": [[65, 69, 72], [60, 64, 67], [62, 65, 69], [58, 62, 65]],  # F C Dm Bb
        "verse": [0, 4, 7, 4, 5, 4, 2, 0],
        "chorus": [7, 9, 12, 9, 7, 5, 4, 0],
    },
    "bell_g": {
        "root": 67,  # G4
        "chords": [[67, 71, 74], [62, 66, 69], [64, 67, 71], [60, 64, 67]],  # G D Em C
        "verse": [0, 2, 4, 7, 4, 2, 0, 2],
        "chorus": [7, 4, 7, 9, 7, 4, 2, 0],
    },
    "waltz_c": {
        "root": 60,
        "chords": [[60, 64, 67], [65, 69, 72], [67, 71, 74], [60, 64, 67]],  # C F G C
        "verse": [0, 4, 2, 5, 4, 2, 0, 4],
        "chorus": [12, 9, 7, 4, 5, 4, 2, 0],
    },
    "marimba_d": {
        "root": 62,  # D4
        "chords": [[62, 66, 69], [69, 73, 76], [59, 62, 66], [67, 71, 74]],  # D A Bm G
        "verse": [0, 2, 4, 2, 0, 4, 7, 4],
        "chorus": [7, 9, 7, 4, 5, 4, 2, 0],
    },
    "lullaby_c": {
        "root": 60,  # C4 (very slow, soft music-box + harp, no drums)
        "chords": [[60, 64, 67], [65, 69, 72], [57, 60, 64], [67, 71, 74]],
        "verse": [0, 4, 7, 4, 5, 4, 2, 0],
        "chorus": [7, 4, 5, 4, 2, 0, 4, 0],
    },
}

CATEGORY_MUSIC_PROMPTS = {
    "routines": "cheerful acoustic ukulele, light marimba, gentle hand claps",
    "numbers": "bouncy wooden xylophone, soft acoustic bass, bright bells",
    "abc": "playful glockenspiel, cheerful acoustic guitar, gentle hand claps",
    "colours": "bright sunny marimba, warm acoustic piano, soft ukulele",
    "animals": "happy acoustic guitar, bouncy pizzicato strings, playful flute",
    "emotions": "warm acoustic piano, gentle kalimba, soft acoustic guitar",
    "manners": "friendly acoustic ukulele, soft marimba, warm bells",
    "bedtime": "soft lullaby for toddlers, very slow, music box, soft harp, warm piano, gentle humming, no drums",
}


def music_style_prompt(song, topic_bundle=None):
    """Build Sunny Sprouts music-style prompt (for ACE-Step singing generation)."""
    bpm = int(song.get("tempo_bpm") or 96)
    cat = ((topic_bundle or {}).get("topic") or {}).get("category", "routines")
    is_bed = bool((topic_bundle or {}).get("is_bedtime")) or cat == "bedtime" or song.get("mood") == "calm_lullaby"
    if is_bed:
        return CATEGORY_MUSIC_PROMPTS["bedtime"]
    base = CATEGORY_MUSIC_PROMPTS.get(cat, CATEGORY_MUSIC_PROMPTS["routines"])
    return f"{base}, {bpm} bpm, clear friendly singing vocals, major key"


def _midi_hz(m):
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def synth_kids_bed(seconds, scene_spans, tempo_bpm=96, melody_mode="bounce_c", seed=42, sr=SR):
    """Synthesize a bright, gentle, 100% original toddler instrumental arrangement."""
    mode = _MODES.get(melody_mode, _MODES["bounce_c"])
    rng = random.Random(seed)
    n = int(round(seconds * sr))
    out = np.zeros(n, dtype=np.float32)
    beat = 60.0 / max(76, min(116, int(tempo_bpm)))
    bar = beat * 4.0

    # 1. Warm chord pad + gentle ukulele-like plucks + round bass per bar
    n_bars = int(seconds / bar) + 2
    chords = mode["chords"]
    for b in range(n_bars):
        chord = chords[b % len(chords)]
        t0 = b * bar
        if t0 >= seconds:
            break
        # Bass root + fifth on beats 1 and 3
        for beat_off, note_idx in ((0, 0), (2, 2)):
            st = int((t0 + beat_off * beat) * sr)
            if st >= n:
                break
            ln = min(int(beat * 1.4 * sr), n - st)
            tt = np.arange(ln, dtype=np.float32) / sr
            f = _midi_hz(chord[note_idx] - 24)
            env = np.minimum(1.0, tt / 0.02) * np.exp(-tt * 3.2)
            out[st:st + ln] += 0.085 * (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)) * env

        # Soft chord plucks on all 4 beats (8 eighth-note subdivisions with gentle swing)
        for sub in range(8):
            st = int((t0 + sub * beat * 0.5) * sr)
            if st >= n:
                break
            ln = min(int(0.45 * sr), n - st)
            tt = np.arange(ln, dtype=np.float32) / sr
            amp = 0.032 if sub % 2 == 0 else 0.020
            m = chord[sub % len(chord)]
            f = _midi_hz(m)
            env = np.minimum(1.0, tt / 0.008) * np.exp(-tt * 7.5)
            out[st:st + ln] += amp * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * env

        # Gentle woodblock/shaker tick on beats 2 & 4 (omitted for slow lullabies / bedtime)
        if melody_mode != "lullaby_c" and int(tempo_bpm) > 78:
            for beat_off in (1, 3):
                st = int((t0 + beat_off * beat) * sr)
                if st >= n:
                    break
                ln = min(int(0.055 * sr), n - st)
                tt = np.arange(ln, dtype=np.float32) / sr
                f = 880.0 + rng.uniform(-30, 30)
                out[st:st + ln] += 0.018 * np.sin(2 * np.pi * f * tt) * np.exp(-tt * 65.0)

    # 2. Playful glockenspiel/marimba melody following verse vs chorus sections
    root = mode["root"] + 12
    for sc in scene_spans:
        is_chorus = "chorus" in str(sc.get("section", "")).lower()
        motif = mode["chorus"] if is_chorus else mode["verse"]
        sc_start, sc_end = sc["start"], sc["end"]
        step = beat * 0.5
        t_cur = sc_start
        idx = 0
        while t_cur < sc_end - 0.12:
            st = int(t_cur * sr)
            if st >= n:
                break
            semi = motif[idx % len(motif)]
            f = _midi_hz(root + semi)
            ln = min(int(0.55 * sr), n - st)
            tt = np.arange(ln, dtype=np.float32) / sr
            env = np.minimum(1.0, tt / 0.006) * np.exp(-tt * 6.0)
            tone = np.sin(2 * np.pi * f * tt) + 0.22 * np.sin(6 * np.pi * f * tt)
            out[st:st + ln] += (0.048 if is_chorus else 0.036) * tone * env
            t_cur += step
            idx += 1

    # Gentle fade in/out
    fade = min(int(0.5 * sr), n // 6)
    if fade > 0:
        out[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return out


def _offline_vocal_clip(text, out_wav, dur_hint, seed=42):
    """Deterministic gentle melodic chime-guide clip when Edge TTS is offline/stubbed."""
    words = text.split()
    dur = max(2.2, min(4.8, max(dur_hint * 0.8, 0.42 * max(len(words), 1) + 0.4)))
    n = int(round(dur * SR))
    x = np.zeros(n, dtype=np.float32)
    scale = [0, 2, 4, 7, 9, 7, 4, 2]
    rng = random.Random(seed)
    ws = voice.estimate_words(text, dur)
    for i, (a, b, _) in enumerate(ws):
        s0 = max(0, int(a * SR))
        s1 = min(n, int(b * SR))
        if s1 <= s0:
            continue
        tt = np.arange(s1 - s0, dtype=np.float32) / SR
        midi = 72 + scale[(i + rng.randint(0, 1)) % len(scale)]
        f = _midi_hz(midi)
        env = np.minimum(1.0, tt / 0.02) * np.minimum(1.0, (tt[-1] - tt + 0.02) / 0.04)
        # Soft vowel-like harmonic blend
        sig = 0.65 * np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt) + 0.1 * np.sin(6 * np.pi * f * tt)
        x[s0:s1] += 0.26 * sig * env
    soundtrack.write_wav(out_wav, x, SR)
    return out_wav, dur, ws


def _edge_vocal_clip(text, language, out_path):
    """Synthesize cheerful slow Edge TTS narration and return (path, duration, word_timings)."""
    spk = language if language in C.KIDS_VOICES else "english"
    spoken = voice.synth(text, spk, out_path)
    d = voice.duration(out_path)
    return out_path, d, voice.align(text, spoken, d)


def _scale_clip_speed(in_path, out_wav, factor):
    """Adjust clip speed with ffmpeg atempo (keeps pitch natural)."""
    factor = max(0.85, min(1.25, float(factor)))
    if abs(factor - 1.0) < 0.02:
        x = soundtrack.load_pcm(in_path, sr=SR)
        soundtrack.write_wav(out_wav, x, SR)
        return out_wav, len(x) / SR
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", in_path, "-filter:a", f"atempo={factor:.4f}",
         "-ar", str(SR), "-ac", "1", out_wav],
        check=True,
    )
    x = soundtrack.load_pcm(out_wav, sr=SR)
    return out_wav, len(x) / SR


def _lip_sync_levels(voice_wave, total_seconds, fps=C.FPS):
    hop = SR / fps
    frames = int(round(total_seconds * fps))
    lv = np.zeros(frames, dtype=np.float32)
    for f in range(frames):
        a, b = int(f * hop), int((f + 1) * hop)
        seg = voice_wave[a:b]
        lv[f] = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
    ref = np.percentile(lv[lv > 0.005], 85) if np.any(lv > 0.005) else 1.0
    lv = np.clip(lv / (ref + 1e-6), 0.0, 1.0)
    out = np.zeros_like(lv)
    for i in range(len(lv)):
        prev = out[i - 1] if i else 0.0
        out[i] = lv[i] if lv[i] > prev else prev * 0.6 + lv[i] * 0.4
    return [round(float(v), 4) for v in out]


def _load_optional_cc0_bed(seconds, music_dir):
    """Load a user-supplied CC0/royalty-free instrumental file from assets/music if present."""
    if not music_dir or not os.path.isdir(music_dir):
        return None
    exts = (".wav", ".mp3", ".m4a", ".ogg")
    files = sorted(
        os.path.join(music_dir, f) for f in os.listdir(music_dir) if f.lower().endswith(exts)
    )
    if not files:
        return None
    n = int(round(seconds * SR))
    try:
        x = soundtrack.load_pcm(files[0], sr=SR)
        if len(x) < n:
            x = np.tile(x, n // max(len(x), 1) + 1)
        x = x[:n]
        rms = float(np.sqrt(np.mean(x ** 2))) + 1e-6
        x = x / rms * 0.065
        fade = min(int(0.5 * SR), n // 6)
        if fade > 0:
            x[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
            x[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
        log(f"Loaded CC0 instrumental bed: {os.path.basename(files[0])}")
        return x
    except Exception as e:
        log(f"CC0 music file skipped ({e}); using synthesized kids bed")
        return None


def _polish_vocals(pcm):
    """Add gentle warmth and subtle stereo-like shimmer (chorus delay) so TTS sounds sweeter."""
    if len(pcm) < int(0.05 * SR):
        return pcm
    delay_s = int(0.014 * SR)
    delayed = np.zeros_like(pcm)
    delayed[delay_s:] = pcm[:-delay_s] * 0.18
    return np.clip(pcm + delayed, -0.98, 0.98)


def synth_chime(seconds=2.0, kind="intro", melody_mode="bounce_c", sr=SR):
    """Synthesize a gentle 2s intro or 4s outro bell/marimba cadence for compose.py."""
    mode = _MODES.get(melody_mode, _MODES["bounce_c"])
    n = int(round(seconds * sr))
    out = np.zeros(n, dtype=np.float32)
    notes = [0, 4, 7, 12] if kind == "intro" else [12, 9, 7, 4, 0]
    step = (seconds * 0.72) / max(len(notes), 1)
    for i, semi in enumerate(notes):
        st = int((0.12 + i * step) * sr)
        if st >= n:
            break
        ln = min(int(0.8 * sr), n - st)
        tt = np.arange(ln, dtype=np.float32) / sr
        f = _midi_hz(mode["root"] + 12 + semi)
        env = np.minimum(1.0, tt / 0.008) * np.exp(-tt * 4.5)
        out[st:st + ln] += 0.14 * (np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)) * env
    fade = min(int(0.25 * sr), n // 6)
    if fade > 0:
        out[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return out


def _build_tts_bed(song, work_dir, melody_mode="bounce_c", seed=42, allow_offline_fallback=True, force_offline_tts=False):
    """Build full song.wav + timings using Edge TTS (or offline guide) + synthesized kids bed."""
    os.makedirs(work_dir, exist_ok=True)
    storyboard = song["storyboard"]
    language = song.get("language", C.KIDS_LANGUAGE)
    target_song_secs = max(48.0, float(song.get("target_seconds") or C.KIDS_VIDEO_SECONDS) - C.INTRO_SECONDS - C.OUTRO_SECONDS)

    # Synthesize each scene's 1-2 lines
    raw_clips = []
    use_offline = force_offline_tts
    for idx, sc in enumerate(storyboard):
        line_text = " ".join(sc["lines"])
        clip_mp3 = os.path.join(work_dir, f"vocal_{idx:02d}.mp3")
        clip_wav = os.path.join(work_dir, f"vocal_{idx:02d}.wav")
        if not use_offline:
            try:
                p, d, ws = _edge_vocal_clip(line_text, language, clip_mp3)
                raw_clips.append((p, d, ws, line_text, sc))
                continue
            except Exception as e:
                if not allow_offline_fallback:
                    raise
                log(f"Edge TTS unavailable ({e}); switching remaining clips to offline guide voice")
                use_offline = True
        p, d, ws = _offline_vocal_clip(line_text, clip_wav, sc.get("duration_hint_sec", 4.0), seed=seed + idx)
        raw_clips.append((p, d, ws, line_text, sc))

    # Fit pacing so every scene gets 3.0-5.2s and total song lands near target_song_secs
    raw_total = sum(max(3.2, c[1] + 0.55) for c in raw_clips)
    pace_ratio = raw_total / target_song_secs if target_song_secs > 0 else 1.0
    # Adjust speed slightly if needed (within 0.90..1.15) to hit target duration cleanly
    speed_factor = max(0.90, min(1.15, pace_ratio)) if abs(pace_ratio - 1.0) > 0.08 else 1.0

    adjusted = []
    for idx, (p, d, ws, line_text, sc) in enumerate(raw_clips):
        adj_wav = os.path.join(work_dir, f"vocal_adj_{idx:02d}.wav")
        _, new_d = _scale_clip_speed(p, adj_wav, speed_factor)
        new_ws = [(a / speed_factor, b / speed_factor, w) for a, b, w in ws]
        # Give each scene breathing room for the melody (at least 3.1s, or vocal + pause)
        base_slot = max(3.1, new_d + 0.55)
        adjusted.append((adj_wav, new_d, new_ws, base_slot, sc))

    sum_slots = sum(x[3] for x in adjusted)
    extra_per_scene = (target_song_secs - sum_slots) / len(adjusted) if adjusted else 0.0

    scene_spans = []
    all_words = []
    clip_paths = []
    clip_starts = []
    cur_t = 0.0

    for adj_wav, new_d, new_ws, base_slot, sc in adjusted:
        slot_dur = max(new_d + 0.25, min(5.5, base_slot + extra_per_scene))
        # Center/slight-lead vocal in the scene slot so melody shines
        lead = min(0.25, max(0.08, (slot_dur - new_d) * 0.3))
        v_start = cur_t + lead
        clip_paths.append(adj_wav)
        clip_starts.append(v_start)

        sc_words = []
        for wa, wb, wt in new_ws:
            gw = (round(v_start + wa, 3), round(v_start + wb, 3), wt)
            all_words.append(gw)
            sc_words.append(gw)

        scene_spans.append({
            "scene_id": sc["scene_id"],
            "section": sc["section"],
            "lines": sc["lines"],
            "start": round(cur_t, 3),
            "end": round(cur_t + slot_dur, 3),
            "dur": round(slot_dur, 3),
            "words": sc_words,
        })
        cur_t += slot_dur

    total_song_dur = cur_t
    n = int(round(total_song_dur * SR))
    voice_mix = np.zeros(n, dtype=np.float32)
    for cp, st in zip(clip_paths, clip_starts):
        pcm = soundtrack.load_pcm(cp, sr=SR)
        s0 = int(round(st * SR))
        s1 = min(n, s0 + len(pcm))
        if s1 > s0:
            voice_mix[s0:s1] += pcm[:s1 - s0]

    voice_mix = _polish_vocals(voice_mix)
    music_dir = os.path.join(C.ASSETS_DIR, "music")
    bed = _load_optional_cc0_bed(total_song_dur, music_dir)
    if bed is None:
        bed = synth_kids_bed(
            total_song_dur,
            scene_spans,
            tempo_bpm=song.get("tempo_bpm", 96),
            melody_mode=melody_mode,
            seed=seed,
            sr=SR,
        )
    bed = np.pad(bed, (0, max(0, n - len(bed))))[:n]

    # Smooth ducking under vocals while keeping melody lively in gaps
    env = soundtrack._smooth(np.abs(voice_mix), int(0.22 * SR))
    ref = np.percentile(env[env > 1e-4], 90) if np.any(env > 1e-4) else 1.0
    duck = 1.0 - 0.55 * np.clip(env / (ref + 1e-6), 0.0, 1.0)
    mix = voice_mix * 0.92 + bed * duck

    peak = float(np.max(np.abs(mix))) or 1.0
    if peak > 0.94:
        mix *= 0.94 / peak

    song_wav = os.path.join(work_dir, "song.wav")
    soundtrack.write_wav(song_wav, mix, SR)
    levels = _lip_sync_levels(voice_mix, total_song_dur, fps=C.FPS)

    return {
        "wav_path": song_wav,
        "duration": round(total_song_dur, 3),
        "provider": "offline_guide_bed" if use_offline else "edge_tts_bed",
        "melody_mode": melody_mode,
        "scenes": scene_spans,
        "words": all_words,
        "levels": levels,
    }


def _find_acestep_wav(song, work_dir):
    candidates = [
        os.path.join(work_dir, "acestep_song.wav"),
        C.KIDS_ACESTEP_WAV,
    ]
    if C.KIDS_ACESTEP_DIR and song.get("theme"):
        candidates.append(os.path.join(C.KIDS_ACESTEP_DIR, f"{song['theme']}.wav"))
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return None


def _align_to_existing_wav(song, wav_path, work_dir):
    """Align storyboard lines & words to a pre-generated ACE-Step WAV (uses faster-whisper if installed, else energy guide)."""
    pcm = soundtrack.load_pcm(wav_path, sr=SR)
    total_dur = len(pcm) / SR
    out_wav = os.path.join(work_dir, "song.wav")
    if os.path.abspath(wav_path) != os.path.abspath(out_wav):
        soundtrack.write_wav(out_wav, pcm, SR)

    storyboard = song["storyboard"]
    hints = [float(sc.get("duration_hint_sec") or 4.0) for sc in storyboard]
    hint_sum = sum(hints) or 1.0

    # Energy-guided boundary refinement when no word timestamps are available
    hop = int(0.02 * SR)
    env = np.array([float(np.sqrt(np.mean(pcm[i:i + hop] ** 2))) for i in range(0, max(len(pcm) - hop, 1), hop)])
    low_energy_times = [i * 0.02 for i, v in enumerate(env) if v < np.percentile(env, 25)] if len(env) else []

    # Try optional faster-whisper word alignment if installed
    whisper_words = None
    try:
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(out_wav, word_timestamps=True)
        whisper_words = [(w.start, w.end, w.word.strip()) for s in segs for w in (s.words or []) if w.word.strip()]
    except Exception:
        whisper_words = None

    scene_spans = []
    all_words = []
    cur_t = 0.0
    for idx, (sc, h) in enumerate(zip(storyboard, hints)):
        if idx == len(storyboard) - 1:
            end_t = total_dur
        else:
            nominal_end = cur_t + total_dur * (h / hint_sum)
            near = [t for t in low_energy_times if abs(t - nominal_end) <= 0.45 and t > cur_t + 1.5]
            end_t = min(near, key=lambda t: abs(t - nominal_end)) if near else nominal_end
        dur = max(1.0, end_t - cur_t)
        text = " ".join(sc["lines"])
        if whisper_words:
            seg_ws = [
                (max(0.0, a - cur_t), min(dur, b - cur_t), w)
                for a, b, w in whisper_words
                if b > cur_t and a < cur_t + dur
            ]
            ws = voice.align(text, seg_ws, dur) if seg_ws else voice.estimate_words(text, dur)
        else:
            ws = voice.estimate_words(text, dur)
        sc_words = [(round(cur_t + a, 3), round(cur_t + b, 3), wt) for a, b, wt in ws]
        all_words.extend(sc_words)
        scene_spans.append({
            "scene_id": sc["scene_id"],
            "section": sc["section"],
            "lines": sc["lines"],
            "start": round(cur_t, 3),
            "end": round(cur_t + dur, 3),
            "dur": round(dur, 3),
            "words": sc_words,
        })
        cur_t += dur

    levels = _lip_sync_levels(pcm, total_dur, fps=C.FPS)
    return {
        "wav_path": out_wav,
        "duration": round(total_dur, 3),
        "provider": "acestep",
        "melody_mode": "acestep",
        "scenes": scene_spans,
        "words": all_words,
        "levels": levels,
    }


def _try_acestep(song, work_dir):
    """Try imported ACE-Step WAV or optional remote/local ACE-Step endpoint (Apache-2.0 / MIT)."""
    wav = _find_acestep_wav(song, work_dir)
    if wav:
        log(f"Using imported ACE-Step song: {wav}")
        return _align_to_existing_wav(song, wav, work_dir)

    if C.KIDS_ACESTEP_URL:
        lyrics = "\n".join(ln for sec in song["sections"] for ln in sec["lines"])
        payload = {
            "prompt": music_style_prompt(song),
            "lyrics": lyrics,
            "audio_duration": float(song.get("target_seconds") or C.KIDS_VIDEO_SECONDS) - C.INTRO_SECONDS - C.OUTRO_SECONDS,
        }
        r = requests.post(C.KIDS_ACESTEP_URL.rstrip("/") + "/generate", json=payload, timeout=(10, 300))
        if r.status_code != 200:
            raise RuntimeError(f"ACE-Step endpoint returned {r.status_code}")
        dest = os.path.join(work_dir, "acestep_song.wav")
        with open(dest, "wb") as f:
            f.write(r.content)
        return _align_to_existing_wav(song, dest, work_dir)

    raise RuntimeError("ACE-Step not configured locally (no acestep_song.wav and no KIDS_ACESTEP_URL)")


def generate_song_audio(song, work_dir, melody_mode="bounce_c", seed=42, provider=None,
                        allow_offline_fallback=True, force_offline_tts=False):
    """Generate song.wav + word/line timestamps + lip-sync levels using configured fallback chain."""
    os.makedirs(work_dir, exist_ok=True)
    want = (provider or C.MUSIC_PROVIDER or "auto").strip().lower()
    if want == "acestep":
        order = ["acestep", "tts_bed"]
    elif want == "tts_bed":
        order = ["tts_bed"]
    else:
        order = ["acestep", "tts_bed"]

    errors = []
    for prov in order:
        try:
            if prov == "acestep":
                res = _try_acestep(song, work_dir)
            else:
                res = _build_tts_bed(
                    song,
                    work_dir,
                    melody_mode=melody_mode,
                    seed=seed,
                    allow_offline_fallback=allow_offline_fallback,
                    force_offline_tts=force_offline_tts,
                )
            timings_path = os.path.join(work_dir, "timings.json")
            write_json(timings_path, {
                "provider": res["provider"],
                "melody_mode": res["melody_mode"],
                "duration": res["duration"],
                "scenes": res["scenes"],
                "words": res["words"],
                "levels": res["levels"],
            })
            res["timings_path"] = timings_path
            log(f"Music ready via {res['provider']} ({res['duration']:.1f}s, {len(res['words'])} words)")
            return res
        except Exception as e:
            errors.append(f"{prov}: {e}")
            log(f"Music provider {prov} skipped: {e}")

    raise RuntimeError("All music providers failed: " + " | ".join(errors))
