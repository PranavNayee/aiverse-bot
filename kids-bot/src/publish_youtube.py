"""Safe YouTube publishing & Telegram human-review workflow for kids-bot.

Reuses cartoon-bot/src/youtube.py, slots.py, storage.py, and notify.py.
Guarantees:
  - DRY_RUN=true by default: never uploads unless explicitly switched off.
  - First 20 uploads enforce REVIEW_MODE=approve (human must /post in Telegram).
  - History is written ONLY after a successful YouTube upload.
"""
import datetime as dt
import os
import time
import requests

import config as C
import topics
from util import ensure_cartoon_src, log, write_json

ensure_cartoon_src()
import notify   # noqa: E402
import slots    # noqa: E402
import storage  # noqa: E402
import youtube  # noqa: E402

REMOTE_HISTORY_KEY = "kids_history.json"


def _parse_hhmm(hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return dt.time(h, m)


def slot_for_day(day):
    """Sunny Sprouts schedule: weekdays 18:00 IST, weekends 10:00 IST."""
    t_str = C.POST_TIME_WEEKEND if day.weekday() in (5, 6) else C.POST_TIME_WEEKDAY
    return dt.datetime.combine(day, _parse_hhmm(t_str), tzinfo=slots.TZ)


def next_kids_slot(at=None, done_keys=()):
    """Next unposted weekday (18:00 IST) or weekend (10:00 IST) slot."""
    at = at or slots.now()
    for d in (-1, 0, 1, 2):
        s = slot_for_day(at.date() + dt.timedelta(days=d))
        s_key = s.date().isoformat()
        if s + dt.timedelta(minutes=C.LATE_GRACE_MINUTES) >= at and s_key not in done_keys:
            return s
    return slot_for_day(at.date() + dt.timedelta(days=2))


def _storage_enabled():
    return bool(C.SUPABASE_URL() and C.SUPABASE_KEY())


def load_shared_history(history_path=None):
    """Load local history, syncing from Supabase Storage if configured."""
    hist = topics.load_history(history_path)
    if _storage_enabled():
        try:
            remote = storage.get_json(REMOTE_HISTORY_KEY, None)
            if isinstance(remote, dict) and isinstance(remote.get("episodes"), list):
                if len(remote["episodes"]) >= len(hist.get("episodes", [])):
                    topics.save_history(remote, history_path)
                    return remote
        except Exception as e:
            log(f"Remote kids history load skipped ({e})")
    return hist


def record_shared_history(entry, history_path=None):
    """Record uploaded episode locally and to Supabase Storage if configured."""
    hist = topics.record_episode(entry, history_path=history_path)
    if _storage_enabled():
        try:
            storage.put_json(REMOTE_HISTORY_KEY, hist)
        except Exception as e:
            log(f"Remote kids history save warning ({e})")
    return hist


def effective_review_mode(history_path=None):
    """Return configured review mode (default 'auto' for unattended best-time posting)."""
    if C.HUMAN_REVIEW_LIMIT > 0:
        hist = load_shared_history(history_path)
        if len(hist.get("episodes", [])) < C.HUMAN_REVIEW_LIMIT:
            return "approve"
    return C.REVIEW_MODE


def telegram_ready():
    """Verify TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID before waiting for /post."""
    tok = notify._clean_token()
    chat_id = str(C.TELEGRAM_CHAT_ID() or "").strip()
    if not tok or tok == "test" or not chat_id or chat_id == "test":
        return False, "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not configured"
    try:
        r = requests.get(notify._api("getMe"), timeout=15)
        if r.status_code != 200:
            return False, f"Telegram bot token invalid ({r.status_code} {r.text[:120]})"
        return True, "ok"
    except requests.RequestException as e:
        return False, f"Telegram unreachable: {e}"


def send_telegram_preview(video_path, thumb_path, meta, slot_dt):
    """Send preview video + caption + hashtags to Telegram if bot credentials are valid."""
    ok, reason = telegram_ready()
    if not ok:
        log(f"Telegram preview skipped: {reason}")
        return False
    hashtags = " ".join(meta.get("hashtags", []))
    cap = (
        f"🎵 Kids Song Preview (Slot: {slots.fmt(slot_dt)})\n"
        f"Title: {meta['title']}\n"
        f"Made for Kids: {meta['madeForKids']}\n\n"
        f"{hashtags}\n\n"
        f"Reply /post to upload at slot time, /postnow to upload right now, or /skip to discard."
    )
    notify.video(video_path, cap)
    return True


def build_youtube_payload(video_path, thumb_path, meta):
    """Return the exact upload arguments & COPPA Made-for-Kids status for inspection/testing."""
    return {
        "video_path": video_path,
        "thumbnail_path": thumb_path,
        "title": meta["title"],
        "description": meta["description"],
        "tags": meta["tags"],
        "hashtags": meta.get("hashtags", []),
        "categoryId": meta["categoryId"],
        "madeForKids": bool(meta.get("madeForKids", True)),
        "selfDeclaredMadeForKids": bool(meta.get("selfDeclaredMadeForKids", True)),
        "defaultLanguage": meta.get("defaultLanguage", "en"),
        "shorts": False,
    }


def publish_episode(
    video_path,
    thumb_path,
    meta,
    topic_bundle,
    song,
    work_dir,
    dry_run=None,
    history_path=None,
    skip_telegram=False,
    force_approve=False,
    post_now=False,
    wait=False,
    preview_ts=None,
):
    """Preview on Telegram and, when DRY_RUN=false + approved + slot due, upload to YouTube."""
    is_dry = C.DRY_RUN if dry_run is None else bool(dry_run)
    hist = load_shared_history(history_path)
    done_keys = {e.get("slot") for e in hist.get("episodes", []) if e.get("slot")}
    slot_dt = next_kids_slot(done_keys=done_keys)
    slot_key = slot_dt.date().isoformat()
    review_mode = effective_review_mode(history_path)
    payload = build_youtube_payload(video_path, thumb_path, meta)

    since_ts = int(preview_ts or time.time())
    tg_ok = False
    if not skip_telegram:
        tg_ok = send_telegram_preview(video_path, thumb_path, meta, slot_dt)

    result_path = os.path.join(work_dir, "publish_result.json")
    if is_dry:
        res = {
            "status": "dry_run",
            "slot": slot_key,
            "review_mode": review_mode,
            "youtube_enabled": youtube.enabled(),
            "telegram_ok": tg_ok,
            "payload": payload,
            "history_recorded": False,
        }
        write_json(result_path, res)
        log(f"DRY_RUN=true: skipping YouTube upload (slot {slot_key}, madeForKids={payload['madeForKids']}).")
        return res

    if not youtube.enabled():
        raise RuntimeError("YouTube credentials missing (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN)")

    # Never spin for hours waiting on /post if Telegram itself is invalid/unreachable
    if not force_approve and review_mode == "approve":
        tg_valid, tg_reason = telegram_ready()
        if not tg_valid:
            res = {
                "status": "telegram_error",
                "slot": slot_key,
                "review_mode": review_mode,
                "error": tg_reason,
                "history_recorded": False,
            }
            write_json(result_path, res)
            raise RuntimeError(
                f"Cannot wait for Telegram /post approval: {tg_reason}. "
                f"Update TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID in GitHub Secrets, or re-run with force_approve=true."
            )

    # Wait/poll loop for optional Telegram approval & optimal posting slot (when wait=True)
    deadline = time.time() + C.MAX_WAIT_MINUTES * 60
    cmd = None
    while True:
        if not force_approve and (tg_ok or review_mode == "approve"):
            cmd = notify.latest_command(since_ts - 600)
            if cmd == "skip":
                res = {"status": "skipped", "slot": slot_key, "history_recorded": False}
                write_json(result_path, res)
                if tg_ok:
                    notify.text(f"🗑️ Discarded kids video: {meta['title']}")
                return res
            if review_mode == "approve" and cmd not in ("post", "post_now"):
                if not wait or time.time() >= deadline:
                    res = {
                        "status": "awaiting_approval",
                        "slot": slot_key,
                        "review_mode": review_mode,
                        "history_recorded": False,
                    }
                    write_json(result_path, res)
                    log(f"Awaiting Telegram /post approval before uploading (slot {slot_key}).")
                    return res
                log(f"Waiting for Telegram /post (slot {slots.fmt(slot_dt)})...")
                time.sleep(60)
                continue

        wait_s = slot_dt.timestamp() - time.time()
        if cmd != "post_now" and not post_now and not force_approve and wait_s > 0:
            if not wait or wait_s > C.MAX_WAIT_MINUTES * 60 or time.time() >= deadline:
                res = {
                    "status": "not_due",
                    "slot": slot_key,
                    "due_at": slots.fmt(slot_dt),
                    "history_recorded": False,
                }
                write_json(result_path, res)
                log(f"Approved, waiting for scheduled slot {slots.fmt(slot_dt)}.")
                return res
            nap = min(wait_s, 300)
            log(f"Approved! Sleeping {nap / 60:.1f} min until slot {slots.fmt(slot_dt)}.")
            time.sleep(nap)
            continue
        break

    # Real YouTube upload (Made for Kids = true)
    yt_id = youtube.upload(
        video_path,
        meta["description"],
        song.get("title", ""),
        topic_bundle["topic"]["id"],
        tags=meta["tags"],
        title=meta["title"],
        shorts=False,
        made_for_kids=True,
        category_id=meta["categoryId"],
        lang=meta["defaultLanguage"],
        raw_description=True,
    )
    if thumb_path and os.path.exists(thumb_path):
        youtube.set_thumbnail(yt_id, thumb_path)

    # Record history ONLY AFTER successful upload
    record_shared_history(
        {
            "slot": slot_key,
            "topic_id": topic_bundle["topic"]["id"],
            "category": topic_bundle["topic"]["category"],
            "title": meta["title"],
            "palette_name": topic_bundle["palette"]["name"],
            "melody_mode": topic_bundle["melody_mode"],
            "cast": topic_bundle["cast"],
            "youtube_id": yt_id,
            "madeForKids": True,
            "uploaded_ts": int(time.time()),
        },
        history_path=history_path,
    )

    if not skip_telegram and tg_ok:
        notify.text(f"✅ Uploaded Kids Video to YouTube!\n{meta['title']}\nhttps://youtu.be/{yt_id}")

    res = {
        "status": "uploaded",
        "slot": slot_key,
        "youtube_id": yt_id,
        "madeForKids": True,
        "history_recorded": True,
    }
    write_json(result_path, res)
    log(f"Successfully uploaded to YouTube ({yt_id}) and recorded history.")
    return res
