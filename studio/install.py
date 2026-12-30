"""Only explicitly requested, per-user integrations. No administrator access."""

import hashlib
import ntpath
import os
import shlex
import sys
from pathlib import Path

from . import MAC, ROOT, WINDOWS, atomic, read_json, write_json
from .i18n import t

SKILL = "sonora-tts"
SKILL_SOURCE = ROOT / "skills" / SKILL / "SKILL.md"
WINDOWS_STUB = ROOT / "build" / "sonora-launcher.exe"
LAUNCHER = (
    Path(os.environ["LOCALAPPDATA"]) / "Sonora" / "bin" / "sonora.exe"
    if WINDOWS
    else Path.home() / ".local" / "bin" / "sonora"
)
MARKER = "# Managed by Sonora"
PROFILE = Path.home() / ".zshrc"


def skill_state(base):
    folder = base / SKILL
    path = folder / "SKILL.md"
    data = path.read_bytes() if path.is_file() else b""
    return dict(path=str(folder), installed=bool(data), current=data == SKILL_SOURCE.read_bytes())


def install_skill(base):
    folder = base / SKILL
    path, meta = folder / "SKILL.md", folder / ".sonora.json"
    if folder.is_symlink() or path.is_symlink() or meta.is_symlink():
        raise ValueError(
            t("目标为符号链接，请改选目录", "This location is a symbolic link. Choose another folder.")
        )
    content = SKILL_SOURCE.read_bytes()
    if path.exists():
        current = path.read_bytes()
        if current != content and hashlib.sha256(current).hexdigest() != read_json(meta, {}).get(
            "sha256"
        ):
            raise ValueError(
                t(
                    "已有同名技能或本地修改，已保留原文件。请先备份或选择其他目录",
                    "An existing skill or local changes were found. Your files were kept. Back them up or choose another folder.",
                )
            )
    atomic(path, content)
    write_json(meta, {"sha256": hashlib.sha256(content).hexdigest()})
    return skill_state(base)


def mac_launcher():
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(ROOT / "main.py"))
    return ("#!/bin/sh\n" + MARKER + "\nexec " + shlex.join(command) + ' "$@"\n').encode()


def windows_header(stub):
    return f"[SonoraCLI]\r\nSHA256={hashlib.sha256(stub).hexdigest()}\r\n"


def windows_config(stub):
    # GetPrivateProfileStringW reads INI files with a UTF-16 BOM.
    return (windows_header(stub) + f"Target={sys.executable}\r\n").encode("utf-16")


def add_windows_path():
    import ctypes
    import winreg

    directory = str(LAUNCHER.parent)
    if ";" in directory:
        raise ValueError(
            t(
                "命令目录包含分号，无法加入 PATH",
                "The command directory contains a semicolon and cannot be added to PATH.",
            )
        )
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        "Environment",
        0,
        winreg.KEY_READ | winreg.KEY_SET_VALUE,
    ) as key:
        try:
            path, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            path, kind = "", winreg.REG_EXPAND_SZ
        if any(
            ntpath.normcase(ntpath.expandvars(p.strip().strip('"')).rstrip("\\/"))
            == ntpath.normcase(directory)
            for p in path.split(";")
        ):
            return
        # Prefer the launcher if an older release put the application itself on PATH.
        updated = directory + (";" + path if path else "")
        winreg.SetValueEx(key, "Path", 0, kind, updated)
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 2500, None)


def add_mac_path():
    line = 'export PATH="$HOME/.local/bin:$PATH" ' + MARKER
    if not PROFILE.exists() or line not in PROFILE.read_text(encoding="utf-8").splitlines():
        with PROFILE.open("a", encoding="utf-8") as stream:
            stream.write("\n" + line + "\n")


def windows_launcher_state(config):
    # An interrupted installation may leave only one of the two files.
    settings = config.read_bytes() if config.exists() else None
    stub = LAUNCHER.read_bytes() if LAUNCHER.exists() else None
    if settings is None and stub is None:
        return "missing"
    if settings is not None and not settings.startswith("[SonoraCLI]\r\nSHA256=".encode("utf-16")):
        return "conflict"
    if stub is None:
        return "stale"
    if stub != WINDOWS_STUB.read_bytes():
        # Upgrade only a previously managed executable, never an unrelated replacement.
        if not settings or not settings.startswith(windows_header(stub).encode("utf-16")):
            return "conflict"
        return "stale"
    return "installed" if settings == windows_config(stub) else "stale"


def launcher_state():
    config = LAUNCHER.with_suffix(".ini")
    for file in (LAUNCHER, config) if WINDOWS else (LAUNCHER,):
        if file.is_symlink() or (
            file.exists() and (not file.is_file() or file.stat().st_size > 1024 * 1024)
        ):
            return "conflict"
    if WINDOWS:
        return windows_launcher_state(config)
    if not LAUNCHER.exists():
        return "missing"
    script = LAUNCHER.read_bytes()
    if not script.startswith(("#!/bin/sh\n" + MARKER + "\n").encode()):
        return "conflict"
    if script != mac_launcher() or not os.access(LAUNCHER, os.X_OK):
        return "stale"
    return "installed"


def cli_state():
    packaged = MAC or (WINDOWS and bool(getattr(sys, "frozen", False)) and WINDOWS_STUB.is_file())
    try:
        state = launcher_state() if packaged else "missing"
    except OSError:
        state = "conflict"
    return dict(
        platform="windows" if WINDOWS else "mac",
        path=str(LAUNCHER),
        packaged=packaged,
        state=state,
        installed=state == "installed",
    )


def install_cli(add_profile=False):
    current = cli_state()
    if not current["packaged"]:
        raise ValueError(
            t("请从打包后的 Sonora 应用安装 CLI", "Install the CLI from the packaged Sonora app.")
        )
    if current["state"] == "conflict":
        raise ValueError(
            t(
                "命令位置已被占用或无法读取，未覆盖已有文件",
                "The command path is in use or unreadable. Existing files were kept.",
            )
        )
    if WINDOWS:
        stub = WINDOWS_STUB.read_bytes()
        if not LAUNCHER.exists() or LAUNCHER.read_bytes() != stub:
            atomic(LAUNCHER, stub)
        atomic(LAUNCHER.with_suffix(".ini"), windows_config(stub))
    else:
        atomic(LAUNCHER, mac_launcher())
        LAUNCHER.chmod(0o755)
    result = cli_state()
    if not result["installed"]:
        raise ValueError(
            t(
                "无法验证 sonora 命令，请检查目录权限",
                "Couldn’t verify the sonora command. Check directory permissions.",
            )
        )
    if add_profile:
        try:
            if WINDOWS:
                add_windows_path()
            else:
                add_mac_path()
        except (OSError, ValueError) as exc:
            result["warning"] = t(
                f"已安装 CLI，但未能配置 PATH。{exc}",
                f"CLI installed, but PATH could not be updated. {exc}",
            )
    return result
