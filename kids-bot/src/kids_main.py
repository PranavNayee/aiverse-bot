"""One-command orchestrator for kids-bot with resumable per-step caching in kids-bot/work/<episode_id>/."""
import argparse
import datetime as dt
import os
import re

import config as C
import topics
import song_writer
import music
import characters
import scenes
import animate
import compose
import thumbnail
import metadata
import publish_youtube
import calendar_plan
from util import log, read_json, write_json


def _make_episode_id(topic_id):
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^a-z0-9_]+", "_", (topic_id or "song").lower()).strip("_")[:28]
    return f"{stamp}_{slug}"


def run_pipeline(
    theme=None,
    dry_run=None,
    episode_id=None,
    target_seconds=None,
    language=None,
    use_stub=False,
    stop_after="all",
    force=False,
    skip_telegram=False,
    force_approve=False,
    post_now=False,
    wait_publish=False,
    history_path=None,
    work_root=None,
    cast_dir=None,
    override=None,
):
    """Run the full kids-bot pipeline with resumable step caching."""
    is_dry = C.DRY_RUN if dry_run is None else bool(dry_run)
    lang = (language or C.KIDS_LANGUAGE).strip().lower()
    target = max(60, min(150, int(target_seconds or C.KIDS_VIDEO_SECONDS)))
    wroot = work_root or C.WORK_DIR
    hpath = history_path or C.HISTORY_FILE
    cdir = cast_dir or C.CAST_DIR

    # Sync shared history from Supabase if configured so topic rotation spans CI runs
    hist = publish_youtube.load_shared_history(hpath)
    done_keys = {e.get("slot") for e in hist.get("episodes", []) if e.get("slot")}
    target_slot = publish_youtube.next_kids_slot(done_keys=done_keys)
    if os.environ.get("KIDS_SCHEDULED", "").lower() == "true" and not is_dry:
        import slots as _slots
        today_slot = _slots.now().date().isoformat()
        if today_slot in done_keys:
            log(f"Slot {today_slot} already published today; exiting cleanly.")
            return {"status": "already_posted_today", "slot": today_slot}

    # 1. Topic (resumable, aligned to master calendar override or Sunny Sprouts weekly series)
    if episode_id:
        ep_dir = os.path.join(wroot, episode_id)
        topic_file = os.path.join(ep_dir, "topic.json")
        topic_bundle = read_json(topic_file) if (not force and os.path.exists(topic_file)) else None
        if topic_bundle is None:
            topic_bundle = topics.pick_topic(theme=theme, history_path=hpath, slot_dt=target_slot, override=override)
            os.makedirs(ep_dir, exist_ok=True)
            write_json(topic_file, topic_bundle)
    else:
        topic_bundle = topics.pick_topic(theme=theme, history_path=hpath, slot_dt=target_slot, override=override)
        episode_id = _make_episode_id(topic_bundle["topic"]["id"])
        ep_dir = os.path.join(wroot, episode_id)
        os.makedirs(ep_dir, exist_ok=True)
        write_json(os.path.join(ep_dir, "topic.json"), topic_bundle)

    log(f"Episode: {episode_id} | Topic: {topic_bundle['topic']['id']} | DryRun={is_dry}")
    if stop_after == "topic":
        return {"episode_id": episode_id, "work_dir": ep_dir, "topic_bundle": topic_bundle}

    # 2 & 3. Song Writer + Safety Check (resumable)
    song_file = os.path.join(ep_dir, "song.json")
    safety_file = os.path.join(ep_dir, "safety.json")
    if not force and os.path.exists(song_file) and os.path.exists(safety_file):
        song = read_json(song_file)
        safety_rep = read_json(safety_file)
        log("Resumed cached song.json + safety.json")
    else:
        song, safety_rep = song_writer.write_safe_song(
            topic_bundle,
            language=lang,
            target_seconds=target,
            use_stub=use_stub,
            use_llm_safety=not use_stub,
        )
        write_json(song_file, song)
        write_json(safety_file, safety_rep)

    if stop_after == "song":
        return {"episode_id": episode_id, "work_dir": ep_dir, "song": song, "safety": safety_rep}

    # 4. Music (resumable)
    wav_file = os.path.join(ep_dir, "song.wav")
    timings_file = os.path.join(ep_dir, "timings.json")
    if not force and os.path.exists(wav_file) and os.path.exists(timings_file):
        timings = read_json(timings_file)
        timings["wav_path"] = wav_file
        timings["timings_path"] = timings_file
        log("Resumed cached song.wav + timings.json")
    else:
        timings = music.generate_song_audio(
            song,
            ep_dir,
            melody_mode=topic_bundle["melody_mode"],
            seed=topic_bundle["seed"],
            force_offline_tts=use_stub,
        )

    if stop_after == "music":
        return {"episode_id": episode_id, "work_dir": ep_dir, "song": song, "timings": timings}

    # 5 & 6. Characters & Scenes (cached)
    cast_map = characters.ensure_cast(topic_bundle["cast"], cast_dir=cdir, seed=topic_bundle["seed"])
    scene_paths = scenes.generate_scenes(song, topic_bundle["palette"], ep_dir, seed=topic_bundle["seed"])

    # 7 & 8 & 9. Animate + Captions + Compose (resumable)
    song_mp4 = os.path.join(ep_dir, "song_anim.mp4")
    if force or not os.path.exists(song_mp4):
        animate.render_song_video(song, timings, scene_paths, cast_map, topic_bundle["palette"], song_mp4)
    else:
        log("Resumed cached song_anim.mp4")

    final_mp4 = os.path.join(ep_dir, "final.mp4")
    if force or not os.path.exists(final_mp4):
        video_info = compose.compose_final_video(
            song, song_mp4, topic_bundle["cast"], cast_map, topic_bundle["palette"],
            topic_bundle["melody_mode"], final_mp4, ep_dir,
        )
    else:
        video_info = compose.probe_video(final_mp4)
        log("Resumed cached final.mp4")

    if stop_after == "video":
        return {"episode_id": episode_id, "work_dir": ep_dir, "final_mp4": final_mp4, "video_info": video_info}

    # 10 & 11. Thumbnail + Metadata (resumable)
    thumb_jpg = os.path.join(ep_dir, "thumbnail.jpg")
    if force or not os.path.exists(thumb_jpg):
        thumbnail.generate_thumbnail(song, scene_paths, topic_bundle["cast"], cast_map, topic_bundle["palette"], thumb_jpg)
    else:
        log("Resumed cached thumbnail.jpg")

    meta_json = os.path.join(ep_dir, "metadata.json")
    if force or not os.path.exists(meta_json):
        meta = metadata.build_metadata(song, topic_bundle, out_json=meta_json)
    else:
        meta = read_json(meta_json)
        log("Resumed cached metadata.json")

    # 13. Telegram Preview + YouTube Publish (respects DRY_RUN=true)
    pub_res = publish_youtube.publish_episode(
        final_mp4,
        thumb_jpg,
        meta,
        topic_bundle,
        song,
        ep_dir,
        dry_run=is_dry,
        history_path=hpath,
        skip_telegram=skip_telegram,
        force_approve=force_approve,
        post_now=post_now,
        wait=wait_publish,
    )

    return {
        "episode_id": episode_id,
        "work_dir": ep_dir,
        "final_mp4": final_mp4,
        "thumbnail": thumb_jpg,
        "metadata_path": meta_json,
        "metadata": meta,
        "video_info": video_info,
        "publish": pub_res,
    }


