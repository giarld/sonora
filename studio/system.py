"""OS text-to-speech for preview or use without downloaded model weights."""

import json
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from . import MAC, WINDOWS, audio
from .i18n import t

# Text and paths are JSON data, never interpolated into the command.
SPEECH = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$s=New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $arg=[Console]::In.ReadToEnd() | ConvertFrom-Json
    if ($null -eq $arg.text) {
        $s.GetInstalledVoices() | Where-Object Enabled | ForEach-Object {
            $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name
        }
    } else {
        $s.SelectVoice($arg.name)
        $s.SetOutputToWaveFile($arg.file)
        $s.Speak($arg.text)
    }
} finally { $s.Dispose() }
"""


def windows_speech(**kwargs):
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SPEECH],
        input=json.dumps(kwargs).encode("ascii"),
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=180,
        check=True,
    ).stdout.decode("utf-8-sig")


def voices():
    return _voices(t("zh", "en"))


@lru_cache
def _voices(language):
    result = []
    try:
        if MAC:
            raw = subprocess.check_output(["/usr/bin/say", "-v", "?"], timeout=10).decode()
            entries = re.findall(r"^(.+?)\s+([a-z]{2}_[A-Z]{2})\s+#", raw, re.MULTILINE)
            # Some macOS versions print localized names in parentheses.
            entries = [
                (n.split(" (")[0], lang)
                for n, lang in entries
                if " (" not in n or n.startswith(("Tingting ", "Meijia ", "Sinji "))
            ]
        elif WINDOWS:
            entries = [line.split("|", 1) for line in windows_speech().splitlines() if "|" in line]
        else:
            return []
    except (OSError, subprocess.SubprocessError):
        return []
    preferred = ["Tingting", "Meijia", "Sinji", "Samantha", "Daniel"]
    names = {"Tingting": "婷婷", "Meijia": "美佳", "Sinji": "善怡"}
    seen = set()
    for name, locale in sorted(
        entries, key=lambda e: preferred.index(e[0]) if e[0] in preferred else 99
    ):
        if name in seen or locale[:2] not in ("zh", "en", "ja", "fr", "de", "pt", "it", "ko", "es"):
            continue
        seen.add(name)
        result.append(
            {
                "id": "sys:" + name,
                "name": names.get(name, name) if language == "zh" else name,
                "lang": locale[:2],
                "kind": "system",
                "locale": locale.replace("_", "-"),
            }
        )
    return result


def synthesize(text, voice):
    name = voice["id"][4:]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("audio.aiff" if MAC else "audio.wav")
        if MAC:
            script = path.with_suffix(".txt")
            # Keep user content literal instead of accepting say's inline commands.
            script.write_text(text.replace("[[", "［［"), encoding="utf-8")
            subprocess.run(
                ["/usr/bin/say", "-v", name, "-f", str(script), "-o", str(path)],
                check=True,
                timeout=180,
                capture_output=True,
            )
        elif WINDOWS:
            windows_speech(text=text, name=name, file=str(path))
        return audio.read(path)
