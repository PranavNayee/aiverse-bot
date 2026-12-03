"""Kid-safe YouTube metadata builder (no clickbait, COPPA Made-for-Kids flags set)."""
import os
import re

import config as C
from util import write_json

_CLEAN_RE = re.compile(r"[<>]")


def _yt_lang(language):
    if language == "hindi":
        return "hi"
    return "en"


def build_metadata(song, topic_bundle, out_json=None):
    """Build kid-safe YouTube title, description, tags, and Made-for-Kids flags."""
    topic = topic_bundle["topic"]
    lang = song.get("language", C.KIDS_LANGUAGE)
    raw_title = _CLEAN_RE.sub("", song.get("title", "Original Kids Song")).strip()
    title = f"{raw_title} | Original Kids Song - {C.CHANNEL_NAME}"
    if len(title) > 100:
        title = f"{raw_title} | {C.CHANNEL_NAME}"[:100].strip()

    lyrics_lines = []
    for sec in song.get("sections", []):
        label = "Chorus" if sec.get("kind") == "chorus" else "Verse"
        lyrics_lines.append(f"[{label}]")
        lyrics_lines.extend(sec.get("lines", []))
        lyrics_lines.append("")

    base_tags = [
        "kids songs",
        "toddler learning",
        "original nursery rhyme",
        "preschool music",
        "children songs",
        "educational kids video",
        C.CHANNEL_NAME,
        topic.get("category", "kids"),
    ]
    kw_tags = [str(k).strip() for k in topic.get("keywords", []) if str(k).strip()]
    seen = set()
    tags = []
    for t in base_tags + kw_tags:
        low = t.lower()
        if low not in seen and len(t) <= 30:
            seen.add(low)
            tags.append(t)

    # Clean, kid-safe hashtags (<= 8, alphanumeric)
    chan_tag = "#" + re.sub(r"[^A-Za-z0-9]", "", C.CHANNEL_NAME)
    cat_tag = "#" + re.sub(r"[^A-Za-z0-9]", "", topic.get("category", "Kids").title())
    raw_hashtags = ["#KidsSongs", "#NurseryRhymes", "#ToddlerLearning", "#KidsMusic", chan_tag, cat_tag]
    for kw in kw_tags[:2]:
        clean_kw = re.sub(r"[^A-Za-z0-9]", "", kw.title())
        if len(clean_kw) >= 3:
            raw_hashtags.append("#" + clean_kw)
    hashtags = list(dict.fromkeys(h for h in raw_hashtags if len(h) > 1))[:8]

    description = (
        f"Sing along with {', '.join(topic_bundle['cast']).replace('_', ' ').title()} to "
        f"\"{raw_title}\", an original {C.CHANNEL_NAME} children's song!\n\n"
        f"Learning focus: {topic.get('learning_goal', topic.get('theme', 'gentle toddler learning'))}.\n\n"
        f"Lyrics:\n" + "\n".join(lyrics_lines).strip() + "\n\n"
        f"Made for Kids | Original music and 2D storybook animation.\n\n"
        f"{' '.join(hashtags)}"
    )[:4800]

    cat_id = os.environ.get("KIDS_YT_CATEGORY_ID", "27")  # 27=Education, 24=Entertainment
    if cat_id not in ("27", "24"):
        cat_id = "27"

    meta = {
        "title": title,
        "description": description,
        "tags": tags[:15],
        "hashtags": hashtags,
        "categoryId": cat_id,
        "madeForKids": True,
        "selfDeclaredMadeForKids": True,
        "privacyStatus": os.environ.get("YT_PRIVACY", "public"),
        "defaultLanguage": _yt_lang(lang),
        "defaultAudioLanguage": _yt_lang(lang),
        "episodeNumber": topic_bundle.get("episode_number", 1),
        "topicId": topic.get("id", ""),
    }
    if out_json:
        write_json(out_json, meta)
    return meta
