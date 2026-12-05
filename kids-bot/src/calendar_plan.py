"""Loads plan/master_calendar.json and returns the entry for a given date (IST)."""
import datetime as dt
import json
import os

import config as C

DEFAULT_PATH = os.path.join(C.BOT_ROOT, "plan", "master_calendar.json")


def _today_ist():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(C.TIMEZONE)).date()
    except Exception:
        return dt.date.today()


def load(path=None):
    with open(path or DEFAULT_PATH, encoding="utf-8") as f:
        return json.load(f)


def entry_for(date=None, path=None):
    """Return the calendar entry for `date` (YYYY-MM-DD or date; default today IST), or None."""
    p = path or DEFAULT_PATH
    if not os.path.exists(p):
        return None
    cal = load(p)
    key = (date.isoformat() if isinstance(date, dt.date) else date) or _today_ist().isoformat()
    for e in cal.get("days", []):
        if e["date"] == key:
            return e
    return None


def to_override(entry):
    """Convert a calendar entry into the pieces kids_main/topics need."""
    return {
        "topic": dict(entry["topic"]),
        "palette_name": entry.get("palette"),
        "melody_mode": entry.get("melody_mode"),
        "cast": entry.get("cast"),
        "post_time": entry.get("post_time"),
        "target_seconds": entry.get("target_seconds"),
        "language": entry.get("language"),
        "calendar_day": entry.get("day"),
        "calendar_date": entry.get("date"),
    }


def apply_post_time(entry):
    """Point the scheduler at this entry's post time (both slots.py and publish_youtube.slot_for_day)."""
    t = entry.get("post_time")
    if t:
        C.POST_TIME = t
        C.POST_TIMES = [t]
        C.POST_TIME_WEEKDAY = t
        C.POST_TIME_WEEKEND = t
        os.environ["KIDS_POST_TIME"] = t
