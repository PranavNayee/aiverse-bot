"""Child-safety & originality gate for kids-bot lyrics and storyboards.

Layer 1 (always runs, offline):
  - Rejects unsafe/scary/violent words, brands, channel names, URLs, ads, and PII.
  - Checks every lyric line against common nursery-rhyme lines to prevent copying or close imitation.

Layer 2 (when LLM keys are configured):
  - Second independent LLM pass verifying age-appropriateness (ages 1-5) and originality.
"""
import difflib
import os
import re

from util import ensure_cartoon_src, log

ensure_cartoon_src()

# Forbidden brands, existing channels, unsafe concepts, ads, and PII indicators
BANNED_TERMS = re.compile(
    r"\b("
    r"cocomelon|jj|pinkfong|baby\s+shark|blippi|peppa(?:\s+pig)?|disney|paw\s+patrol|super\s+simple|"
    r"little\s+baby\s+bum|chu\s*chu\s*tv|vlad\s+and\s+niki|diana\s+and\s+roma|baby\s*bus|"
    r"loo\s*loo\s*kids|dave\s+and\s+ava|mickey\s+mouse|elmo|sesame\s+street|elsa|spiderman|"
    r"superman|barbie|pokemon|dora|thomas\s+the\s+tank|humpty\s+dumpty|old\s+macdonald|"
    r"johny\s+johny|miss\s+polly|incy\s+wincy|itsy\s+bitsy|jack\s+and\s+jill|"
    r"kill|blood|gore|weapon|gun|knife|sword|bomb|fight|punch|hit|scary|monster|ghost|zombie|"
    r"demon|witch|horror|dead|death|die|alcohol|beer|wine|cigarette|vape|drug|sexy|nude|naked|"
    r"nsfw|hate|stupid|idiot|shut\s+up|buy\s+now|subscribe\s+now\s+or|click\s+the\s+link|"
    r"promo\s+code|discount|sponsor|http|https|www\.|\.com|@gmail"
    r")\b",
    re.I,
)

EMAIL_OR_PHONE = re.compile(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\+?\d[\d\s-]{8,}\d)")

# Curated corpus of well-known nursery-rhyme & kids-channel lines to check originality against
KNOWN_RHYME_LINES = [
    "twinkle twinkle little star",
    "how i wonder what you are",
    "up above the world so high",
    "like a diamond in the sky",
    "the wheels on the bus go round and round",
    "all through the town",
    "the wipers on the bus go swish swish swish",
    "the horn on the bus goes beep beep beep",
    "baa baa black sheep have you any wool",
    "yes sir yes sir three bags full",
    "johny johny yes papa",
    "eating sugar no papa",
    "telling lies no papa",
    "open your mouth ha ha ha",
    "baby shark doo doo doo doo doo doo",
    "mommy shark doo doo doo doo doo doo",
    "daddy shark doo doo doo doo doo doo",
    "old macdonald had a farm",
    "e i e i o",
    "humpty dumpty sat on a wall",
    "humpty dumpty had a great fall",
    "row row row your boat",
    "gently down the stream",
    "merrily merrily merrily merrily",
    "life is but a dream",
    "five little monkeys jumping on the bed",
    "one fell off and bumped his head",
    "mama called the doctor and the doctor said",
    "no more monkeys jumping on the bed",
    "head shoulders knees and toes",
    "eyes and ears and mouth and nose",
    "rain rain go away",
    "come again another day",
    "london bridge is falling down",
    "my fair lady",
    "mary had a little lamb",
    "its fleece was white as snow",
    "hickory dickory dock",
    "the mouse ran up the clock",
    "jack and jill went up the hill",
    "to fetch a pail of water",
    "if you are happy and you know it clap your hands",
    "ring a ring o roses",
    "a pocket full of posies",
    "pat a cake pat a cake baker man",
    "bake me a cake as fast as you can",
    "itsy bitsy spider climbed up the water spout",
    "down came the rain and washed the spider out",
    "one two buckle my shoe",
    "three four shut the door",
    "rock a bye baby on the treetop",
    "are you sleeping brother john",
    "frere jacques frere jacques",
    "chanda mama door ke",
    "machli jal ki rani hai",
    "jeevan uska paani hai",
    "lakdi ki kathi kathi pe ghoda",
    "nani teri morni ko mor le gaye",
    "aalu kachaloo beta kahan gaye the",
]

_STOP = {"the", "a", "an", "and", "or", "in", "on", "at", "to", "of", "is", "are", "my", "your", "our"}


def _normalize(text):
    text = re.sub(r"[^\w\s\u0900-\u097F]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", text).strip()


def _content_words(norm_text):
    return [w for w in norm_text.split() if w not in _STOP]


