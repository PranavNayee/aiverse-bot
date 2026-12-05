"""Offline test suite for kids-bot (no API keys, no network calls, DRY_RUN=true).

Covers:
  - M1: config defaults, topics repeat avoidance & rotation, song_writer strict JSON + stub,
        safety_check originality & blocklist, music generation (WAV + word/line timings)
  - M2: procedural characters & cached cast sheets, procedural 16:9 scenes, 2.5D animation,
        bouncing captions, and final 1080p MP4 composition with audio within +/-10% of target.
  - M3: background removal cutout, IMAGE_PROVIDER=auto fail-fast fallback, ACE-Step import alignment,
        and valid Kaggle/Colab notebook JSON.
  - M4: 1280x720 thumbnail, kid-safe metadata JSON with madeForKids=true, publish_youtube DRY_RUN
        safety (history not written on dry run), full kids_main pipeline + resumable caching.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageDraw

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)

for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "HF_TOKEN", "POLLINATIONS_API_KEY",
          "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN",
          "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
    os.environ.pop(k, None)
os.environ["DRY_RUN"] = "true"
os.environ["KIDS_REVIEW_MODE"] = "auto"

import config as C           # noqa: E402
import topics              # noqa: E402
import song_writer         # noqa: E402
import safety_check        # noqa: E402
import music               # noqa: E402
import ai_images           # noqa: E402
import characters          # noqa: E402
import scenes              # noqa: E402
import publish_youtube     # noqa: E402
import calendar_plan       # noqa: E402
import kids_main           # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print(f"ok - {name}")


def run_offline_tests():
    # 1. Config safe defaults
    assert C.DRY_RUN is True, "DRY_RUN must default to True"
    assert C.REVIEW_MODE == "auto", "KIDS_REVIEW_MODE must default to auto for unattended posting"
    assert 60 <= C.KIDS_VIDEO_SECONDS <= 150
    ok("config safe defaults")

    with tempfile.TemporaryDirectory() as tmp:
        hist_path = os.path.join(tmp, "history.json")

        # 2. Topics picker, weekly series & repeat avoidance
        import datetime as dt
        mon_dt = dt.datetime(2026, 12, 7, 15, 0)   # Monday -> routines
        sun_dt = dt.datetime(2026, 12, 6, 8, 0)    # Sunday -> bedtime lullaby
        b_mon = topics.pick_topic(history_path=hist_path, seed=42, slot_dt=mon_dt)
        b_sun = topics.pick_topic(history_path=hist_path, seed=42, slot_dt=sun_dt)
        assert b_mon["topic"]["category"] == "routines"
        assert b_sun["topic"]["category"] == "bedtime" and b_sun["is_bedtime"] is True
        assert b_sun["melody_mode"] == "lullaby_c" and b_sun["tempo_bpm"] <= 78
        assert "no drums" in music.music_style_prompt({"tempo_bpm": 72}, b_sun)

        # Weekday 18:00 IST & Weekend 10:00 IST slot calculation
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(C.TIMEZONE)
        s_wkday = publish_youtube.next_kids_slot(dt.datetime(2026, 12, 7, 15, 30, tzinfo=tz))
        s_wkend = publish_youtube.next_kids_slot(dt.datetime(2026, 12, 6, 8, 0, tzinfo=tz))
        assert s_wkday.hour == 18 and s_wkday.minute == 0
        assert s_wkend.hour == 10 and s_wkend.minute == 0

        b1 = topics.pick_topic(history_path=hist_path, seed=42, slot_dt=mon_dt)
        topics.record_episode(
            {
                "topic_id": b1["topic"]["id"],
                "category": b1["topic"]["category"],
                "palette_name": b1["palette"]["name"],
                "melody_mode": b1["melody_mode"],
            },
            history_path=hist_path,
        )
        b2 = topics.pick_topic(history_path=hist_path, seed=42, slot_dt=mon_dt)
        assert b1["topic"]["id"] != b2["topic"]["id"], "Topics should avoid immediate repeats"
        assert b1["palette"]["name"] != b2["palette"]["name"], "Palette should rotate"
        assert b1["melody_mode"] != b2["melody_mode"], "Melody mode should rotate"
        assert 2 <= len(b1["cast"]) <= 3

        # Master calendar lookup & override (60-day plan)
        cal = calendar_plan.load()
        assert cal["videos"] == 60 and len(cal["days"]) == 60
        e1 = calendar_plan.entry_for("2026-12-07")
        assert e1["topic"]["title_hint"] == "Stretch Like a Bunny" and e1["language"] == "hinglish" and e1["post_time"] == "18:00"
        e_sun = calendar_plan.entry_for("2026-12-13")
        assert e_sun["topic"]["category"] == "bedtime" and e_sun["target_seconds"] == 150 and e_sun["post_time"] == "10:00"
        b_cal = topics.pick_topic(history_path=hist_path, override=calendar_plan.to_override(e1))
        assert b_cal["topic"]["id"] == e1["topic"]["id"] and b_cal["palette"]["name"] == e1["palette"]
        ok("topics weekly series, master calendar (60d) & variety rotation")

        # 3. Song writer stub & validation
        target_total = 60
        song = song_writer.write_song(b1, language="english", target_seconds=target_total, use_stub=True)
        assert 2 <= len(song["verses"]) <= 4
        chorus_sections = [s for s in song["sections"] if s["kind"] == "chorus"]
        assert len(chorus_sections) >= 2, "Chorus must appear at least twice"
        assert len(song["storyboard"]) >= 8
        for sc in song["storyboard"]:
            assert 1 <= len(sc["lines"]) <= 2
        import thumbnail as _th
        assert len(_th._short_title("One Two Three Four Five").split()) <= 3
        ok("song_writer schema (2+ verses, 3-word thumb) & stub")

        # 4. Safety check: approves original song, rejects copied rhyme & unsafe terms
        rep = safety_check.verify_song(song, use_llm=False)
        assert rep["approved"] is True, f"Original stub song unexpectedly rejected: {rep['issues']}"

        copied = json.loads(json.dumps(song))
        copied["storyboard"][0]["lines"] = ["Twinkle twinkle little star"]
        copied["sections"][0]["lines"][0] = "Twinkle twinkle little star"
        rep_copy = safety_check.verify_song(copied, use_llm=False)
        assert rep_copy["approved"] is False, "Copied nursery rhyme line must be rejected"

        unsafe = json.loads(json.dumps(song))
        unsafe["storyboard"][0]["lines"] = ["Buy CoComelon toys at http://example.com"]
        unsafe["sections"][0]["lines"][0] = "Buy CoComelon toys at http://example.com"
        rep_unsafe = safety_check.verify_song(unsafe, use_llm=False)
        assert rep_unsafe["approved"] is False, "Brand/URL line must be rejected"
        ok("safety_check originality & blocklist")

        # 5. M3 cutout + auto fallback + ACE-Step WAV alignment + notebook
        raw_char = os.path.join(tmp, "raw_test.png")
        cut_char = os.path.join(tmp, "cut_test.png")
        im_raw = Image.new("RGB", (200, 200), (255, 255, 255))
        ImageDraw.Draw(im_raw).ellipse((50, 50, 150, 150), fill=(120, 190, 250))
        im_raw.save(raw_char)
        _, bg_mode = ai_images.remove_background(raw_char, cut_char)
        im_cut = Image.open(cut_char).convert("RGBA")
        assert im_cut.getpixel((0, 0))[3] == 0
        assert im_cut.getpixel((im_cut.width // 2, im_cut.height // 2))[3] > 200

        auto_cast = characters.ensure_cast(b1["cast"], cast_dir=os.path.join(tmp, "auto_cast"), provider="hf")
        assert all(v["mode"] == "procedural" for v in auto_cast.values())

        nb_path = os.path.join(ROOT, "notebooks", "acestep_kids_song.ipynb")
        nb = json.load(open(nb_path, "r", encoding="utf-8"))
        assert len(nb.get("cells", [])) >= 3
        ok(f"M3 cutout ({bg_mode}), auto fallback & notebook")

        # 6. Full end-to-end kids_main pipeline (stub LLM, procedural characters, offline TTS bed, DRY_RUN=true)
        pipe_hist = os.path.join(tmp, "pipe_history.json")
        pipe_work = os.path.join(tmp, "work")
        pipe_cast = os.path.join(tmp, "pipe_cast")
        prev_img_prov = C.IMAGE_PROVIDER
        C.IMAGE_PROVIDER = "procedural"
        try:
            res = kids_main.run_pipeline(
                theme="bath time",
                dry_run=True,
                episode_id="ep_offline_test",
                target_seconds=target_total,
                language="english",
                use_stub=True,
                skip_telegram=True,
                history_path=pipe_hist,
                work_root=pipe_work,
                cast_dir=pipe_cast,
            )
        finally:
            C.IMAGE_PROVIDER = prev_img_prov

        # Verify WAV & timings
        wav_path = os.path.join(res["work_dir"], "song.wav")
        with wave.open(wav_path, "rb") as wf:
            assert wf.getframerate() == 44100 and wf.getnchannels() == 1

        # Verify ACE-Step WAV import alignment on generated WAV
        ace_dir = os.path.join(tmp, "ace_ep")
        os.makedirs(ace_dir, exist_ok=True)
        shutil.copyfile(wav_path, os.path.join(ace_dir, "acestep_song.wav"))
        ace_res = music.generate_song_audio(song, ace_dir, provider="acestep")
        assert ace_res["provider"] == "acestep"

        # Verify 1080p MP4 with audio within +/-10% of target
        vinfo = res["video_info"]
        assert vinfo["width"] == 1920 and vinfo["height"] == 1080, f"Expected 1080p, got {vinfo}"
        assert vinfo["has_audio"] is True
        assert abs(vinfo["duration"] - target_total) <= target_total * 0.10, (
            f"Final MP4 {vinfo['duration']:.2f}s not within +/-10% of {target_total}s"
        )
        ok(f"full pipeline 1080p MP4 ({vinfo['duration']:.1f}s, audio={vinfo['has_audio']})")

        # Verify 1280x720 thumbnail
        with Image.open(res["thumbnail"]) as th:
            assert th.size == (1280, 720), f"Expected 1280x720 thumbnail, got {th.size}"

        # Verify metadata JSON + hashtags + madeForKids flags + DRY_RUN history protection
        meta = json.load(open(res["metadata_path"], "r", encoding="utf-8"))
        assert meta["madeForKids"] is True
        assert meta["selfDeclaredMadeForKids"] is True
        assert meta["categoryId"] in ("27", "24")
        assert "#shorts" not in meta["title"].lower()
        assert len(meta.get("hashtags", [])) >= 4
        assert all(h.startswith("#") for h in meta["hashtags"])
        assert meta["hashtags"][0] in meta["description"]
        assert res["publish"]["status"] == "dry_run"
        assert res["publish"]["payload"]["madeForKids"] is True
        assert res["publish"]["payload"]["selfDeclaredMadeForKids"] is True
        assert not os.path.exists(pipe_hist), "History must NOT be written during DRY_RUN"
        assert publish_youtube.effective_review_mode(pipe_hist) == "auto"
        ok("thumbnail (1280x720), metadata (hashtags + madeForKids=true) & DRY_RUN safety")

        # Verify resumable per-step caching (second run reuses cached final.mp4 immediately)
        mtime_before = os.path.getmtime(res["final_mp4"])
        res2 = kids_main.run_pipeline(
            episode_id="ep_offline_test",
            dry_run=True,
            use_stub=True,
            skip_telegram=True,
            history_path=pipe_hist,
            work_root=pipe_work,
            cast_dir=pipe_cast,
        )
        assert os.path.getmtime(res2["final_mp4"]) == mtime_before
        ok("resumable per-step caching")

        # Verify publish_episode fails fast if approve mode is explicitly requested with invalid Telegram
        os.environ["YT_CLIENT_ID"] = "dummy"
        os.environ["YT_CLIENT_SECRET"] = "dummy"
        os.environ["YT_REFRESH_TOKEN"] = "dummy"
        prev_rev = C.REVIEW_MODE
        C.REVIEW_MODE = "approve"
        try:
            failed_fast = False
            try:
                publish_youtube.publish_episode(
                    res["final_mp4"], res["thumbnail"], meta, b1, song, res["work_dir"],
                    dry_run=False, history_path=pipe_hist, skip_telegram=True, wait=True,
                )
            except RuntimeError as e:
                failed_fast = "Telegram" in str(e)
            assert failed_fast, "publish_episode must fail fast when approve mode is enabled and Telegram is invalid"
        finally:
            C.REVIEW_MODE = prev_rev
            for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
                os.environ.pop(k, None)
        ok("publish_youtube auto mode & Telegram preflight fail-fast")


if __name__ == "__main__":
    run_offline_tests()
    print(f"\nAll {len(PASSED)} offline tests passed!")
