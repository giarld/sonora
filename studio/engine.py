"""The same local engine and voice store back both entry points."""

import contextlib
import hashlib
import os
import re
import shutil
import sys
import threading
import warnings
from uuid import uuid4

import numpy as np
from neutts import NeuTTSMini, _hub

from . import MAC, ROOT, audio, data_home, read_json, system, write_json
from .i18n import t

BUNDLED = ROOT / "build" / "models" / "neutts-mini-1"
LANGS = ("zh", "en", "ja", "ko", "fr", "de", "es", "pt", "it")
PRESETS = {
    "zh": "lin wei jun",
    "en": "nora arthur",
    "ja": "haruka ren",
    "ko": "minji junho",
    "fr": "camille louis elise",
    "de": "jonas lena",
    "es": "javier valeria",
    "pt": "rafael sofia",
    "it": "giulia luca",
}
BUILTIN = [
    {"id": name, "lang": lang, "kind": "mini", "name": name.capitalize()}
    for lang, names in PRESETS.items()
    for name in names.split()
]
MODEL_FILES = (NeuTTSMini.BACKBONE_FILE, NeuTTSMini.DECODER_FILE)
ENCODER = NeuTTSMini.ENCODER_FILE
JP_DICT = "japanese/sys.dic"


def split_text(text, language):
    """Keep each request well below Mini's 30-second per-call limit."""
    size = 64 if language in ("zh", "ja", "ko") else 225
    while len(text) > size:
        chunk = text[:size]
        ends = [m.end() for m in re.finditer(r"[。！？!?\n]|\.(?=\s)", chunk)]
        breaks = [m.end() for m in re.finditer(r"[,，、；;：:\s]", chunk)]
        stop = (ends or breaks or [size])[-1]
        if text[:stop].strip():
            yield text[:stop].strip()
        text = text[stop:].lstrip()
    if text.strip():
        yield text.strip()


