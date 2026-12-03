"""Shared logging and retry helpers for kids-bot."""
import functools
import json
import os
import sys
import time


def log(*args):
    print(*args, flush=True)


def retry(tries=4, delay=5):
    """Retry a function with growing waits. Re-raises the last error."""
    def deco(fn):
        @functools.wraps(fn)
        def wrap(*a, **k):
            last = None
            for i in range(tries):
                try:
                    return fn(*a, **k)
                except Exception as e:
                    last = e
                    log(f"[retry] {fn.__name__} attempt {i + 1}/{tries} failed: {e}")
                    if i < tries - 1:
                        time.sleep(delay * (i + 1))
            raise last
        return wrap
    return deco


def ensure_cartoon_src():
    """Append cartoon-bot/src to sys.path so kids-bot can reuse llm, soundtrack, slots, notify, youtube."""
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    csrc = os.path.join(root, "cartoon-bot", "src")
    if os.path.isdir(csrc) and csrc not in sys.path:
        sys.path.append(csrc)
    return csrc


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
