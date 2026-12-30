"""Verify the pinned NeuTTS files and stage only the ones needed for packaging."""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from neutts import _hub

from studio import ROOT
from studio.engine import BUNDLED

MANIFEST = json.loads(Path(__file__).with_name("model-files.json").read_text(encoding="utf-8"))
FILES = MANIFEST["files"]


def checksum(path, entry):
    with path.open("rb") as f:
        if "sha256" in entry:
            return hashlib.file_digest(f, "sha256").hexdigest()
        # Small files are ordinary Git blobs, not LFS objects.
        tag = f"blob {entry['size']}\0".encode()
        return hashlib.sha1(tag + f.read(), usedforsecurity=False).hexdigest()


def matches(path, entry):
    return (
        path.is_file()
        and path.stat().st_size == entry["size"]
        and checksum(path, entry) == (entry.get("sha256") or entry.get("gitBlob"))
    )


def verify(folder, files=None):
    for name, entry in (FILES if files is None else files).items():
        path = folder / name
        if not path.is_file():
            raise FileNotFoundError(f"Missing NeuTTS file: {name}")
        if not matches(path, entry):
            raise ValueError(f"File does not match the pinned NeuTTS revision: {name}")


def source_file(name, entry):
    explicit = os.environ.get("SONORA_MODEL_SOURCE")
    if explicit:
        # An explicit source supports fully offline builds. Never fall back to a network request.
        return Path(explicit).expanduser().resolve() / name

    from huggingface_hub import get_token, hf_hub_download, try_to_load_from_cache

    args = dict(repo_id=MANIFEST["repo"], revision=MANIFEST["revision"], filename=name)
    cached = try_to_load_from_cache(**args)
    if isinstance(cached, str) and matches(Path(cached), entry):
        return Path(cached)

    if not get_token():
        raise SystemExit(
            f"Missing or invalid NeuTTS file: {name}. Request access at "
            f"https://huggingface.co/{MANIFEST['repo']} and run 'hf auth login' in the build "
            "environment, or set SONORA_MODEL_SOURCE to an authorized local snapshot."
        )
    print(f"Downloading {name} from {MANIFEST['repo']} ...", flush=True)
    try:
        # Bypass a damaged cache entry for this file without fetching the rest of the model.
        return Path(hf_hub_download(**args, token=True, force_download=isinstance(cached, str)))
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        reason = f"HTTP {code}" if code else type(exc).__name__
        raise SystemExit(
            f"Could not download {name} ({reason}). Check the network and model access, "
            "or set SONORA_MODEL_SOURCE to an authorized local snapshot."
        ) from None


def prepare():
    if MANIFEST["revision"] != _hub.RELEASE or MANIFEST["repo"] != _hub.REPO:
        raise ValueError("The pinned model revision does not match the installed NeuTTS library.")
    pending = {name: entry for name, entry in FILES.items() if not matches(BUNDLED / name, entry)}
    if not pending:
        return
    BUNDLED.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUNDLED.parent) as tmp:
        stage = Path(tmp)
        for name, entry in pending.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_file(name, entry), target)
            verify(stage, {name: entry})
        # All replacement files must pass verification before changing the build tree.
        for name in pending:
            target = BUNDLED / name
            target.parent.mkdir(parents=True, exist_ok=True)
            (stage / name).replace(target)


def data_flags():
    prepare()
    flags = []
    for name in FILES:
        path = BUNDLED / name
        flags.extend(["--add-data", f"{path}:{path.parent.relative_to(ROOT)}"])
    return flags


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, help="Verify an existing directory without downloading")
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        prepare()
    print(
        f"NeuTTS Mini 1 · verified {len(FILES)} files ({sum(f['size'] for f in FILES.values()):,} bytes)"
    )