def check_originality(lines):
    """Return list of close-match errors against KNOWN_RHYME_LINES."""
    issues = []
    norm_corpus = [(_normalize(ref), _content_words(_normalize(ref)), ref) for ref in KNOWN_RHYME_LINES]

    for line in lines:
        nl = _normalize(line)
        if not nl:
            continue
        cw = _content_words(nl)
        for nref, ref_cw, orig_ref in norm_corpus:
            if nl == nref:
                issues.append(f"Line '{line}' matches existing rhyme '{orig_ref}'")
                break
            ratio = difflib.SequenceMatcher(None, nl, nref).ratio()
            if ratio >= 0.72:
                issues.append(f"Line '{line}' is too similar ({ratio:.2f}) to '{orig_ref}'")
                break
            # Check 4-gram overlap of content words (or 3-gram for very short hooks)
            n = 3 if len(ref_cw) <= 4 else 4
            if len(cw) >= n and len(ref_cw) >= n:
                line_ngrams = {tuple(cw[i:i + n]) for i in range(len(cw) - n + 1)}
                ref_ngrams = {tuple(ref_cw[i:i + n]) for i in range(len(ref_cw) - n + 1)}
                if line_ngrams & ref_ngrams:
                    issues.append(f"Line '{line}' shares phrase with existing rhyme '{orig_ref}'")
                    break
    return issues


def check_deterministic(song):
    """Run local safety + originality checks across title, lyrics, and storyboard."""
    issues = []
    texts = [song.get("title", "")]
    lyric_lines = []
    for sec in song.get("sections", []):
        for ln in sec.get("lines", []):
            lyric_lines.append(ln)
            texts.append(ln)
    for sc in song.get("storyboard", []):
        texts.append(sc.get("visual_prompt", ""))
        texts.extend(sc.get("props", []))
        for ln in sc.get("lines", []):
            if ln not in lyric_lines:
                lyric_lines.append(ln)
                texts.append(ln)

    combined = "\n".join(texts)
    m = BANNED_TERMS.search(combined)
    if m:
        issues.append(f"Banned or unsafe term found: '{m.group(0)}'")
    if EMAIL_OR_PHONE.search(combined):
        issues.append("Personal contact info (email/phone) detected in content")

    issues.extend(check_originality(lyric_lines))
    return issues


def _llm_review(song):
    import llm
    lines = [ln for sec in song.get("sections", []) for ln in sec.get("lines", [])]
    scenes = [sc.get("visual_prompt", "") for sc in song.get("storyboard", [])]
    prompt = f"""You are a child-safety and originality reviewer for toddler YouTube videos (ages 1-5).
Review this song title, lyrics, and scene descriptions:

Title: {song.get('title')}
Lyrics:
{chr(10).join('- ' + x for x in lines)}

Visual scenes:
{chr(10).join('- ' + x for x in scenes)}

Check strictly:
1. Age-appropriate, positive, gentle, non-scary for ages 1-5.
2. Zero violence, weapons, danger, brands, ads, personal data, or clickbait.
3. Originality: NOT copying or imitating existing nursery rhymes (Twinkle Twinkle, Baby Shark, Wheels on the Bus, CoComelon, etc.).

Reply with ONE valid JSON object:
{{
  "approved": true,
  "safety_ok": true,
  "originality_ok": true,
  "issues": [],
  "suggestions": []
}}"""
    res = llm.generate_json(prompt, temperature=0.2)
    return {
        "approved": bool(res.get("approved", False)) and bool(res.get("safety_ok", True)) and bool(res.get("originality_ok", True)),
        "safety_ok": bool(res.get("safety_ok", True)),
        "originality_ok": bool(res.get("originality_ok", True)),
        "issues": [str(x) for x in (res.get("issues") or []) if str(x).strip()],
        "suggestions": [str(x) for x in (res.get("suggestions") or []) if str(x).strip()],
        "provider": llm.LAST,
    }


def verify_song(song, use_llm=True):
    """Run deterministic checks + optional LLM safety/originality pass. Returns report dict."""
    det_issues = check_deterministic(song)
    if det_issues:
        return {
            "approved": False,
            "safety_ok": False,
            "originality_ok": False,
            "issues": det_issues,
            "llm_checked": False,
        }

    has_keys = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GROQ_API_KEY"))
    if use_llm and has_keys:
        try:
            rep = _llm_review(song)
            rep["llm_checked"] = True
            if not rep["approved"] and not rep["issues"]:
                rep["issues"] = ["LLM safety reviewer did not approve draft"]
            log(f"Safety check via {rep.get('provider')}: approved={rep['approved']}")
            return rep
        except Exception as e:
            log(f"Safety LLM check failed ({e}); keeping deterministic pass only if offline")
            raise RuntimeError(f"Safety LLM pass failed: {e}") from e

    return {
        "approved": True,
        "safety_ok": True,
        "originality_ok": True,
        "issues": [],
        "llm_checked": False,
    }
