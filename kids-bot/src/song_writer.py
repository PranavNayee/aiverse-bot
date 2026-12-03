"""Original toddler song and storyboard writer using free LLMs (Gemini/Groq via cartoon-bot/src/llm.py)."""
import math
import re

import config as C
from util import ensure_cartoon_src, log

ensure_cartoon_src()


def count_syllables(line):
    """Approximate syllable count for English, Hinglish, and Devanagari lines."""
    text = (line or "").strip()
    if not text:
        return 0
    # Devanagari characters: count vowel signs + base consonants roughly
    dev = re.findall(r"[\u0900-\u097F]", text)
    if len(dev) > len(text) * 0.4:
        # Rough Devanagari syllable approximation
        clusters = re.findall(r"[\u0905-\u0939\u0958-\u095F][\u093E-\u094C\u094D\u0902\u0903]?", text)
        return max(1, len(clusters))
    words = re.findall(r"[A-Za-z]+", text.lower())
    total = 0
    for w in words:
        w_clean = re.sub(r"(?:es|ed|e)$", "", w) if len(w) > 3 else w
        groups = re.findall(r"[aeiouy]+", w_clean)
        total += max(1, len(groups))
    return total


def _lang_instructions(language):
    if language == "hindi":
        return "Write simple, joyful toddler Hindi lyrics in Devanagari script with short, easy-to-sing words."
    if language == "hinglish":
        return ("Write joyful toddler Hinglish lyrics in easy Roman script (simple Hindi + simple English words "
                "mixed naturally, like toddlers speak in India).")
    return "Write simple, joyful toddler English lyrics with clear everyday words."


def _build_prompt(topic_bundle, language, target_seconds, feedback=None):
    topic = topic_bundle["topic"]
    cast = topic_bundle["cast"]
    palette = topic_bundle["palette"]
    # Intro (2s) + Outro (4s) leave song_seconds for the song scenes (~4.0s per scene)
    song_secs = max(50, target_seconds - int(C.INTRO_SECONDS + C.OUTRO_SECONDS))
    target_scenes = max(14, min(28, round(song_secs / 4.0)))
    fb_block = f"\nPREVIOUS DRAFT ISSUES TO FIX:\n{feedback}\n" if feedback else ""

    return f"""You are a children's songwriter creating an ORIGINAL toddler nursery-rhyme song (ages 1-5).
Topic: {topic['theme']}
Learning goal: {topic['learning_goal']}
Language: {language}. {_lang_instructions(language)}
Original cast available (ONLY use these names): {', '.join(cast)}
Visual mood palette: {palette['name']}
Target song duration: ~{song_secs} seconds (~{target_scenes} storyboard scenes, 1 new visual every 3-5 seconds).
{fb_block}
STRICT ORIGINALITY & SAFETY RULES:
1. 100% ORIGINAL lyrics and title. NEVER copy, parody, or echo famous rhymes (no Twinkle Twinkle, Wheels on the Bus, Baby Shark, Johny Johny, Baa Baa Black Sheep, Old MacDonald, Five Little Monkeys, CoComelon, etc.).
2. Positive, gentle, soothing/playful toddler tone. No scary monsters, no fighting, no brands, no ads, no URLs.
3. Structure:
   - 3 to 4 short verses (2 to 4 lines each)
   - 1 catchy repeating chorus (2 to 4 lines), appearing AFTER every verse (at least 2-3 times total)
   - Each lyric line should be 8 to 12 syllables, easy to clap and sing along to.
4. Storyboard: split the full song (following the exact section order: verse_1, chorus, verse_2, chorus, verse_3, chorus, ...) into {target_scenes - 2} to {target_scenes + 2} scenes, with 1 or 2 lyric lines per scene.

Return ONE valid JSON object with EXACTLY these keys:
{{
  "title": "Short cheerful original title (2-6 words)",
  "language": "{language}",
  "theme": "{topic['id']}",
  "tempo_bpm": 96,
  "mood": "playful",
  "chorus": ["line 1", "line 2"],
  "verses": [
    ["v1 line 1", "v1 line 2"],
    ["v2 line 1", "v2 line 2"],
    ["v3 line 1", "v3 line 2"]
  ],
  "sections": [
    {{"name": "verse_1", "kind": "verse", "lines": ["v1 line 1", "v1 line 2"]}},
    {{"name": "chorus_1", "kind": "chorus", "lines": ["line 1", "line 2"]}},
    {{"name": "verse_2", "kind": "verse", "lines": ["v2 line 1", "v2 line 2"]}},
    {{"name": "chorus_2", "kind": "chorus", "lines": ["line 1", "line 2"]}},
    {{"name": "verse_3", "kind": "verse", "lines": ["v3 line 1", "v3 line 2"]}},
    {{"name": "chorus_3", "kind": "chorus", "lines": ["line 1", "line 2"]}}
  ],
  "storyboard": [
    {{
      "scene_id": 1,
      "section": "verse_1",
      "lines": ["v1 line 1"],
      "visual_prompt": "bright pastel meadow with Pip Bunny holding a yellow watering can, gentle sunbeams",
      "action": "wave",
      "characters": ["{cast[0]}"],
      "props": ["flower", "sun"],
      "duration_hint_sec": 4.0
    }}
  ]
}}"""


