"""Original toddler song and storyboard writer using free LLMs (Gemini/Groq via cartoon-bot/src/llm.py)."""
import re

import config as C
from util import ensure_cartoon_src, log

ensure_cartoon_src()


def count_syllables(line):
    """Approximate syllable count for English, Hinglish, and Devanagari lines."""
    text = (line or "").strip()
    if not text:
        return 0
    dev = re.findall(r"[\u0900-\u097F]", text)
    if len(dev) > len(text) * 0.4:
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
        return "Write simple toddler Hindi lyrics in Devanagari script with easy words."
    if language == "hinglish":
        return "Hinglish: simple Hindi mixed with easy English, written in Roman script."
    return "Simple English words a 2-year-old knows."


def _build_prompt(topic_bundle, language, target_seconds, feedback=None):
    topic = topic_bundle["topic"]
    cast = topic_bundle["cast"]
    palette = topic_bundle["palette"]
    tempo_bpm = int(topic_bundle.get("tempo_bpm") or (72 if topic_bundle.get("is_bedtime") else 96))
    is_bedtime = bool(topic_bundle.get("is_bedtime"))
    song_secs = max(50, target_seconds - int(C.INTRO_SECONDS + C.OUTRO_SECONDS))
    target_scenes = max(12, min(28, round(song_secs / 4.2)))
    fb_block = f"\nPREVIOUS DRAFT ISSUES TO FIX:\n{feedback}\n" if feedback else ""
    bedtime_note = "\n- Bedtime song: very slow, soft, lullaby feel, ending calmly." if is_bedtime else ""

    return f"""You are the lead creator for "{C.CHANNEL_NAME}", a YouTube channel of 100% original nursery-rhyme videos for toddlers aged 1-5. Every video is Made for Kids.

TODAY'S ASSIGNMENT
Topic: {topic['title_hint']}
Theme: {topic['theme']}
Learning goal: {topic['learning_goal']}
Language: {language} ({_lang_instructions(language)})
Length: {target_seconds} seconds (~{target_scenes} storyboard scenes, 1 scene every 3-5 seconds)
Tempo: {tempo_bpm} BPM
Cast: {', '.join(cast)}
Palette: {palette['name']}
{fb_block}
SONG RULES
- Write an original song: 2 verses + 1 chorus that repeats 2-3 times (sections order: verse, chorus, verse, chorus, optional chorus reprise).
- Each line is 4-8 simple words (around 7-12 syllables). Use repetition, rhyme and a clear rhythm.
- Use words a 2-year-old knows. Say the learning-goal words (numbers, letters, colours) slowly and clearly, and repeat them.
- Include one simple action kids can copy (clap, hop, wave, breathe).
- Be warm, positive and gentle. No fear, conflict, sarcasm, shouting, brands, links or ads.
- Never copy or imitate existing rhymes or channels (no Twinkle Twinkle, Wheels on the Bus, Baby Shark, Cocomelon, etc.).{bedtime_note}

VISUAL RULES (for every scene)
- {C.KIDS_STYLE_PROMPT}, empty background without characters, no text, no watermarks.
- One clear idea per scene, bright and uncluttered.

Return ONE valid JSON object with EXACTLY these keys:
{{
  "title": "short, friendly, max 5 words, no clickbait",
  "mood": "{ 'calm_lullaby' if is_bedtime else 'playful' }",
  "tempo_bpm": {tempo_bpm},
  "language": "{language}",
  "theme": "{topic['id']}",
  "sections": [
    {{"name": "verse_1", "kind": "verse", "lines": ["line 1", "line 2", "line 3", "line 4"]}},
    {{"name": "chorus_1", "kind": "chorus", "lines": ["chorus line 1", "chorus line 2"]}},
    {{"name": "verse_2", "kind": "verse", "lines": ["line 1", "line 2", "line 3", "line 4"]}},
    {{"name": "chorus_2", "kind": "chorus", "lines": ["chorus line 1", "chorus line 2"]}},
    {{"name": "chorus_3", "kind": "chorus", "lines": ["chorus line 1", "chorus line 2"]}}
  ],
  "storyboard": [
    {{
      "scene_id": 1,
      "section": "verse_1",
      "lines": ["line 1"],
      "visual_prompt": "{C.KIDS_STYLE_PROMPT}, empty background without characters, cheerful scene matching {topic['theme']}",
      "action": "wave",
      "characters": ["{cast[0]}"],
      "props": ["star", "cloud"],
      "duration_hint_sec": 4.2
    }}
  ]
}}"""


