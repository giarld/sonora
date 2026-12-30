"""Validate the build-time model flow without credentials or real downloads."""

import hashlib
from unittest.mock import Mock

import huggingface_hub as hub
import pytest

from scripts import bundle_model as model


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    source = tmp_path / "source"
    destination = tmp_path / "build/models/neutts-mini-1"
    metadata = {}
    for name, data in (("weights.gguf", b"model"), ("licenses/NOTICE", b"license")):
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        metadata[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    monkeypatch.setattr(model, "FILES", metadata)
    monkeypatch.setattr(model, "ROOT", tmp_path)
    monkeypatch.setattr(model, "BUNDLED", destination)
    monkeypatch.delenv("SONORA_MODEL_SOURCE", raising=False)
    monkeypatch.setattr(hub, "get_token", Mock(return_value=None))
    monkeypatch.setattr(hub, "try_to_load_from_cache", Mock(return_value=None))
    monkeypatch.setattr(
        hub, "hf_hub_download", Mock(side_effect=AssertionError("Unexpected network call"))
    )
    return source, destination


def test_build_reuses_verified_files_and_excludes_extras(snapshot, monkeypatch):
    source, destination = snapshot
    (source / "token").write_text("ignore this")
    monkeypatch.setenv("SONORA_MODEL_SOURCE", str(source))
    model.prepare()
    assert not (destination / "token").exists()
    monkeypatch.delenv("SONORA_MODEL_SOURCE")
    (destination / "scratch.gguf").write_bytes(b"extra")
    flags = model.data_flags()
    assert flags.count("--add-data") == len(model.FILES)
    assert not any("scratch" in flag for flag in flags)
    hub.try_to_load_from_cache.assert_not_called()
    hub.get_token.assert_not_called()


def test_cache_only_needs_no_sign_in(snapshot):
    source, destination = snapshot
    hub.try_to_load_from_cache.side_effect = lambda **kw: str(source / kw["filename"])
    model.prepare()
    model.verify(destination)
    hub.get_token.assert_not_called()
    hub.hf_hub_download.assert_not_called()


@pytest.mark.parametrize("damaged_cache", [False, True])
def test_fetch_only_damaged_weight_at_pinned_revision(snapshot, monkeypatch, damaged_cache):
    source, destination = snapshot
    monkeypatch.setenv("SONORA_MODEL_SOURCE", str(source))
    model.prepare()
    monkeypatch.delenv("SONORA_MODEL_SOURCE")
    weight = destination / "weights.gguf"
    weight.write_bytes(b"wrong")
    hub.get_token.return_value = "authorized"
    if damaged_cache:
        hub.try_to_load_from_cache.return_value = str(weight)
    download = Mock(return_value=str(source / weight.name))
    monkeypatch.setattr(hub, "hf_hub_download", download)
    model.prepare()
    model.verify(destination)
    download.assert_called_once_with(
        repo_id=model.MANIFEST["repo"],
        revision=model.MANIFEST["revision"],
        filename=weight.name,
        token=True,
        force_download=damaged_cache,
    )


def test_no_access_stops_before_packaging(snapshot):
    with pytest.raises(SystemExit, match="hf auth login"):
        model.data_flags()
    hub.hf_hub_download.assert_not_called()


def test_bad_offline_snapshot_does_not_change_build_tree(snapshot, monkeypatch):
    source, destination = snapshot
    monkeypatch.setenv("SONORA_MODEL_SOURCE", str(source))
    (source / "licenses/NOTICE").write_bytes(b"changed")
    with pytest.raises(ValueError, match="NOTICE"):
        model.prepare()
    assert not destination.exists()
    hub.try_to_load_from_cache.assert_not_called()
    hub.hf_hub_download.assert_not_called()