def validate_song(raw, target_seconds=90):
    """Validate and normalize strict song + storyboard JSON."""
    if not isinstance(raw, dict):
        raise ValueError("Song output must be a JSON object")
    title = str(raw.get("title") or "").strip()
    if len(title) < 3:
        raise ValueError("Song title missing or too short")

    chorus = [str(x).strip() for x in (raw.get("chorus") or []) if str(x).strip()]
    if not 2 <= len(chorus) <= 4:
        raise ValueError(f"Chorus must have 2-4 lines (got {len(chorus)})")

    verses = []
    for v in (raw.get("verses") or []):
        lines = [str(x).strip() for x in (v or []) if str(x).strip()]
        if lines:
            verses.append(lines)
    if not 3 <= len(verses) <= 4:
        raise ValueError(f"Song must have 3-4 verses (got {len(verses)})")

    sections = raw.get("sections") or []
    if not isinstance(sections, list) or len(sections) < 5:
        raise ValueError("Song sections must include verses and repeated chorus")

    norm_sections = []
    chorus_count = 0
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            raise ValueError(f"Section {idx} must be an object")
        kind = str(sec.get("kind") or "").strip().lower()
        if kind not in ("verse", "chorus"):
            kind = "chorus" if "chorus" in str(sec.get("name", "")).lower() else "verse"
        lines = [str(x).strip() for x in (sec.get("lines") or []) if str(x).strip()]
        if not lines:
            raise ValueError(f"Section {idx} has empty lines")
        if kind == "chorus":
            chorus_count += 1
        norm_sections.append({
            "name": str(sec.get("name") or f"{kind}_{idx + 1}").strip(),
            "kind": kind,
            "lines": lines,
        })

    if chorus_count < 2:
        raise ValueError(f"Chorus must appear at least twice (found {chorus_count})")

    sb = raw.get("storyboard") or []
    if not isinstance(sb, list) or len(sb) < 8:
        raise ValueError(f"Storyboard must have at least 8 scenes (got {len(sb)})")

    norm_sb = []
    sb_lines = []
    syllable_warnings = []
    for i, sc in enumerate(sb):
        if not isinstance(sc, dict):
            raise ValueError(f"Storyboard scene {i} must be an object")
        lines = [str(x).strip() for x in (sc.get("lines") or []) if str(x).strip()]
        if not 1 <= len(lines) <= 2:
            raise ValueError(f"Scene {i + 1} must have 1-2 lines (got {len(lines)})")
        for ln in lines:
            syl = count_syllables(ln)
            if syl < 5 or syl > 16:
                raise ValueError(f"Lyric line syllable count out of bounds ({syl}, target 8-12): {ln}")
            if syl < 7 or syl > 13:
                syllable_warnings.append(f"'{ln}' ({syl} syl)")
            sb_lines.append(ln)
        dur = float(sc.get("duration_hint_sec") or 4.0)
        dur = max(3.0, min(5.5, dur))
        norm_sb.append({
            "scene_id": i + 1,
            "section": str(sc.get("section") or "verse_1"),
            "lines": lines,
            "visual_prompt": str(sc.get("visual_prompt") or "").strip() or "cheerful sunny meadow with friendly cartoon animals",
            "action": str(sc.get("action") or "bounce").strip().lower(),
            "characters": [str(c).strip() for c in (sc.get("characters") or []) if str(c).strip()],
            "props": [str(p).strip() for p in (sc.get("props") or []) if str(p).strip()],
            "duration_hint_sec": dur,
        })

    sec_lines = [ln for sec in norm_sections for ln in sec["lines"]]
    if len(sb_lines) < len(sec_lines) * 0.8:
        raise ValueError(f"Storyboard only covers {len(sb_lines)}/{len(sec_lines)} song lines")
    if len(syllable_warnings) > max(2, len(sb_lines) // 2):
        raise ValueError("Too many lines far from 8-12 syllables: " + "; ".join(syllable_warnings[:3]))

    tempo = int(raw.get("tempo_bpm") or 96)
    tempo = max(84, min(116, tempo))

    return {
        "title": title,
        "language": str(raw.get("language") or C.KIDS_LANGUAGE),
        "theme": str(raw.get("theme") or ""),
        "tempo_bpm": tempo,
        "mood": str(raw.get("mood") or "playful"),
        "chorus": chorus,
        "verses": verses,
        "sections": norm_sections,
        "storyboard": norm_sb,
        "target_seconds": target_seconds,
    }


def stub_song(topic_bundle, language="english", target_seconds=90):
    """Deterministic original song generator for offline tests (no API keys required)."""
    topic = topic_bundle["topic"]
    cast = topic_bundle["cast"]
    c0 = cast[0]
    c1 = cast[1] if len(cast) > 1 else cast[0]
    c2 = cast[2] if len(cast) > 2 else c0

    cat = topic["category"]
    if language == "hindi":
        chorus = [
            "आओ मिलकर गाएँ प्यारा सा गीत आज",
            "हँसते खेलते सीखें हम नयी बात आज",
        ]
        verses = [
            ["छोटा सा खरगोश कूदे हरी घास पर", "मीठे से सूरज की किरणें हैं पास पर"],
            ["भालू दोस्त संग नाचें हम गोल-गोल", "प्यारे से शब्दों का बजता है ढोल"],
            ["चिड़िया संग गाएँ हम मीठा तराना", "खुशियों से भर जाए छोटा आशियाना"],
        ]
        title = "खुशियों का प्यारा गीत"
    elif language == "hinglish":
        chorus = [
            "Aao milke gaayein hum pyaara sa geet",
            "Haste khelte seekhein har pal nayi reet",
        ]
        verses = [
            ["Chhota bunny koode dekho hari ghaas par", "Meethi dhoop aayi hai sabke hi paas par"],
            ["Milo bear sang naachein hum gol gol ghoom", "Taali bajaa kar ke macha dein hum dhoom"],
            ["Tara bird ke sang gaayein meethe bol", "Khushiyon ka khul gaya pyaara sa dhol"],
        ]
        title = "Chhote Dost Pyaara Geet"
    else:
        theme_bank = {
            "routines": (
                "Warm Bubbles in the Tub",
                [
                    "Splash and giggle, bubbles float up high",
                    "Clean and cozy underneath the sky",
                ],
                [
                    ["Dip your fingers in the gentle foam", "Warm and bubbly in our cozy home"],
                    ["Wash your elbows, wash each tiny toe", "Watch the shiny soapy bubbles glow"],
                    ["Wrap around a fluffy yellow towel", "Happy giggles from the sleepy owl"],
                    ["Brush and sparkle till the smile is bright", "Cozy bedtime, hug and say goodnight"],
                ],
            ),
            "colours": (
                "Paintbox Morning Walk",
                [
                    "Look around and name each gentle hue",
                    "Sunny yellow, leafy green, and blue",
                ],
                [
                    ["Red as berries in a wicker tray", "Bright and cheerful on a sunny day"],
                    ["Yellow sunbeams dancing on the floor", "Golden flowers right outside the door"],
                    ["Blue as puddles after morning rain", "Paper boats are sailing down the lane"],
                    ["Green as clover where the bunnies hop", "Rainbow colours spinning like a top"],
                ],
            ),
            "numbers": (
                "Five Sunny Steps",
                [
                    "Count together, steady, slow, and bright",
                    "Step and giggle in the morning light",
                ],
                [
                    ["One soft cloud is floating in the blue", "Two warm mittens waiting here for you"],
                    ["Three round pebbles resting by the brook", "Four bright stickers in our picture book"],
                    ["Five small acorns gathered on the ground", "Clap five times and turn yourself around"],
                    ["Count again and wave a friendly hand", "Best explorers in the sunny land"],
                ],
            ),
        }
        title, chorus, verses = theme_bank.get(
            cat,
            (
                topic.get("title_hint") or "Sunny Garden Friends",
                [
                    "Clap your hands and sway from side to side",
                    "Happy friends are smiling far and wide",
                ],
                [
                    ["Morning sunlight peeks behind the hill", "Gentle breezes whisper soft and still"],
                    ["Step by step we learn a cheerful way", "Kind and curious through the sunny day"],
                    ["Take a breath and share a friendly smile", "Play together for a happy while"],
                    ["Wave goodbye beneath the golden glow", "Time to rest and watch the garden grow"],
                ],
            ),
        )

    # Choose 3 or 4 verses depending on target duration
    use_verses = verses[:4] if target_seconds >= 80 else verses[:3]
    sections = []
    for idx, v in enumerate(use_verses, start=1):
        sections.append({"name": f"verse_{idx}", "kind": "verse", "lines": v})
        sections.append({"name": f"chorus_{idx}", "kind": "chorus", "lines": list(chorus)})

    # Build 1 line per scene so visuals stay in the 3-5s toddler pacing window
    song_secs = max(48.0, float(target_seconds) - C.INTRO_SECONDS - C.OUTRO_SECONDS)
    raw_lines = []
    for sec in sections:
        for ln in sec["lines"]:
            raw_lines.append((sec["name"], sec["kind"], ln))

    # Add a joyful chorus reprise when needed so average scene length stays <= 5.0s
    while song_secs / max(len(raw_lines), 1) > 4.9 and len(raw_lines) < 34:
        rep_idx = len([s for s in sections if s["kind"] == "chorus"]) + 1
        sections.append({"name": f"chorus_{rep_idx}", "kind": "chorus", "lines": list(chorus)})
        for ln in chorus:
            raw_lines.append((f"chorus_{rep_idx}", "chorus", ln))

    dur_each = round(max(3.2, min(4.8, song_secs / len(raw_lines))), 2)
    actions = ["bounce", "wave", "sway", "clap", "hop"]
    props_pool = ["star", "flower", "cloud", "bubble", "sun", "leaf"]

    storyboard = []
    for i, (sec_name, kind, ln) in enumerate(raw_lines):
        chars = [c0, c1] if kind == "chorus" else [cast[i % len(cast)], cast[(i + 1) % len(cast)]]
        chars = list(dict.fromkeys(chars))
        storyboard.append({
            "scene_id": i + 1,
            "section": sec_name,
            "lines": [ln],
            "visual_prompt": (
                f"{C.KIDS_STYLE_PROMPT}, scene about {topic['theme']}, "
                f"featuring {' and '.join(chars)}, cheerful daylight"
            ),
            "action": actions[i % len(actions)],
            "characters": chars,
            "props": [props_pool[i % len(props_pool)], props_pool[(i + 2) % len(props_pool)]],
            "duration_hint_sec": dur_each,
        })

    return validate_song(
        {
            "title": title,
            "language": language,
            "theme": topic["id"],
            "tempo_bpm": 96,
            "mood": "playful",
            "chorus": chorus,
            "verses": use_verses,
            "sections": sections,
            "storyboard": storyboard,
        },
        target_seconds=target_seconds,
    )


def write_song(topic_bundle, language=None, target_seconds=None, use_stub=False, feedback=None):
    """Generate and validate an original toddler song + storyboard."""
    lang = language or C.KIDS_LANGUAGE
    target = int(target_seconds or C.KIDS_VIDEO_SECONDS)
    if use_stub:
        return stub_song(topic_bundle, language=lang, target_seconds=target)

    import llm
    prompt = _build_prompt(topic_bundle, lang, target, feedback=feedback)
    last_err = None
    for attempt in range(3):
        raw = llm.generate_json(prompt, temperature=0.8 if attempt == 0 else 0.65)
        try:
            song = validate_song(raw, target_seconds=target)
            log(f"Song written via {llm.LAST}: '{song['title']}' ({len(song['storyboard'])} scenes)")
            return song
        except ValueError as e:
            last_err = e
            log(f"Song validation retry {attempt + 1}: {e}")
            prompt = _build_prompt(topic_bundle, lang, target, feedback=str(e))
    raise RuntimeError(f"Could not generate valid song: {last_err}")


def write_safe_song(topic_bundle, language=None, target_seconds=None, use_stub=False, use_llm_safety=True):
    """Generate a song and run safety_check; retries once with safety feedback if rejected."""
    import safety_check
    feedback = None
    for attempt in range(2):
        song = write_song(
            topic_bundle,
            language=language,
            target_seconds=target_seconds,
            use_stub=use_stub,
            feedback=feedback,
        )
        rep = safety_check.verify_song(song, use_llm=use_llm_safety and not use_stub)
        if rep["approved"]:
            return song, rep
        feedback = "; ".join(rep.get("issues") or ["Safety/originality check failed"])
        if use_stub:
            raise RuntimeError(f"Stub song failed safety check: {feedback}")
        log(f"Safety check rejected draft (attempt {attempt + 1}): {feedback}")
    raise RuntimeError(f"Song failed safety/originality verification: {feedback}")
