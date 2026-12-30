import argparse
import json
import sys
from pathlib import Path

from . import VERSION, atomic, audio
from .engine import LANGS, Engine
from .i18n import t


def parser():
    root = argparse.ArgumentParser(
        prog="sonora", description=t("Sonora · 本地语音工作室", "Sonora · Local speech studio")
    )
    root.add_argument("--version", action="version", version=VERSION)
    sub = root.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help=t("检查本机模型", "Check the local model"))
    sub.add_parser("voices", help=t("列出音色 ID", "List voice IDs"))
    clone = sub.add_parser(
        "clone",
        help=t("将授权录音编码为本地声纹", "Create a local voice profile from an authorized recording"),
    )
    clone.add_argument("--name", required=True)
    clone.add_argument("--audio", required=True, type=Path)
    clone.add_argument("--transcript", required=True)
    clone.add_argument("--lang", choices=LANGS, default="zh")
    clone.add_argument(
        "--consent",
        action="store_true",
        required=True,
        help=t("确认已取得说话人授权", "Confirm you have the speaker’s permission"),
    )
    say = sub.add_parser(
        "say", help=t("合成 WAV，默认使用 NeuTTS Lin", "Generate a WAV file with NeuTTS Lin by default")
    )
    source = say.add_mutually_exclusive_group(required=True)
    source.add_argument("--text")
    source.add_argument("--file", type=Path, help=t("UTF-8 文本", "UTF-8 text file"))
    say.add_argument("--voice", default="lin")
    say.add_argument("--lang", choices=LANGS)
    say.add_argument("--speed", type=float, default=1.0)
    say.add_argument("--volume", type=float, default=1.0)
    edit = sub.add_parser(
        "edit", help=t("编辑音频，起止时间以秒计", "Edit audio using start and end times in seconds")
    )
    edit.add_argument("input", type=Path)
    edit.add_argument("--op", choices=audio.OPS, required=True)
    edit.add_argument("--start", type=float, default=0.0)
    edit.add_argument("--end", type=float)
    edit.add_argument("--gain", type=float, default=1.0)
    for cmd in (say, edit):
        cmd.add_argument("-o", "--output", required=True, type=Path)
        cmd.add_argument(
            "--force",
            action="store_true",
            help=t("允许覆盖已有文件", "Allow overwriting an existing file"),
        )
    return root


def run(args):
    engine = Engine()
    if args.action == "status":
        return engine.status()
    if args.action == "voices":
        return [{k: v for k, v in voice.items() if k != "transcript"} for voice in engine.voices()]
    if args.action == "clone":
        return engine.clone(args.name, args.audio, args.transcript, args.lang, args.consent)
    if args.output.suffix.lower() != ".wav":
        raise ValueError(t("输出文件扩展名应为 .wav", "The output filename must end in .wav"))
    if args.output.exists() and not args.force:
        raise FileExistsError(
            t("文件已存在，可用 --force 覆盖", "File already exists. Pass --force to overwrite it.")
        )
    if args.action == "say":
        text = args.file.read_text(encoding="utf-8-sig") if args.file else args.text
        samples = engine.speak(text, args.voice, args.lang, args.speed, args.volume)
    else:
        samples = audio.edit(audio.read(args.input), args.op, args.start, args.end, args.gain)
    atomic(args.output, audio.wav(samples))
    return {
        "output": str(args.output.resolve()),
        "seconds": len(samples) / audio.RATE,
        "sampleRate": audio.RATE,
    }


def cli(argv):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(run(parser().parse_args(argv)), ensure_ascii=False))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
