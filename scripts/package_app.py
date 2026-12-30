"""Build on the target OS after npm run build. Run with the project's Python."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts import bundle_model
from studio import MAC, ROOT, VERSION, WINDOWS

os.chdir(ROOT)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--preview",
    action="store_true",
    help="Build a system-voice-only development preview in dist/preview.",
)
parser.add_argument("--distpath", type=str, default="dist", help="Directory for finished artifacts")
args = parser.parse_args()
preview = args.preview
out = ROOT / args.distpath
if preview:
    out = out / "preview"

if not (MAC or WINDOWS):
    raise SystemExit("Build on Apple silicon macOS or Windows x64.")
if not (ROOT / "build/assets/index.html").is_file():
    raise SystemExit("Run npm run build first.")
resources = [] if preview else bundle_model.data_flags()
out.mkdir(parents=True, exist_ok=True)
# Keep PyInstaller's unpacked copy and installer intermediates out of the release.
stage = tempfile.TemporaryDirectory(dir=out) if MAC or not preview else None
destination = Path(stage.name) if stage else out
if WINDOWS:
    # The installed command dispatches to the packaged app. No second runtime.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "ziglang",
            "cc",
            "-target",
            "x86_64-windows-gnu",
            "-Os",
            "-s",
            "scripts/cli_launcher.c",
            "-o",
            "build/sonora-launcher.exe",
        ],
        check=True,
    )
    resources.extend(["--add-data", f"{ROOT / 'build/sonora-launcher.exe'}:build"])
os.environ.setdefault("PYINSTALLER_CONFIG_DIR", str(ROOT / ".cache/pyinstaller"))
flags = (
    [
        "--windowed",
        "--osx-bundle-identifier",
        "app.sonora.studio",
        "--icon",
        str(ROOT / "build/sonora.icns"),
    ]
    if MAC
    else ["--console", "--icon", str(ROOT / "build/sonora.ico")]
)
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--name",
        "Sonora",
        "--specpath",
        str(ROOT / "build"),
        "--add-data",
        f"{ROOT / 'build/assets'}:build/assets",
        "--add-data",
        f"{ROOT / 'skills/sonora-tts/SKILL.md'}:skills/sonora-tts",
        "--collect-data",
        "neutts",
        "--collect-binaries",
        "neutts",
        "--copy-metadata",
        "neutts",
        "--exclude-module",
        "huggingface_hub",
        "--exclude-module",
        "hf_xet",
        "--distpath",
        str(destination),
        *resources,
        *[
            arg
            for package in (
                "pywebview",
                "audiotsm",
                "soxr",
                "soundfile",
                "numpy",
                "cffi",
                "bottle",
                "proxy-tools",
            )
            for arg in ("--copy-metadata", package)
        ],
        "--hidden-import",
        "webview.platforms.cocoa" if MAC else "webview.platforms.edgechromium",
        "--exclude-module",
        "torch",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "IPython",
        *flags,
        "main.py",
    ],
    check=True,
)
if MAC:
    import plistlib

    from dmgbuild import build_dmg

    app = destination / "Sonora.app"
    path = app / "Contents/Info.plist"
    plist = plistlib.loads(path.read_bytes())
    microphone_messages = {
        "en": "Sonora records the passage you read aloud to create a voice profile on this Mac.",
        "zh-Hans": "用于录制你朗读的参考语音，在本机创建克隆音色。",
    }
    plist.update(
        CFBundleShortVersionString=VERSION,
        CFBundleVersion=VERSION,
        LSMinimumSystemVersion="14.0",
        CFBundleDevelopmentRegion="en",
        CFBundleLocalizations=list(microphone_messages),
        NSMicrophoneUsageDescription=microphone_messages["en"],
        NSHighResolutionCapable=True,
    )
    path.write_bytes(plistlib.dumps(plist))
    for locale, message in microphone_messages.items():
        directory = app / "Contents/Resources" / f"{locale}.lproj"
        directory.mkdir(exist_ok=True)
        (directory / "InfoPlist.strings").write_text(
            f'"NSMicrophoneUsageDescription" = "{message}";\n', encoding="utf-16"
        )
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    binary = app / "Contents/MacOS/Sonora"
    if not preview:
        with tempfile.TemporaryDirectory() as temp:
            env = {"HOME": temp, "PATH": "/usr/bin:/bin", "SONORA_HOME": temp, "HF_HUB_OFFLINE": "1"}
            status = json.loads(subprocess.check_output([binary, "status"], env=env))
            assert all(status[k] for k in ("ready", "encoder", "japanese"))
            bundle_model.verify(app / "Contents/Resources/build/models/neutts-mini-1")
            subprocess.run(
                [
                    binary,
                    "say",
                    "--text",
                    "今天是个好天气。",
                    "--voice",
                    "lin",
                    "-o",
                    os.path.join(temp, "offline.wav"),
                ],
                env=env,
                check=True,
            )
    # A smoke test must leave the signed resources unchanged.
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    image = destination / "Sonora-macOS-arm64.dmg"
    build_dmg(
        str(image),
        "Sonora",
        settings={
            "format": "UDZO",
            "files": [str(app)],
            "symlinks": {"Applications": "/Applications"},
            "icon": str(ROOT / "build/sonora.icns"),
            "background": str(ROOT / "build/installer.png"),
            "window_rect": ((180, 160), (600, 324)),
            "icon_locations": {app.name: (150, 144), "Applications": (450, 144)},
            "icon_size": 112,
            "text_size": 14,
        },
    )
    subprocess.run(["hdiutil", "verify", "-quiet", image], check=True)
    final = out / app.name
    if final.exists():
        old = plistlib.loads((final / "Contents/Info.plist").read_bytes())
        if final.is_symlink() or old.get("CFBundleIdentifier") != "app.sonora.studio":
            raise SystemExit(f"Refusing to replace an unrelated application at {final}")
        final.rename(destination / "previous.app")
    app.rename(final)
    image.replace(out / image.name)
    stage.cleanup()
elif not preview:
    from scripts.windows import build_msi

    build_msi(destination, out)
    stage.cleanup()
print(f"Release files: {out}")