class Engine:
    def __init__(self, home=None):
        self.home = home or data_home()
        self.store = self.home / "voices"
        self.folder = BUNDLED
        self.lock = threading.RLock()
        self._mini = None
        self._loaded = set()

    def status(self):
        return dict(
            folder=str(self.folder),
            ready=all((self.folder / f).is_file() for f in MODEL_FILES),
            encoder=(self.folder / ENCODER).is_file(),
            japanese=(self.folder / JP_DICT).is_file(),
        )

    def _runtime_dir(self):
        # The native runtime writes CPU-specific .neutts-tiles and .neutts-sme
        # siblings next to its input paths. Never let it mutate the signed app.
        source = self.folder.resolve()
        identity = hashlib.sha256(os.fsencode(source)).hexdigest()[:12]
        cache = self.home / "cache" / f"{_hub.RELEASE[:12]}-{identity}"
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in (*MODEL_FILES, ENCODER, "japanese"):
            origin, target = source / name, cache / name
            if not origin.exists():
                continue
            if MAC:
                if target.is_symlink() and target.readlink() == origin:
                    continue
                link = cache / uuid4().hex
                link.symlink_to(origin, target_is_directory=origin.is_dir())
                link.replace(target)
            elif not target.exists():
                if origin.is_dir():
                    shutil.copytree(origin, target)
                else:
                    shutil.copyfile(origin, target)
        return cache

    def model(self, lang, cloning=False):
        status = self.status()
        if not status["ready"]:
            raise ValueError(
                t(
                    "当前应用缺少内置模型，请使用包含 NeuTTS Mini 1 的完整应用包",
                    "The model is missing. Install the full app with NeuTTS Mini 1.",
                )
            )
        if cloning and not status["encoder"]:
            raise ValueError(
                t("应用包缺少内置声纹编码器", "The voice encoder is missing from this app.")
            )
        if lang == "ja" and not status["japanese"]:
            raise ValueError(
                t("应用包缺少内置日语词典", "The Japanese dictionary is missing from this app.")
            )
        if self._mini is None:
            self._mini = NeuTTSMini(str(self._runtime_dir()), neural_engine="off", telemetry=False)
        return self._mini

    def clones(self):
        return [
            read_json(p) for p in sorted(self.store.glob("*.json")) if p.with_suffix(".mtv").is_file()
        ]

    def voices(self):
        return [*self.clones(), *BUILTIN, *system.voices()]

    def clone(self, name, path, transcript, lang, consent):
        if consent is not True:
            raise ValueError(
                t("请确认已获得说话人的授权", "Confirm that you have the speaker’s permission.")
            )
        name, transcript = name.strip(), transcript.strip()
        if not name or len(name) > 48 or not transcript or len(transcript) > 600 or lang not in LANGS:
            raise ValueError(
                t(
                    "请填写音色名称、录音语言和逐字稿",
                    "Enter a voice name, recording language and transcript.",
                )
            )
        samples = audio.read(path, limit=20)
        if len(samples) < audio.RATE or np.max(np.abs(samples)) < 0.001:
            raise ValueError(
                t(
                    "参考音频过短或接近静音，请提供 1–20 秒的清晰人声",
                    "The reference is too short or quiet. Use 1–20 seconds of clear speech.",
                )
            )
        with self.lock, contextlib.redirect_stdout(sys.stderr):
            mini = self.model(lang, cloning=True)
            self.store.mkdir(mode=0o700, parents=True, exist_ok=True)
            key = "v" + uuid4().hex
            voice = dict(id=key, name=name, lang=lang, kind="clone", transcript=transcript)
            target = self.store / (key + ".mtv")
            try:
                mini.add_voice(key, (samples, audio.RATE), transcript, language=lang, save_as=target)
                write_json(target.with_suffix(".json"), voice)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            self._loaded.add(key)
            return voice

    def remove_clone(self, key):
        with self.lock:
            if not any(v["id"] == key for v in self.clones()) or not re.fullmatch("v[a-f0-9]{32}", key):
                raise ValueError(t("未找到该克隆音色", "Cloned voice not found."))
            if key in self._loaded:
                self._mini.remove_voice(key)
                self._loaded.remove(key)
            for ext in (".json", ".mtv"):
                (self.store / (key + ext)).unlink(missing_ok=True)

    def speak(self, text, voice, lang=None, speed=1.0, volume=1.0):
        if not text.strip() or len(text) > 2000:
            raise ValueError(
                t("文稿应包含 1–2000 个字符", "The script must contain 1–2,000 characters.")
            )
        info = next((v for v in self.voices() if v["id"] == voice), None)
        if not info:
            raise ValueError(t("找不到该音色，请重新选择", "Voice not found. Choose another voice."))
        lang = lang or info["lang"]
        if lang not in LANGS:
            raise ValueError(t("不支持的语言", "Unsupported language."))
        if info["kind"] == "system":
            if lang != info["lang"]:
                raise ValueError(
                    t(
                        "系统音色只能使用其自身语言",
                        "System voices only support their original language.",
                    )
                )
            samples = system.synthesize(text, info)
        else:
            with self.lock, contextlib.redirect_stdout(sys.stderr), warnings.catch_warnings():
                warnings.filterwarnings("error", message="the audio stopped at the 30 s limit.*")
                mini = self.model(lang)
                if info["kind"] == "clone" and voice not in self._loaded:
                    mini.add_voice(
                        voice, self.store / (voice + ".mtv"), info["transcript"], language=info["lang"]
                    )
                    self._loaded.add(voice)
                parts = []
                for chunk in split_text(text.strip(), lang):
                    part = mini.infer(chunk, speaker=voice, language=lang)
                    if len(part) >= 29.95 * audio.RATE:
                        raise ValueError(
                            t(
                                "单段语音超出模型时长限制，请增加标点并拆分长句",
                                "This passage is too long. Split long sentences and add punctuation.",
                            )
                        )
                    if parts:
                        parts.append(np.zeros(2400, np.float32))
                    parts.append(part)
                samples = np.concatenate(parts)
        return audio.mix(samples, speed, volume)
