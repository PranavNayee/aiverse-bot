"""Kids curriculum topic picker with repeat avoidance and visual/musical variety rotation."""
import hashlib
import random
import time

import config as C
from util import read_json, write_json

# 100% original kids curriculum across core toddler learning areas
CURRICULUM = [
    # Routines
    {
        "id": "routine_bath_time",
        "category": "routines",
        "title_hint": "Bubbles in the Tub",
        "theme": "bath time and washing clean with gentle bubbles",
        "learning_goal": "washing hands, arms, and toes happily during bath time",
        "keywords": ["bath", "bubbles", "wash", "soap", "water", "clean"],
    },
    {
        "id": "routine_brush_teeth",
        "category": "routines",
        "title_hint": "Sparkle Brush Morning",
        "theme": "brushing teeth up and down morning and night",
        "learning_goal": "healthy brushing routine in small circles",
        "keywords": ["brush", "teeth", "toothbrush", "morning", "night", "smile"],
    },
    {
        "id": "routine_tidy_toys",
        "category": "routines",
        "title_hint": "Toys Go Home",
        "theme": "putting blocks and toys back in the basket after play",
        "learning_goal": "tidying up together as a fun game",
        "keywords": ["tidy", "clean up", "toys", "blocks", "basket"],
    },
    {
        "id": "routine_bedtime_moon",
        "category": "bedtime",
        "title_hint": "Sleepy Little Cloud",
        "theme": "getting cozy for bedtime under the gentle moon",
        "learning_goal": "calm wind-down routine for sleep",
        "keywords": ["sleep", "bedtime", "moon", "pajamas", "goodnight"],
    },
    {
        "id": "bedtime_starlight_blanket",
        "category": "bedtime",
        "title_hint": "Soft Blanket Lullaby",
        "theme": "yawning softly and tucking toys in under a warm blanket",
        "learning_goal": "slow breathing and calm bedtime rest",
        "keywords": ["lullaby", "bedtime", "sleepy", "rest", "calm"],
    },
    # Colours & Shapes
    {
        "id": "colours_garden_walk",
        "category": "colours",
        "title_hint": "Paintbox Garden Walk",
        "theme": "spotting red, yellow, blue, and green things in nature",
        "learning_goal": "recognizing primary colours and green in everyday objects",
        "keywords": ["colours", "colors", "red", "blue", "yellow", "green", "rainbow"],
    },
    {
        "id": "colours_rainbow_picnic",
        "category": "colours",
        "title_hint": "Rainbow Fruit Picnic",
        "theme": "matching bright fruits and snacks by colour",
        "learning_goal": "naming orange, purple, red, and yellow foods",
        "keywords": ["colours", "colors", "fruit", "orange", "purple", "picnic"],
    },
    {
        "id": "colours_sunny_shapes",
        "category": "colours",
        "title_hint": "Circle Square Triangle",
        "theme": "spotting circles, squares, stars, and triangles in bright colours",
        "learning_goal": "naming simple shapes and colours slowly and clearly",
        "keywords": ["shapes", "circle", "square", "triangle", "colours"],
    },
    # Numbers
    {
        "id": "numbers_five_stars",
        "category": "numbers",
        "title_hint": "Five Little Garden Hops",
        "theme": "counting from one to five with gentle hops and claps",
        "learning_goal": "counting 1 to 5 forward with body movements",
        "keywords": ["counting", "numbers", "1 to 5", "one", "five", "hops"],
    },
    {
        "id": "numbers_ten_steps",
        "category": "numbers",
        "title_hint": "Ten Sunny Steps",
        "theme": "counting from one to ten while walking and waving",
        "learning_goal": "counting 1 to 10 clearly at a steady pace",
        "keywords": ["counting", "numbers", "ten", "steps", "1 to 10"],
    },
    # ABC
    {
        "id": "abc_letter_train",
        "category": "abc",
        "title_hint": "Choo Choo Letter Parade",
        "theme": "singing simple A-B-C sounds with friendly animals",
        "learning_goal": "early phonics and first letters A through F",
        "keywords": ["abc", "alphabet", "letters", "phonics"],
    },
    {
        "id": "abc_vowel_bounce",
        "category": "abc",
        "title_hint": "Five Happy Vowels",
        "theme": "playing with A, E, I, O, U sounds through funny faces",
        "learning_goal": "hearing the five vowel letters playfully",
        "keywords": ["abc", "vowels", "letters", "sounds"],
    },
    # Animals
    {
        "id": "animals_meadow_friends",
        "category": "animals",
        "title_hint": "Meadow Wiggle Dance",
        "theme": "moving gently like a bunny, turtle, bird, and frog",
        "learning_goal": "animal names, gentle sounds, and movement",
        "keywords": ["animals", "bunny", "frog", "bird", "turtle"],
    },
    {
        "id": "animals_pond_splashes",
        "category": "animals",
        "title_hint": "Puddle Duckling Walk",
        "theme": "watching little pond friends waddle, swim, and rest",
        "learning_goal": "water animals and gentle rhythm",
        "keywords": ["animals", "duck", "pond", "fish", "swim"],
    },
    # Emotions
    {
        "id": "emotions_sunny_feelings",
        "category": "emotions",
        "title_hint": "Breathe Like a Balloon",
        "theme": "naming happy, sleepy, surprised, and calm feelings",
        "learning_goal": "identifying emotions and taking slow belly breaths",
        "keywords": ["emotions", "feelings", "happy", "calm", "breathe"],
    },
    {
        "id": "emotions_brave_try",
        "category": "emotions",
        "title_hint": "Try Again Little Sprout",
        "theme": "trying something new gently even when you wobble",
        "learning_goal": "encouraging patience and confidence",
        "keywords": ["emotions", "try again", "kind", "brave"],
    },
    # Manners
    {
        "id": "manners_sharing_toys",
        "category": "manners",
        "title_hint": "Pass the Wooden Train",
        "theme": "sharing toys and taking turns with friends",
        "learning_goal": "practicing sharing and taking turns",
        "keywords": ["sharing", "manners", "friends", "turns"],
    },
    {
        "id": "manners_please_thanks",
        "category": "manners",
        "title_hint": "Two Magic Kind Words",
        "theme": "saying please and thank you during snack and play",
        "learning_goal": "using polite words naturally",
        "keywords": ["manners", "please", "thank you", "kind"],
    },
]

