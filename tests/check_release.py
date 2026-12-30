"""Smoke test an extracted Mac app with no user login or pre-existing data."""

import json
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf


def install_command(app, temp, env, version):
    # Exercise the same installer as Settings against the extracted binary, never the user's profile.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from studio import install

    launcher = temp / ".local/bin/sonora"
    profile = temp / ".zshrc"
    with (
        patch.object(install, "LAUNCHER", launcher),
        patch.object(install, "PROFILE", profile),
        patch.object(sys, "executable", str(app / "Contents/MacOS/Sonora")),
        patch.object(sys, "frozen", True, create=True),
    ):
        assert install.install_cli()["installed"] and not profile.exists()
        assert subprocess.check_output([launcher, "--version"], env=env, text=True).strip() == version
        assert install.install_cli(True)["installed"]
        assert install.install_cli(True)["installed"]
        assert profile.read_text().count(install.MARKER) == 1
    output = subprocess.check_output(
        ["/bin/zsh", "-f", "-c", 'source "$HOME/.zshrc" && sonora status'], env=env, cwd=temp
    )
    assert json.loads(output)["ready"]
    print("CLI install, PATH and version OK", version)
    return launcher


def check(app, temp):
    env = {"HOME": str(temp), "PATH": "/usr/bin:/bin", "HF_HUB_OFFLINE": "1", "SONORA_HOME": str(temp)}
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    binary = install_command(app, temp, env, info["CFBundleShortVersionString"])

    def cli(*args):
        result = subprocess.check_output([binary, *args], cwd=temp, env=env)
        return json.loads(result)

    def synth(name, text, voice):
        path = temp / (name + ".wav")
        result = cli("say", "--voice", voice, "--text", text, "-o", path)
        samples, rate = sf.read(path)
        assert rate == 24000 and np.max(abs(samples)) > 0.001 and result["seconds"] > 0.25
        print(name, result["seconds"], "seconds")
        return path

    assert info.get("NSMicrophoneUsageDescription")
    assert set(info["CFBundleLocalizations"]) == {"en", "zh-Hans"}
    for language in info["CFBundleLocalizations"]:
        strings = app / f"Contents/Resources/{language}.lproj/InfoPlist.strings"
        subprocess.run(["plutil", "-lint", strings], check=True)
    for preference, expected in (("en", "Local speech studio"), ("zh", "本地语音工作室")):
        (temp / "interface.json").write_text(json.dumps({"preference": preference}))
        assert expected in subprocess.check_output([binary, "--help"], env=env, text=True)
    assert any((app / "Contents/Frameworks/AVFoundation").glob("_AVFoundation*.so"))
    state = cli("status")
    assert all(state[k] for k in ("ready", "encoder", "japanese"))
    assert sum(v["kind"] == "mini" for v in cli("voices")) == 20
    # The reference is generated test speech, never a personal recording.
    text = "大家好，欢迎收听晨间电台。窗外的城市刚刚醒来，阳光穿过了树梢。"
    reference = synth("reference", text, "lin")
    voice = cli("clone", "--audio", reference, "--transcript", text, "--name", "合成测试", "--consent")
    assert any(v["id"] == voice["id"] for v in cli("voices"))
    clone = synth("clone", "这段话使用了刚才保存的音色。", voice["id"])
    synth("japanese", "こんにちは。今日もいい天気ですね。", "haruka")
    result = cli(
        "edit", clone, "--op", "trim", "--start", "0.1", "--end", "0.7", "-o", temp / "edited.wav"
    )
    assert result["seconds"] == 0.6 and sf.info(result["output"]).frames == 14400
    assert not list(app.rglob("*.neutts-*"))
    assert not list(app.rglob("token"))
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    print("Offline synthesis, cloning, persistence, editing and signature OK")


if __name__ == "__main__":
    archive = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        subprocess.run(["ditto", "-x", "-k", archive, temp], check=True)
        check(temp / "Sonora.app", temp)
