"""Exercise both per-user installers without touching a real profile or registry."""

import ctypes
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, mock_open

import pytest

import main
from studio import MAC, WINDOWS, install


@pytest.fixture
def windows(tmp_path, monkeypatch):
    launcher = tmp_path / "本地 目录" / "Sonora" / "bin" / "sonora.exe"
    stub = tmp_path / "bundled.exe"
    stub.write_bytes(b"test stub")
    monkeypatch.setattr(install, "MAC", False)
    monkeypatch.setattr(install, "WINDOWS", True)
    monkeypatch.setattr(install, "WINDOWS_STUB", stub)
    monkeypatch.setattr(install, "LAUNCHER", launcher)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\语音 & 配音\Sonora.exe")
    registry = MagicMock()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(ctypes, "windll", MagicMock(), raising=False)
    return launcher, registry


@pytest.mark.parametrize("missing", ["stdout", "stderr"])
def test_windows_cli_restores_only_missing_stream(windows, monkeypatch, missing):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, missing, None)
    terminal = mock_open()
    monkeypatch.setattr(main, "open", terminal, raising=False)
    out, err = sys.stdout, sys.stderr
    with main.cli_output():
        assert sys.stdout is (out or terminal.return_value)
        assert sys.stderr is (err or terminal.return_value)
    ctypes.windll.kernel32.AttachConsole.assert_called_once_with(-1)
    assert terminal.call_args.args[0] == "CONOUT$"
    assert sys.stdout is out and sys.stderr is err


def test_windows_install_relocate_and_upgrade(windows, monkeypatch):
    launcher, registry = windows
    config = launcher.with_suffix(".ini")
    assert install.cli_state()["state"] == "missing"
    state = install.install_cli()
    assert state["installed"] and state["path"] == str(launcher)
    assert launcher.read_bytes() == install.WINDOWS_STUB.read_bytes()
    assert f"Target={sys.executable}\n" in config.read_text("utf-16")
    monkeypatch.setattr(sys, "executable", r"D:\新 位置\Sonora.exe")
    assert install.cli_state()["state"] == "stale"
    assert install.install_cli()["installed"]
    assert f"Target={sys.executable}\n" in config.read_text("utf-16")
    install.WINDOWS_STUB.write_bytes(b"new stub")
    assert install.cli_state()["state"] == "stale"
    assert install.install_cli()["installed"]
    assert launcher.read_bytes() == b"new stub"
    registry.OpenKey.assert_not_called()


def test_windows_path_opt_in_idempotent(windows):
    launcher, registry = windows
    previous = r"%SystemRoot%\tools;C:\App\Sonora"
    registry.QueryValueEx.return_value = previous, 2
    assert install.install_cli(True)["installed"]
    assert registry.SetValueEx.call_args.args[1:] == ("Path", 0, 2, f"{launcher.parent};{previous}")
    registry.QueryValueEx.return_value = f'"{str(launcher.parent).upper()}\\\\";{previous}', 2
    assert install.install_cli(True)["installed"]
    registry.SetValueEx.assert_called_once()
    ctypes.windll.user32.SendMessageTimeoutW.assert_called_once()


def test_windows_path_failure_preserves_command(windows):
    _, registry = windows
    registry.OpenKey.side_effect = PermissionError("denied")
    result = install.install_cli(True)
    assert result["installed"] and "PATH" in result["warning"]
    assert install.cli_state()["installed"]


@pytest.mark.parametrize("suffix", [".exe", ".ini"])
def test_windows_conflicting_file(windows, suffix):
    launcher, registry = windows
    other = launcher.with_suffix(suffix)
    other.parent.mkdir(parents=True)
    other.write_bytes(b"unrelated")
    assert install.cli_state()["state"] == "conflict"
    with pytest.raises(ValueError, match="占用"):
        install.install_cli(True)
    registry.OpenKey.assert_not_called()
    assert other.read_bytes() == b"unrelated"


def test_windows_replaced_exe_is_preserved(windows):
    launcher, _ = windows
    install.install_cli()
    launcher.write_bytes(b"replacement")
    with pytest.raises(ValueError):
        install.install_cli()
    assert launcher.read_bytes() == b"replacement"


@pytest.mark.parametrize("suffix", [".exe", ".ini"])
def test_windows_recover_incomplete_install(windows, suffix):
    launcher, _ = windows
    install.install_cli()
    launcher.with_suffix(suffix).unlink()
    assert install.cli_state()["state"] == "stale"
    assert install.install_cli()["installed"]


@pytest.mark.skipif(not MAC, reason="macOS shell")
def test_mac_relink_with_quoted_path(tmp_path, monkeypatch):
    launcher = tmp_path / "bin" / "sonora"
    monkeypatch.setattr(install, "LAUNCHER", launcher)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "original"))
    assert install.install_cli()["installed"]
    moved = tmp_path / "Sonora's 新位置 & demo"
    moved.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    moved.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(moved))
    assert install.cli_state()["state"] == "stale"
    assert install.install_cli()["installed"]
    args = ["say", "--text", "你好，$HOME & 'quoted' !"]
    assert subprocess.check_output([launcher, *args], text=True).splitlines() == args
    launcher.chmod(0o644)
    assert install.cli_state()["state"] == "stale"
    assert install.install_cli()["installed"]


@pytest.mark.skipif(not MAC, reason="macOS symlink")
def test_mac_refuses_symlink(tmp_path, monkeypatch):
    launcher = tmp_path / "sonora"
    launcher.symlink_to(tmp_path / "missing")
    monkeypatch.setattr(install, "LAUNCHER", launcher)
    assert install.cli_state()["state"] == "conflict"
    with pytest.raises(ValueError):
        install.install_cli()
    assert launcher.is_symlink()


@pytest.mark.skipif(not WINDOWS, reason="native Windows process creation")
def test_windows_native_argument_and_exit_code(tmp_path, monkeypatch):
    launcher = tmp_path / "用户 目录" / "sonora.exe"
    stub = tmp_path / "stub.exe"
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
            str(install.ROOT / "scripts/cli_launcher.c"),
            "-o",
            str(stub),
        ],
        check=True,
    )
    monkeypatch.setattr(install, "LAUNCHER", launcher)
    monkeypatch.setattr(install, "WINDOWS_STUB", stub)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert Path(install.install_cli()["path"]) == launcher
    args = ["你好 & 100%!", 'with "quotes"', "a path\\", ""]
    script = "import sys, json; print(json.dumps(sys.argv[1:])); sys.exit(17)"
    result = subprocess.run(
        [launcher, "-c", script, *args], capture_output=True, cwd=tmp_path, check=False
    )
    assert result.returncode == 17
    assert json.loads(result.stdout) == args