def validate_song(raw, target_seconds=90):
    """Validate and normalize strict song + storyboard JSON (supports both full storyboard and compact scenes)."""
    if not isinstance(raw, dict):
        raise ValueError("Song output must be a JSON object")
    title = str(raw.get("title") or "").strip()
    title_words = title.split()
    if len(title_words) > 6:
        title = " ".join(title_words[:5])
    if len(title) < 3:
        raise ValueError("Song title missing or too short")

    sections = raw.get("sections") or []
    if not isinstance(sections, list) or len(sections) < 4:
        raise ValueError("Song sections must include 2+ verses and a repeated chorus")

    norm_sections = []
    verses = []
    chorus = list(raw.get("chorus") or [])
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
            if not chorus:
                chorus = list(lines)
        else:
            verses.append(lines)
        norm_sections.append({
            "name": str(sec.get("name") or f"{kind}_{idx + 1}").strip(),
            "kind": kind,
            "lines": lines,
        })

    if not 2 <= len(verses) <= 4:
        raise ValueError(f"Song must have 2-4 verses (got {len(verses)})")
    if not 2 <= len(chorus) <= 4:
        raise ValueError(f"Chorus must have 2-4 lines (got {len(chorus)})")
    if chorus_count < 2:
        raise ValueError(f"Chorus must appear at least twice (found {chorus_count})")

    sb = raw.get("storyboard")
    if not sb and isinstance(raw.get("scenes"), list):
        # Auto-pair compact scenes with section lines
        all_sec_lines = [(s["name"], ln) for s in norm_sections for ln in s["lines"]]
        compact = raw["scenes"]
        sb = []
        for idx, (sec_name, ln) in enumerate(all_sec_lines):
            sc_meta = compact[idx % len(compact)] if compact else {}
            sb.append({
                "scene_id": idx + 1,
                "section": sec_name,
                "lines": [ln],
                "visual_prompt": sc_meta.get("visual_prompt", C.KIDS_STYLE_PROMPT),
                "action": sc_meta.get("action", "bounce"),
                "characters": sc_meta.get("characters", []),
                "props": sc_meta.get("props", ["star", "cloud"]),
                "duration_hint_sec": sc_meta.get("duration_hint_sec", 4.2),
            })

    if not isinstance(sb, list) or len(sb) < 8:
        raise ValueError(f"Storyboard must have at least 8 scenes (got {len(sb or [])})")

    norm_sb = []
    sb_lines = []
    for i, sc in enumerate(sb):
        if not isinstance(sc, dict):
            raise ValueError(f"Storyboard scene {i} must be an object")
        lines = [str(x).strip() for x in (sc.get("lines") or []) if str(x).strip()]
        if not 1 <= len(lines) <= 2:
            raise ValueError(f"Scene {i + 1} must have 1-2 lines (got {len(lines)})")
        for ln in lines:
            wc = len(ln.split())
            if wc < 2 or wc > 14:
                raise ValueError(f"Lyric line word count out of bounds ({wc}, target 4-8): {ln}")
            sb_lines.append(ln)
        dur = float(sc.get("duration_hint_sec") or 4.2)
        dur = max(3.0, min(5.5, dur))
        norm_sb.append({
            "scene_id": i + 1,
            "section": str(sc.get("section") or "verse_1"),
            "lines": lines,
            "visual_prompt": str(sc.get("visual_prompt") or "").strip() or C.KIDS_STYLE_PROMPT,
            "action": str(sc.get("action") or "bounce").strip().lower(),
            "characters": [str(c).strip() for c in (sc.get("characters") or []) if str(c).strip()],
            "props": [str(p).strip() for p in (sc.get("props") or []) if str(p).strip()],
            "duration_hint_sec": dur,
        })

    sec_lines = [ln for sec in norm_sections for ln in sec["lines"]]
    if len(sb_lines) < len(sec_lines) * 0.8:
        raise ValueError(f"Storyboard only covers {len(sb_lines)}/{len(sec_lines)} song lines")

    tempo = int(raw.get("tempo_bpm") or 96)
    tempo = max(64, min(116, tempo))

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
    """Deterministic Sunny Sprouts original song generator (2 verses + 3x chorus, 4-8 words/line)."""
    topic = topic_bundle["topic"]
    cast = topic_bundle["cast"]
    c0 = cast[0]
    c1 = cast[1] if len(cast) > 1 else cast[0]
    cat = topic["category"]
    is_bedtime = bool(topic_bundle.get("is_bedtime")) or cat == "bedtime"
    tempo_bpm = int(topic_bundle.get("tempo_bpm") or (72 if is_bedtime else 96))

    if language == "hindi":
        chorus = [
            "आओ मिलकर गाएँ प्यारा सा गीत",
            "हँसते खेलते सीखें हर नयी रीत",
        ]
        verses = [
            ["छोटा खरगोश कूदे हरी घास पर", "ताली बजाएँ सब मिलकर पास पर", "मीठे से सूरज की किरणें आईं", "प्यारी सी सुबह खुशियाँ लाईं"],
            ["भालू दोस्त संग नाचें गोल गोल", "प्यारे से शब्दों का बजता ढोल", "चिड़िया संग गाएँ मीठा तराना", "खुशियों से महके छोटा आशियाना"],
        ]
        title = "खुशियों का गीत"
    elif language == "hinglish":
        chorus = [
            "Clap your hands aur gaao geet",
            "Seekhein saath hum pyaari reet",
        ]
        verses = [
            ["Pip bunny koode hari ghaas par", "Dheere dheere seekho sab saath par", "Dekho red yellow blue aur green", "Pyaara sa hai yeh morning scene"],
            ["Milo bear sang wave karo haath", "Tara bird gaaye sabke saath", "Haste khelte seekhein har baat", "Khushiyon se bhari hai yeh saath"],
        ]
        title = "Pyaara Morning Geet"
    else:
        bank = {
            "routines": (
                "Splashy Bubble Bath",
                [
                    "Splash and clap, bubbles float high",
                    "Clean and cozy, wave goodbye",
                ],
                [
                    [
                        "Dip your fingers in warm foam",
                        "Bubbles dance in our cozy home",
                        "Wash your hands and wash toes",
                        "Clap your hands, splashy nose",
                    ],
                    [
                        "Rub a little soap so bright",
                        "Rinse the bubbles warm and light",
                        "Wrap up in a yellow towel",
                        "Wave hello to sleepy owl",
                    ],
                ],
            ),
            "bedtime": (
                "Soft Moon Lullaby",
                [
                    "Breathe in slow, close eyes tight",
                    "Soft warm blanket, sweet goodnight",
                ],
                [
                    [
                        "Silver moon glows soft and low",
                        "Gentle breezes rock so slow",
                        "Tuck your cozy bear in bed",
                        "Rest your sleepy little head",
                    ],
                    [
                        "Quiet stars shine calm and bright",
                        "Warm soft pillow feels just right",
                        "Take one gentle breath with me",
                        "Dreamy clouds float peacefully",
                    ],
                ],
            ),
            "colours": (
                "Red Yellow Blue",
                [
                    "Red and yellow, blue and green",
                    "Clap for colours we have seen",
                ],
                [
                    [
                        "Point to red, a berry bright",
                        "Point to yellow sun of light",
                        "Say red slowly, red, red, red",
                        "Wave your hands above your head",
                    ],
                    [
                        "Look at blue up in the sky",
                        "Look at green leaves drifting by",
                        "Say blue slowly, blue and green",
                        "Brightest colours ever seen",
                    ],
                ],
            ),
            "numbers": (
                "Count Five Steps",
                [
                    "One two three four five today",
                    "Hop and clap while we play",
                ],
                [
                    [
                        "Count one cloud up in blue",
                        "Count two shoes waiting for you",
                        "Count three pebbles by the brook",
                        "Count four flowers, take a look",
                    ],
                    [
                        "Count five stars that softly shine",
                        "Hop five times right in line",
                        "Slowly count one, two, three",
                        "Four and five, clap with me",
                    ],
                ],
            ),
        }
        title, chorus, verses = bank.get(
            cat,
            (
                " ".join((topic.get("title_hint") or "Sunny Garden Song").split()[:3]),
                [
                    "Clap your hands and sway today",
                    "Smile together while we play",
                ],
                [
                    [
                        "Morning sun shines soft and bright",
                        "Warm and gentle golden light",
                        "Step by step we learn together",
                        "Happy friends in sunny weather",
                    ],
                    [
                        "Take a breath and wave hello",
                        "Kind and gentle as we grow",
                        "Share a smile and hop around",
                        "Sweetest song we ever found",
                    ],
                ],
            ),
        )

    sections = [
        {"name": "verse_1", "kind": "verse", "lines": verses[0]},
        {"name": "chorus_1", "kind": "chorus", "lines": list(chorus)},
        {"name": "verse_2", "kind": "verse", "lines": verses[1]},
        {"name": "chorus_2", "kind": "chorus", "lines": list(chorus)},
        {"name": "chorus_3", "kind": "chorus", "lines": list(chorus)},
    ]

    song_secs = max(48.0, float(target_seconds) - C.INTRO_SECONDS - C.OUTRO_SECONDS)
    raw_lines = [(sec["name"], sec["kind"], ln) for sec in sections for ln in sec["lines"]]
    while song_secs / max(len(raw_lines), 1) > 4.9 and len(raw_lines) < 34:
        rep_idx = len([s for s in sections if s["kind"] == "chorus"]) + 1
        sections.append({"name": f"chorus_{rep_idx}", "kind": "chorus", "lines": list(chorus)})
        for ln in chorus:
            raw_lines.append((f"chorus_{rep_idx}", "chorus", ln))

    dur_each = round(max(3.2, min(4.9, song_secs / len(raw_lines))), 2)
    actions = ["sway", "breathe"] if is_bedtime else ["bounce", "wave", "clap", "hop", "sway"]
    props_pool = ["moon", "star", "cloud"] if is_bedtime else ["star", "flower", "cloud", "bubble", "sun", "leaf"]

    storyboard = []
    for i, (sec_name, kind, ln) in enumerate(raw_lines):
        chars = [c0, c1] if kind == "chorus" else [cast[i % len(cast)], cast[(i + 1) % len(cast)]]
        chars = list(dict.fromkeys(chars))
        storyboard.append({
            "scene_id": i + 1,
            "section": sec_name,
            "lines": [ln],
            "visual_prompt": (
                f"{C.KIDS_STYLE_PROMPT}, empty background without characters, "
                f"scene about {topic['theme']}, gentle mood"
            ),
            "action": actions[i % len(actions)],
            "characters": chars,
            "props": [props_pool[i % len(props_pool)], props_pool[(i + 1) % len(props_pool)]],
            "duration_hint_sec": dur_each,
        })

    return validate_song(
        {
            "title": title,
            "language": language,
            "theme": topic["id"],
            "tempo_bpm": tempo_bpm,
            "mood": "calm_lullaby" if is_bedtime else "playful",
            "chorus": chorus,
            "verses": verses,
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