def main():
    p = argparse.ArgumentParser(description="Generate an original 16:9 kids nursery-rhyme video.")
    p.add_argument("--theme", default=None, help="Theme/topic (e.g. 'bath time', 'colours', 'counting', 'sharing')")
    p.add_argument("--episode-id", default=None, help="Resume an existing episode ID in kids-bot/work/")
    p.add_argument("--target-seconds", type=int, default=None, help="Target video length in seconds (60..150)")
    p.add_argument("--language", default=None, choices=["english", "hindi", "hinglish"], help="Song language")
    p.add_argument("--stub", action="store_true", help="Use offline stub LLM & offline vocal guide (no API keys)")
    p.add_argument("--stop-after", default="all", choices=["topic", "song", "music", "video", "all"])
    p.add_argument("--force", action="store_true", help="Recompute cached steps")
    p.add_argument("--skip-telegram", action="store_true", help="Skip sending Telegram preview")
    p.add_argument("--force-approve", action="store_true", help="Bypass Telegram /post wait (only when DRY_RUN=false)")
    p.add_argument("--calendar", nargs="?", const="auto", default=None, help="Use plan/master_calendar.json (optionally pass a path)")
    p.add_argument("--calendar-auto", action="store_true", help="Use master_calendar.json if today has an entry, else fall back to weekly series")
    p.add_argument("--date", default=None, help="Calendar date YYYY-MM-DD (default: today in IST)")
    p.add_argument("--post-now", action="store_true", help="Upload immediately instead of waiting for the 18:00 IST slot")
    p.add_argument("--no-wait", dest="wait_publish", action="store_false", help="Exit immediately if awaiting Telegram /post")
    p.set_defaults(wait_publish=True)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--dry-run", dest="dry_run", action="store_true", help="Preview only; do not upload (default)")
    g.add_argument("--publish", dest="dry_run", action="store_false", help="Allow real YouTube upload if approved")
    p.set_defaults(dry_run=None)

    args = p.parse_args()
    override, cal_entry = None, None
    if args.calendar or (args.calendar_auto and not args.theme):
        cal_path = None if args.calendar in (None, "auto") else args.calendar
        cal_entry = calendar_plan.entry_for(args.date, cal_path)
        if cal_entry is None:
            if args.calendar:
                log("No calendar entry for this date; nothing to post. Exiting cleanly.")
                return
            log("Date outside master_calendar.json range; falling back to Sunny Sprouts weekly series.")
        else:
            override = calendar_plan.to_override(cal_entry)
            calendar_plan.apply_post_time(cal_entry)
            log(f"Calendar day {cal_entry['day']} ({cal_entry['date']}): {cal_entry['topic']['title_hint']} [{cal_entry['language']}]")

    res = run_pipeline(
        override=override,
        theme=args.theme,
        dry_run=args.dry_run,
        episode_id=args.episode_id,
        target_seconds=args.target_seconds or (cal_entry or {}).get("target_seconds"),
        language=args.language or (cal_entry or {}).get("language"),
        use_stub=args.stub,
        stop_after=args.stop_after,
        force=args.force,
        skip_telegram=args.skip_telegram,
        force_approve=args.force_approve,
        post_now=args.post_now,
        wait_publish=args.wait_publish,
    )
    log("Done:", res.get("episode_id"), res.get("publish", {}).get("status", res.get("stop_after", "ok")))


if __name__ == "__main__":
    main()
