import base64
import hashlib
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
import soundfile as sf
from neutts import NeuTTSMini

from scripts import bundle_model
from studio import MAC, audio, install
from studio.cli import cli
from studio.desktop import Bridge
from studio.engine import BUILTIN, Engine, split_text


@pytest.fixture
def samples():
    return (0.25 * np.sin(np.arange(audio.RATE * 2) * 0.12)).astype("float32")


def test_neutts_contract():
    assert {row["id"] for row in BUILTIN} == set(NeuTTSMini.SPEAKERS)
    assert len(BUILTIN) == 20
    assert bundle_model.MANIFEST["revision"] == bundle_model._hub.RELEASE
    for f in [NeuTTSMini.BACKBONE_FILE, NeuTTSMini.DECODER_FILE, NeuTTSMini.ENCODER_FILE]:
        assert bundle_model.FILES[f]["size"] > 1000000


def test_verify_missing_bad_and_valid(tmp_path):
    model = tmp_path / "test"
    files = {"test": {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}}
    with pytest.raises(FileNotFoundError):
        bundle_model.verify(tmp_path, files)
    model.write_bytes(b"def")
    with pytest.raises(ValueError):
        bundle_model.verify(tmp_path, files)
    model.write_bytes(b"abc")
    bundle_model.verify(tmp_path, files)


@pytest.mark.parametrize(
    "text,lang,limit",
    [
        ("清风带来了海上的消息。" * 61, "zh", 64),
        ("A beautiful day. " * 40, "en", 225),
        ("字" * 600, "zh", 64),
    ],
)
def test_split(text, lang, limit):
    parts = list(split_text(text, lang))
    assert max(map(len, parts)) <= limit
    assert "".join(parts).replace(" ", "") == text.replace(" ", "")


def test_edit_ranges(samples):
    track = samples.copy()
    cropped = audio.edit(samples, "trim", 0.25, 0.75)
    np.testing.assert_equal(cropped, samples[6000:18000])
    cut = audio.edit(samples, "cut", 0.25, 0.75)
    np.testing.assert_equal(cut, np.r_[samples[:6000], samples[18000:]])
    muted = audio.edit(samples, "mute", 0.5, 1.0)
    assert not np.any(muted[12000:24000])
    np.testing.assert_equal(muted[:12000], samples[:12000])
    assert audio.edit(samples, "fade-out")[-1] == 0
    assert audio.edit(samples, "fade-in", 0.5, 1.0)[12000] == 0
    assert np.max(abs(audio.edit(samples, "gain", gain=2))) == pytest.approx(0.5)
    np.testing.assert_equal(track, samples)
    for params in [("trim", 0, 3), ("cut", 0, 2), ("trim", 1, 1), ("mute", -1, 0.5)]:
        with pytest.raises(ValueError):
            audio.edit(samples, *params)


def test_speed_audio_io(tmp_path, samples):
    result = audio.mix(samples, 1.25, 1.5)
    assert len(result) == 38400
    assert np.max(abs(result)) > 0.25
    path = tmp_path / "声屿.wav"
    path.write_bytes(audio.wav(result))
    assert sf.info(path).samplerate == 24000
    np.testing.assert_allclose(result, audio.read(path), atol=1 / 32768)


def test_voice_requires_consent_and_short_audio(tmp_path, samples):
    engine = Engine(tmp_path)
    path = tmp_path / "my test.wav"
    with pytest.raises(ValueError, match="授权"):
        engine.clone("a", path, "hello", "en", False)
    sf.write(path, np.tile(samples, 11), audio.RATE)
    with pytest.raises(ValueError, match="20"):
        engine.clone("a", path, "hello", "en", True)