# Rotated per-episode visual & musical palettes so channels don't look repetitive
PALETTES = [
    {"name": "sunny_meadow", "sky": (194, 234, 255), "ground": (152, 219, 146), "accent": (255, 178, 66)},
    {"name": "peach_morning", "sky": (255, 228, 206), "ground": (176, 224, 170), "accent": (244, 124, 124)},
    {"name": "mint_lagoon", "sky": (205, 245, 238), "ground": (146, 212, 198), "accent": (255, 196, 86)},
    {"name": "lavender_cloud", "sky": (228, 224, 255), "ground": (174, 222, 184), "accent": (250, 152, 190)},
    {"name": "buttercup_park", "sky": (255, 246, 198), "ground": (164, 222, 138), "accent": (106, 184, 247)},
]

MELODY_MODES = ["bounce_c", "skip_f", "bell_g", "waltz_c", "marimba_d"]

# Weekly series schedule (weekday(): 0=Mon .. 6=Sun)
WEEKLY_SERIES = {
    0: ("routines",),
    1: ("numbers",),
    2: ("abc",),
    3: ("colours",),
    4: ("animals",),
    5: ("emotions", "manners"),
    6: ("bedtime",),
}


def weekly_categories(day_or_dt=None):
    """Return allowed categories for the given date/weekday per Sunny Sprouts weekly series."""
    if day_or_dt is None:
        import datetime as dt
        try:
            from zoneinfo import ZoneInfo
            day_or_dt = dt.datetime.now(ZoneInfo(C.TIMEZONE))
        except Exception:
            day_or_dt = dt.datetime.now()
    wd = day_or_dt.weekday()
    return WEEKLY_SERIES.get(wd, ("routines",))


def load_history(history_path=None):
    path = history_path or C.HISTORY_FILE
    data = read_json(path, {"episodes": []})
    if isinstance(data, list):
        return {"episodes": data}
    if not isinstance(data, dict):
        return {"episodes": []}
    data.setdefault("episodes", [])
    return data


def save_history(history, history_path=None):
    path = history_path or C.HISTORY_FILE
    write_json(path, history)


