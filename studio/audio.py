"""Mono 24 kHz throughout. Ranges use seconds and end-exclusive sample indices."""

from io import BytesIO

import numpy as np
import soundfile as sf
import soxr

RATE = 24000
OPS = ("trim", "cut", "mute", "fade-in", "fade-out", "gain")


def read(path, limit=1800):
    with sf.SoundFile(path) as audio:
        if not 1 <= audio.channels <= 8 or not 8000 <= audio.samplerate <= 192000:
            raise ValueError("不支持的声道数或采样率")
        if not 0.05 <= audio.frames / audio.samplerate <= limit:
            raise ValueError(f"请提供时长在 0.05 到 {limit} 秒之间的音频")
        data = audio.read(dtype="float32", always_2d=True).mean(axis=1)
        if not np.isfinite(data).all():
            raise ValueError("音频数据损坏")
        return soxr.resample(data, audio.samplerate, RATE)


def wav(samples):
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("未生成有效音频")
    buf = BytesIO()
    sf.write(buf, samples, RATE, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def mix(samples, speed, volume):
    if not 0.5 <= speed <= 2 or not 0 <= volume <= 2:
        raise ValueError("语速应在 0.5–2 之间，音量应在 0–2 之间")
    if speed != 1:
        from audiotsm import wsola
        from audiotsm.io.array import ArrayReader, ArrayWriter

        out = ArrayWriter(1)
        # Pad the final analysis window so the last phoneme survives the flush.
        reader = ArrayReader(np.pad(samples, (0, 4096))[None])
        wsola(1, speed=speed, frame_length=1024).run(reader, out)
        samples = out.data[0, : round(len(samples) / speed)]
    return np.clip(samples * volume, -1, 1)


def edit(samples, op, start=0.0, end=None, gain=1.0):
    if end is None:
        end = len(samples) / RATE
    if not 0 <= start < end <= len(samples) / RATE + 1 / RATE:
        raise ValueError("选区超出音轨范围")
    a, b = round(start * RATE), min(round(end * RATE), len(samples))
    if a >= b:
        raise ValueError("请先选择音频片段")
    if (op == "trim" and b - a < RATE // 20) or (op == "cut" and len(samples) - (b - a) < RATE // 20):
        raise ValueError("请保留至少 0.05 秒音频")
    if op == "trim":
        return samples[a:b]
    if op == "cut":
        return np.concatenate((samples[:a], samples[b:]))
    out = samples.copy()
    if op == "mute":
        out[a:b] = 0
    elif op == "gain":
        if not 0 <= gain <= 4:
            raise ValueError("增益应在 0–4 之间")
        out[a:b] = np.clip(out[a:b] * gain, -1, 1)
    elif op in ("fade-in", "fade-out"):
        ramp = np.linspace(0, 1, b - a)
        out[a:b] *= ramp if op == "fade-in" else ramp[::-1]
    else:
        raise ValueError("未知编辑操作")
    return out
