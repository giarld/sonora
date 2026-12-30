"""Sonora desktop and command-line tools."""

import json
import os
import sys
from pathlib import Path
from uuid import uuid4

VERSION = "1.2.0"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "build" / "assets"
MAC = sys.platform == "darwin"
WINDOWS = sys.platform == "win32"


def data_home():
    if MAC:
        base = Path.home() / "Library/Application Support"
    elif WINDOWS:
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path.home() / ".local/share"
    return Path(os.environ.get("SONORA_HOME", base / "Sonora")).expanduser().resolve()


def read_json(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def atomic(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    pending = path.with_name(f".{uuid4().hex}.tmp")
    try:
        pending.write_bytes(content)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def write_json(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2).encode())
