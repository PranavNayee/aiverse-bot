"""Shared free AI image client (Pollinations & Hugging Face FLUX.1-schnell) + safe background removal.

Licenses & limits verified:
  - black-forest-labs/FLUX.1-schnell: Apache-2.0 (commercial use permitted)
  - rembg (MIT) + u2net / u2netp (Apache-2.0, optional; NumPy floodfill fallback built-in)
"""
import io
import os
import re
import time
import urllib.parse
from collections import deque
import numpy as np
import requests
from PIL import Image, ImageFilter

import config as C
from util import log

UNSAFE_PROMPT = re.compile(
    r"\b(nude|naked|nsfw|gore|blood|weapon|gun|knife|scary|monster|horror|celebrity)\b",
    re.I,
)


def _pollinations_fetch(prompt, seed, width=1024, height=1024):
    """Fetch an image from Pollinations using FLUX.1-schnell ('flux')."""
    if UNSAFE_PROMPT.search(prompt):
        raise ValueError("Image prompt blocked by child-safety filter")
    q = urllib.parse.quote(prompt[:600])
    api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    if api_key:
        url = f"https://gen.pollinations.ai/image/{q}"
        headers = {"Authorization": f"Bearer {api_key}"}
    else:
        url = f"https://image.pollinations.ai/prompt/{q}"
        headers = {}

    params = {"width": width, "height": height, "nologo": "true", "seed": int(seed), "model": "flux"}
    last = None
    for attempt in range(2):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=(8, 60))
        except requests.RequestException as e:
            # Fail fast on DNS/offline errors
            raise RuntimeError(f"Pollinations unreachable: {e}") from e
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            im = Image.open(io.BytesIO(r.content)).convert("RGB")
            # Crop tiny bottom strip in case legacy endpoint adds a watermark bar
            if not api_key:
                im = im.crop((0, 0, im.width, int(im.height * 0.94)))
            return im, "pollinations"
        last = f"Pollinations HTTP {r.status_code}"
        if r.status_code in (401, 402, 403):
            raise RuntimeError(last)
        if r.status_code in (429, 500, 502, 503) and attempt == 0:
            time.sleep(3)
            continue
        raise RuntimeError(last)
    raise RuntimeError(last or "Pollinations failed")


def _hf_fetch(prompt, seed, width=1024, height=1024):
    """Fetch an image from Hugging Face Router using Apache-2.0 FLUX.1-schnell."""
    if UNSAFE_PROMPT.search(prompt):
        raise ValueError("Image prompt blocked by child-safety filter")
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise RuntimeError("HF_TOKEN not set")
    model = os.environ.get("KIDS_HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
    try:
        r = requests.post(
            f"https://router.huggingface.co/hf-inference/models/{model}",
            headers={"Authorization": f"Bearer {token}", "Accept": "image/png"},
            json={"inputs": prompt, "parameters": {"width": width, "height": height, "seed": int(seed)}},
            timeout=(8, 90),
        )
    except requests.RequestException as e:
        raise RuntimeError(f"HuggingFace unreachable: {e}") from e
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
        raise RuntimeError(f"HuggingFace HTTP {r.status_code}: {r.text[:140]}")
    return Image.open(io.BytesIO(r.content)).convert("RGB"), f"hf:{model}"


def generate_ai_image(prompt, out_path, provider=None, seed=None, width=1024, height=1024):
    """Generate an image via configured free AI provider chain (pollinations -> hf). Raises on failure."""
    prov = (provider or C.IMAGE_PROVIDER or "auto").strip().lower()
    sd = C.KIDS_SEED if seed is None else int(seed)
    if prov == "procedural":
        raise RuntimeError("IMAGE_PROVIDER=procedural skips AI image calls")
    if prov == "pollinations":
        order = ["pollinations"]
    elif prov == "hf":
        order = ["hf"]
    else:
        order = ["pollinations", "hf"]

    errors = []
    for p in order:
        try:
            if p == "pollinations":
                im, used = _pollinations_fetch(prompt, sd, width=width, height=height)
            else:
                im, used = _hf_fetch(prompt, sd, width=width, height=height)
            os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
            im.save(out_path)
            log(f"AI image generated via {used}: {out_path}")
            return out_path, used
        except Exception as e:
            errors.append(f"{p}: {e}")
    raise RuntimeError("All AI image providers failed: " + " | ".join(errors))


def remove_background(raw_path, cutout_path):
    """Remove plain background into transparent RGBA PNG. Uses rembg (u2net, Apache-2.0) if installed,
    else pure-NumPy corner-seeded floodfill + soft feathering."""
    src = Image.open(raw_path).convert("RGBA")
    try:
        from rembg import remove, new_session  # type: ignore
        session = new_session("u2net")
        out = remove(src, session=session)
        os.makedirs(os.path.dirname(os.path.abspath(cutout_path)), exist_ok=True)
        out.save(cutout_path)
        return cutout_path, "rembg:u2net"
    except Exception:
        pass

    # Built-in corner floodfill matte (zero dependencies, ideal for plain light backgrounds)
    arr = np.array(src, dtype=np.uint8)
    rgb = arr[:, :, :3].astype(np.int16)
    h, w = rgb.shape[:2]
    corners = np.array([rgb[0, 0], rgb[0, w - 1], rgb[h - 1, 0], rgb[h - 1, w - 1]])
    bg_col = np.median(corners, axis=0)
    dist = np.linalg.norm(rgb - bg_col, axis=2)
    is_bg_cand = dist < 44.0

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for sx, sy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if is_bg_cand[sy, sx]:
            visited[sy, sx] = True
            q.append((sy, sx))
    # Also seed top/side border pixels close to bg color
    for x in range(0, w, 4):
        for y in (0, h - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))

    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    alpha = np.where(visited, 0, 255).astype(np.uint8)
    alpha_im = Image.fromarray(alpha, mode="L").filter(ImageFilter.GaussianBlur(radius=1.2))
    arr[:, :, 3] = np.minimum(arr[:, :, 3], np.array(alpha_im, dtype=np.uint8))
    out = Image.fromarray(arr, mode="RGBA")
    bbox = out.getbbox()
    if bbox:
        out = out.crop(bbox)
    os.makedirs(os.path.dirname(os.path.abspath(cutout_path)), exist_ok=True)
    out.save(cutout_path)
    return cutout_path, "floodfill"