def test_clone_reload_and_delete(tmp_path, samples):
    engine = Engine(tmp_path)
    path = tmp_path / "sample.wav"
    sf.write(path, samples, audio.RATE)
    mini = Mock()

    def encode(*args, save_as, **kw):
        Path(save_as).write_bytes(b"encoded")

    mini.add_voice.side_effect = encode
    engine.model = Mock(return_value=mini)
    voice = engine.clone("我的声音", path, "hello", "en", True)
    assert engine.clones() == [voice]
    assert list(engine.store.glob("*.wav")) == []
    engine = Engine(tmp_path)
    mini = Mock()
    mini.infer.return_value = samples
    engine.model = Mock(return_value=mini)
    engine._mini = mini
    engine.speak("hello", voice["id"])
    assert mini.add_voice.call_args.args[1].suffix == ".mtv"
    mini.infer.assert_called_once_with("hello", speaker=voice["id"], language="en")
    engine.remove_clone(voice["id"])
    assert not engine.clones()
    assert not list(engine.store.iterdir())


def test_no_model_no_hub(tmp_path, monkeypatch):
    engine = Engine(tmp_path)
    engine.folder = tmp_path
    monkeypatch.setattr(
        bundle_model._hub, "download", lambda *a: pytest.fail("runtime must stay offline")
    )
    with pytest.raises(ValueError, match="内置模型"):
        engine.speak("早上好", "lin")


def test_cli_edit_and_overwrite_guard(tmp_path, samples, capsys):
    path = tmp_path / "in.wav"
    sf.write(path, samples, audio.RATE)
    out = tmp_path / "out.wav"
    cmd = ["edit", str(path), "--op", "trim", "--start", "0.1", "--end", "1.5", "-o", str(out)]
    assert cli(cmd) == 0
    assert json.loads(capsys.readouterr().out)["seconds"] == 1.4
    assert cli(cmd) == 1
    assert cli([*cmd, "--force"]) == 0


def test_history_and_audio_bridge(tmp_path, samples):
    bridge = Bridge(Engine(tmp_path))
    bridge.save({"current": "new"}, 42)
    bridge.save({"current": "old"}, 41)
    assert json.loads((tmp_path / "studio.json").read_text())["current"] == "new"
    key = bridge._store(samples)["id"]
    assert base64.b64decode(bridge.audio_chunk(key, 0)) == audio.wav(samples)
    new = bridge.edit(key, "trim", 0.5, 1.5)
    assert new["id"] != key and new["seconds"] == 1
    bridge.discard([new["id"]])
    assert bridge._track(key).exists()
    with pytest.raises(ValueError):
        bridge.discard(["../../bad"])


def test_skill_updates_managed_files_only(tmp_path, monkeypatch):
    source = tmp_path / "skill"
    source.write_bytes(b"v1")
    monkeypatch.setattr(install, "SKILL_SOURCE", source)
    base = tmp_path / "skills"
    assert install.install_skill(base)["current"]
    source.write_bytes(b"v2")
    assert not install.skill_state(base)["current"]
    dest = Path(install.install_skill(base)["path"]) / "SKILL.md"
    assert dest.read_bytes() == b"v2"
    dest.write_bytes(b"personal")
    with pytest.raises(ValueError):
        install.install_skill(base)
    assert dest.read_bytes() == b"personal"


@pytest.mark.skipif(not MAC, reason="macOS launcher")
def test_mac_install(tmp_path, monkeypatch):
    path = tmp_path / "path with spaces" / "sonora"
    profile = tmp_path / "profile"
    monkeypatch.setattr(install, "LAUNCHER", path)
    monkeypatch.setattr(install, "PROFILE", profile)
    assert install.install_cli()["installed"]
    assert not profile.exists()
    assert subprocess.check_output([path, "--version"]).strip()
    install.install_cli(True)
    install.install_cli(True)
    assert profile.read_text().count(install.MARKER) == 1
    path.write_text("unrelated")
    with pytest.raises(ValueError):
        install.install_cli()
    assert path.read_text() == "unrelated"


@pytest.mark.skipif(not Engine().status()["ready"], reason="build weights not staged")
def test_real_inference(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    engine = Engine(tmp_path)
    data = engine.speak("早上好，欢迎来到这里。", "lin")
    assert np.max(abs(data)) > 0.01
    assert len(data) > audio.RATE
