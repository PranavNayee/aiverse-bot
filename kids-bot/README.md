# kids-bot — Original 16:9 Toddler Nursery-Rhyme Video Generator

`kids-bot` extends `aiverse-bot` to automatically create original, child-safe, 16:9 1080p nursery-rhyme videos (60–150 seconds) using **100% free tools and commercial-safe open models**.

It reuses `cartoon-bot/src/` (`llm.py`, `voice.py`, `soundtrack.py`, `slots.py`, `notify.py`, `youtube.py`) and `Sheru-bot/stitch.py` patterns, with `DRY_RUN=true` and `REVIEW_MODE=approve` enabled by default.

---

## Setup

### 1. Prerequisites
- Python 3.11+
- `ffmpeg` and `ffprobe` on `PATH` (macOS: `brew install ffmpeg`; Ubuntu: `bash .github/setup-media.sh`)

```bash
pip install -r kids-bot/requirements.txt
```

### 2. Environment Variables (Optional for Full AI Generation)
- `GEMINI_API_KEY` and/or `GROQ_API_KEY` — free-tier LLM lyrics, storyboard & safety check
- `POLLINATIONS_API_KEY` (optional) and/or `HF_TOKEN` (optional) — free AI backgrounds & cast cutouts (falls back automatically to cute procedural 2D sprites & storybook scenes)
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` — preview delivery & `/post` / `/skip` approval
- `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` — YouTube Data API v3 upload (only used when `DRY_RUN=false`)

Core configuration defaults (`kids-bot/src/config.py`):
- `KIDS_LANGUAGE=english` (`english | hindi | hinglish`)
- `KIDS_VIDEO_SECONDS=90` (`60..150`)
- `MUSIC_PROVIDER=auto` (`auto | acestep | tts_bed`)
- `IMAGE_PROVIDER=auto` (`auto | pollinations | hf | procedural`)
- `DRY_RUN=true`
- `REVIEW_MODE=approve` (enforced for the first 20 uploads)

### 3. Run Locally
```bash
# Offline stub dry-run (zero API keys needed)
python kids-bot/src/kids_main.py --theme "bath time" --stub --dry-run

# Full AI lyrics + Edge TTS + procedural/AI visuals (dry-run)
python kids-bot/src/kids_main.py --theme "colours" --dry-run

# Resume an existing episode folder
python kids-bot/src/kids_main.py --episode-id 20261203_120000_routine_bath_time

# Run offline verification suite
python kids-bot/tests/offline_test.py
```

### 4. Optional Free GPU Singing Audio (Kaggle / Colab)
1. Generate the lyrics & storyboard first:
   ```bash
   python kids-bot/src/kids_main.py --theme "bath time" --stop-after song
   ```
2. Open [kids-bot/notebooks/acestep_kids_song.ipynb](notebooks/acestep_kids_song.ipynb) on a free Kaggle or Google Colab T4 GPU, upload `kids-bot/work/<episode_id>/song.json`, and download `acestep_song.wav`.
3. Place the file at `kids-bot/work/<episode_id>/acestep_song.wav` and resume:
   ```bash
   MUSIC_PROVIDER=acestep python kids-bot/src/kids_main.py --episode-id <episode_id>
   ```

---

## Free Providers, Limits & Licenses

| Component | Provider / Tool | Free-Tier Limits | License | Commercial Use |
|---|---|---|---|---|
| Lyrics & Safety LLM | Google Gemini API (Free Tier) | RPM / TPM / RPD per project (Flash & Flash-Lite models free without billing card) | Google API Terms | Yes (check Google AI Studio ToS; free-tier prompts may be used by Google to improve models) |
| Lyrics & Safety Fallback | Groq API (Free Tier) | ~30 RPM, ~1,000 RPD, ~8k–30k TPM, ~200k TPD (model-dependent) | Open-weight models (Llama / Qwen / GPT-OSS; Apache-2.0 / Llama Community) | Yes (subject to each model license) |
| Singing Audio (Optional GPU) | ACE-Step v1.0 / v1.5 | Free on user laptop or free Kaggle/Colab T4 GPU quota | **Apache-2.0** (v1.0) / **MIT** (v1.5) | **Yes** |
| Vocals Fallback | `edge-tts` (Microsoft Edge Neural TTS) | Free online neural TTS; offline chime-guide fallback built in | `edge-tts` package: **LGPL-3.0** | Library is LGPL-3.0; Microsoft online TTS service is unofficial/best-effort |
| Instrumental Bed Fallback | Built-in NumPy Synthesizer (`music.py`) | Unlimited, offline, CPU-only | Project code (original synthesis) | **Yes** |
| AI Images (Optional) | Pollinations (`model=flux` -> FLUX.1-schnell) | `gen.pollinations.ai` uses free starter/quest key (`POLLINATIONS_API_KEY`); anonymous `image.pollinations.ai` may rate-limit | Underlying `FLUX.1-schnell`: **Apache-2.0** | **Yes** (pinned to `flux` / FLUX.1-schnell; `FLUX.1-dev` excluded) |
| AI Images Fallback | Hugging Face Inference (`FLUX.1-schnell`) | Free heavy-GPU serverless credits are tightly restricted (`402` without credits); fails fast | `black-forest-labs/FLUX.1-schnell`: **Apache-2.0** | **Yes** |
| Background Removal | Built-in NumPy Floodfill / Optional `rembg` (`u2net`) | Unlimited local CPU | Built-in: project code; `rembg`: **MIT**, `u2net`: **Apache-2.0** | **Yes** |
| 2D Rendering & Audio Mix | Pillow, NumPy, FFmpeg | Unlimited local CPU | Pillow: **HPND/MIT-CMU**, NumPy: **BSD-3**, FFmpeg: **LGPL/GPL** | **Yes** |

---

## KNOWN LIMITS (2.5D Cut-out vs True 3D Animation)

- **No true 3D camera, skeletal deformation, or cloth/water physics:** Characters are 2D front-facing layered/procedural sprites with squash-and-stretch, rotation sway, blinking, waving arms, and audio-driven mouth shapes—they cannot turn smoothly in 3D space (profile/back views) or pick up arbitrary 3D objects with inverse kinematics.
- **No continuous lip phoneme visemes:** Mouth shapes are driven by RMS audio amplitude (`0..4` openness) rather than phoneme-level jaw/tongue articulation.
- **TTS fallback is spoken-chanted, not true melodic singing:** Without the optional ACE-Step GPU notebook, `edge-tts` delivers slow, cheerful rhythmic speech over a synthesized melody rather than pitched singing vocals.
- **Cut-out consistency on AI images:** Free text-to-image models with a fixed seed still exhibit minor pose/proportion drift across generations, so caching one cutout per character across all episodes is essential (and procedural sprites remain the most deterministic fallback).
