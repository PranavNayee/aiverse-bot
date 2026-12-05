"""Configuration for kids-bot. All settings come from environment variables with safe defaults.
DRY_RUN defaults to true so nothing is ever published accidentally."""
import os


def env(name, default=None, required=False):
    v = os.environ.get(name, default)
    if required and not v:
        raise RuntimeError(f"Missing secret/env var: {name}")
    return v


def flag(name, default="true"):
    return str(env(name, default) or default).strip().lower() in ("1", "true", "yes", "on")


def _int(name, default):
    raw = env(name, str(default))
    try:
        return int(raw)
    except (TypeError, ValueError):
        return int(default)


def _float(name, default):
    raw = env(name, str(default))
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float(default)


# ---------------- Paths ----------------
BOT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORK_DIR = env("KIDS_WORK_DIR", os.path.join(BOT_ROOT, "work"))
ASSETS_DIR = env("KIDS_ASSETS_DIR", os.path.join(BOT_ROOT, "assets"))
CAST_DIR = os.path.join(ASSETS_DIR, "cast")
HISTORY_FILE = env("KIDS_HISTORY_FILE", os.path.join(WORK_DIR, "history.json"))

# ---------------- Core Kids-Bot Settings ----------------
KIDS_LANGUAGE = (env("KIDS_LANGUAGE", "english") or "english").strip().lower()
if KIDS_LANGUAGE not in ("english", "hindi", "hinglish"):
    KIDS_LANGUAGE = "english"

KIDS_VIDEO_SECONDS = max(60, min(150, _int("KIDS_VIDEO_SECONDS", 90)))
KIDS_STYLE_PROMPT = env(
    "KIDS_STYLE_PROMPT",
    "soft pastel 2D storybook illustration, rounded cute original animal friends, "
    "warm sunny daylight, gentle colours, clean smooth outlines, no text, no watermarks",
)
KIDS_SEED = _int("KIDS_SEED", 42)
MUSIC_PROVIDER = (env("MUSIC_PROVIDER", "auto") or "auto").strip().lower()
IMAGE_PROVIDER = (env("IMAGE_PROVIDER", "auto") or "auto").strip().lower()

# Safe publishing defaults: DRY_RUN=true locally; REVIEW_MODE=auto for unattended best-time posting
DRY_RUN = flag("DRY_RUN", "true")
REVIEW_MODE = (env("KIDS_REVIEW_MODE", env("REVIEW_MODE", "auto")) or "auto").strip().lower()
REVIEW_HOURS = _float("REVIEW_HOURS", 2.0)
HUMAN_REVIEW_LIMIT = _int("KIDS_HUMAN_REVIEW_LIMIT", 0)

# ---------------- Video / Audio Specs ----------------
WIDTH = 1920
HEIGHT = 1080
FPS = 30
AUDIO_SR = 44100
TARGET_LUFS = -14.0
INTRO_SECONDS = 2.0
OUTRO_SECONDS = 4.0

CHANNEL_NAME = env("KIDS_CHANNEL_NAME", "Sunny Sprouts") or "Sunny Sprouts"

# ---------------- Voice / Music Providers ----------------
KIDS_VOICES = {
    "english": {"voice": env("KIDS_VOICE_EN", "en-US-AnaNeural"), "rate": "-10%", "pitch": "+6Hz"},
    "hindi": {"voice": env("KIDS_VOICE_HI", "hi-IN-SwaraNeural"), "rate": "-10%", "pitch": "+4Hz"},
    "hinglish": {"voice": env("KIDS_VOICE_HINGLISH", "en-IN-NeerjaNeural"), "rate": "-10%", "pitch": "+5Hz"},
}
VOICES = {**KIDS_VOICES, "narrator": KIDS_VOICES["english"]}
KIDS_ACESTEP_WAV = env("KIDS_ACESTEP_WAV", "") or ""
KIDS_ACESTEP_URL = env("KIDS_ACESTEP_URL", "") or ""
KIDS_ACESTEP_DIR = env("KIDS_ACESTEP_DIR", "") or ""

# ---------------- Scheduling & Integration (compatible with cartoon-bot/src helpers) ----------------
# Channel rules: Weekdays (Mon-Fri) 18:00 IST, Weekends (Sat-Sun) 10:00 IST
POST_TIME_WEEKDAY = env("KIDS_POST_TIME_WEEKDAY", "18:00") or "18:00"
POST_TIME_WEEKEND = env("KIDS_POST_TIME_WEEKEND", "10:00") or "10:00"
POST_TIME = env("KIDS_POST_TIME", env("POST_TIME", POST_TIME_WEEKDAY)) or POST_TIME_WEEKDAY
POST_TIMES = [t.strip() for t in (env("KIDS_POST_TIMES", "") or POST_TIME).split(",") if t.strip()]
TIMEZONE = env("TIMEZONE", "Asia/Kolkata") or "Asia/Kolkata"
LATE_GRACE_MINUTES = _int("KIDS_LATE_GRACE_MINUTES", 350)
MAX_WAIT_MINUTES = _int("MAX_WAIT_MINUTES", 330)

TELEGRAM_TOKEN = lambda: env("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = lambda: str(env("TELEGRAM_CHAT_ID", ""))
SUPABASE_URL = lambda: (env("SUPABASE_URL", "") or "").rstrip("/")
SUPABASE_KEY = lambda: env("SUPABASE_SERVICE_KEY", "")
SUPABASE_BUCKET = lambda: env("SUPABASE_BUCKET", "kids-videos")
