"""Check a macOS DMG or an installed Windows directory using fresh, offline user data."""

import json
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf


def install_mac(image, temp):
    from ds_store import DSStore

    mount = temp / "volume"
    mount.mkdir()
    app = temp / "Applications/Sonora.app"
    app.parent.mkdir()
    subprocess.run(
        ["hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen", "-mountpoint", mount, image],
        check=True,
    )
    try:
        assert (mount / "Applications").readlink() == Path("/Applications")
        assert (mount / ".background.tiff").is_file()
        with DSStore.open(str(mount / ".DS_Store"), "r") as layout:
            assert layout[app.name]["Iloc"][0] < layout["Applications"]["Iloc"][0]
        # Simulate dragging to Applications without touching the host's installed copy.
        subprocess.run(["ditto", mount / app.name, app], check=True)
    finally:
        subprocess.run(["hdiutil", "detach", mount], check=True)
    print("DMG layout, copy and eject OK")
    return app


def check_mac(app, temp, env, version):
    from studio import install

    executable = app / "Contents/MacOS/Sonora"
    assert subprocess.check_output(["lipo", "-archs", executable]).strip() == b"arm64"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleShortVersionString"] == version
    assert info.get("NSMicrophoneUsageDescription")
    assert set(info["CFBundleLocalizations"]) == {"en", "zh-Hans"}
    for language in info["CFBundleLocalizations"]:
        strings = app / f"Contents/Resources/{language}.lproj/InfoPlist.strings"
        subprocess.run(["plutil", "-lint", strings], check=True)
    assert any((app / "Contents/Frameworks/AVFoundation").glob("_AVFoundation*.so"))

    launcher = temp / ".local/bin/sonora"
    profile = temp / ".zshrc"
    with (
        patch.object(install, "LAUNCHER", launcher),
        patch.object(install, "PROFILE", profile),
        patch.object(sys, "executable", str(executable)),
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


def check_windows(app, temp, env, version):
    import pefile

    from studio import install

    executable = app / "Sonora.exe"
    internal = app / "_internal"
    stub = internal / "build/sonora-launcher.exe"
    for path, subsystem in (
        (executable, "IMAGE_SUBSYSTEM_WINDOWS_GUI"),
        (stub, "IMAGE_SUBSYSTEM_WINDOWS_CUI"),
        (internal / "neutts/neutts.dll", None),
    ):
        with pefile.PE(str(path), fast_load=True) as pe:
            assert pe.FILE_HEADER.Machine == pefile.MACHINE_TYPE["IMAGE_FILE_MACHINE_AMD64"], path
            if subsystem:
                assert pe.OPTIONAL_HEADER.Subsystem == pefile.SUBSYSTEM_TYPE[subsystem], path
    assert (internal / "webview/lib/Microsoft.Web.WebView2.Core.dll").is_file()
    launcher = temp / "CLI test/bin/sonora.exe"
    with (
        patch.object(install, "LAUNCHER", launcher),
        patch.object(install, "WINDOWS_STUB", stub),
        patch.object(sys, "executable", str(executable)),
        patch.object(sys, "frozen", True, create=True),
    ):
        assert install.install_cli()["installed"]
    for command in (executable, launcher):
        assert subprocess.check_output([command, "--version"], env=env).decode().strip() == version
        error = subprocess.run([command, "invalid-command"], env=env, capture_output=True, check=False)
        assert error.returncode == 2 and not error.stdout and b"invalid-command" in error.stderr
    print("Windows x64 app and CLI launcher OK", version)
    return launcher


def check(package, temp):
    from scripts.bundle_model import verify
    from studio import MAC, VERSION, WINDOWS

    env = {"HOME": str(temp), "HF_HUB_OFFLINE": "1", "SONORA_HOME": str(temp)}
    if MAC:
        env["PATH"] = "/usr/bin:/bin"
        app = install_mac(package, temp)
        binary = check_mac(app, temp, env, VERSION)
        resources = app / "Contents/Resources"
    elif WINDOWS:
        for name in ("SystemRoot", "WINDIR", "TEMP", "TMP", "ComSpec", "PATH", "PATHEXT"):
            if name in os.environ:
                env[name] = os.environ[name]
        env.update(USERPROFILE=str(temp), LOCALAPPDATA=str(temp), APPDATA=str(temp))
        app = package
        binary = check_windows(app, temp, env, VERSION)
        resources = app / "_internal"
    else:
        raise SystemExit("Run on Apple silicon macOS or Windows x64.")

    verify(resources / "build/models/neutts-mini-1")
    assert (resources / "build/assets/index.html").is_file()
    assert (resources / "skills/sonora-tts/SKILL.md").is_file()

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

    for preference, expected in (("en", "Local speech studio"), ("zh", "本地语音工作室")):
        (temp / "interface.json").write_text(json.dumps({"preference": preference}))
        assert expected in subprocess.check_output([binary, "--help"], env=env, encoding="utf-8")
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
    if MAC:
        subprocess.run(["codesign", "--verify", "--deep", "--strict", app], check=True)
    print("Offline synthesis, cloning, persistence and editing OK")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(), Path(directory))