def _match_theme(theme_query):
    q = (theme_query or "").strip().lower()
    if not q:
        return None
    for item in CURRICULUM:
        if item["id"] == q or item["category"] == q:
            return dict(item)
    for item in CURRICULUM:
        hay = " ".join([item["id"], item["category"], item["title_hint"], item["theme"], *item["keywords"]]).lower()
        if q in hay:
            return dict(item)
    # Custom theme provided by user CLI
    slug = "".join(ch if ch.isalnum() else "_" for ch in q).strip("_")[:32] or "custom"
    return {
        "id": f"custom_{slug}",
        "category": "custom",
        "title_hint": theme_query.strip().title()[:48],
        "theme": theme_query.strip(),
        "learning_goal": f"learning about {theme_query.strip()} in a joyful toddler song",
        "keywords": [w for w in q.split() if len(w) > 2][:6],
    }


def pick_topic(theme=None, history_path=None, seed=None, slot_dt=None, override=None):
    """Pick an unrepeated weekly-series or calendar topic (or match --theme) plus rotated palette, melody, and cast."""
    hist = load_history(history_path)
    episodes = hist.get("episodes", [])
    recent_ids = {e.get("topic_id") for e in episodes[-len(CURRICULUM):] if e.get("topic_id")}
    recent_palettes = [e.get("palette_name") for e in episodes[-2:]]
    recent_melodies = [e.get("melody_mode") for e in episodes[-2:]]

    if override:
        chosen = dict(override["topic"])
    elif theme:
        chosen = _match_theme(theme)
    else:
        allowed_cats = set(weekly_categories(slot_dt))
        series_pool = [c for c in CURRICULUM if c["category"] in allowed_cats] or list(CURRICULUM)
        unseen = [c for c in series_pool if c["id"] not in recent_ids]
        pool = unseen or series_pool
        rng = random.Random(seed if seed is not None else (C.KIDS_SEED + len(episodes)))
        chosen = dict(rng.choice(pool))

    ep_idx = len(episodes)
    is_bedtime = chosen["category"] == "bedtime" or "bedtime" in chosen["id"] or "lullaby" in chosen["theme"].lower()
    if is_bedtime:
        palette = {"name": "starry_lullaby", "sky": (48, 58, 114), "ground": (92, 112, 146), "accent": (255, 226, 138)}
        melody = "lullaby_c"
        tempo_bpm = 72
    else:
        pal_pool = [p for p in PALETTES if p["name"] not in recent_palettes] or PALETTES
        mel_pool = [m for m in MELODY_MODES if m not in recent_melodies] or MELODY_MODES
        palette = pal_pool[ep_idx % len(pal_pool)]
        melody = mel_pool[ep_idx % len(mel_pool)]
        tempo_bpm = 92 + (ep_idx % 3) * 4

    # Rotate 2-3 original cast members across episodes
    cast_rotation = [
        ["pip_bunny", "milo_bear"],
        ["milo_bear", "tara_bird", "pip_bunny"],
        ["tara_bird", "pip_bunny"],
        ["pip_bunny", "milo_bear", "tara_bird"],
    ]
    cast = cast_rotation[ep_idx % len(cast_rotation)]

    if override:
        by_name = {p["name"]: p for p in PALETTES}
        if override.get("palette_name") in by_name and not is_bedtime:
            palette = by_name[override["palette_name"]]
        if override.get("melody_mode") in set(MELODY_MODES) | {"lullaby_c"}:
            melody = override["melody_mode"]
        if override.get("cast"):
            cast = list(override["cast"])

    seed_material = f"{chosen['id']}:{ep_idx}:{C.KIDS_SEED}"
    ep_seed = int(hashlib.sha256(seed_material.encode()).hexdigest()[:8], 16)
    return {
        "topic": chosen,
        "palette": palette,
        "melody_mode": melody,
        "tempo_bpm": tempo_bpm,
        "is_bedtime": is_bedtime,
        "cast": cast,
        "episode_number": ep_idx + 1,
        "seed": seed if seed is not None else ep_seed,
    }


def record_episode(entry, history_path=None):
    """Record a completed/published episode into history (called only after successful upload or explicit record)."""
    hist = load_history(history_path)
    episodes = hist.setdefault("episodes", [])
    item = dict(entry)
    item.setdefault("recorded_ts", int(time.time()))
    episodes.append(item)
    hist["episodes"] = episodes[-300:]
    save_history(hist, history_path)
    return hist
