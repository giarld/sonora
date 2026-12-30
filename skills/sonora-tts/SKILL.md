---
name: sonora-tts
description: 使用 Sonora 桌面应用的本地 CLI 进行 NeuTTS 文本转语音、授权声纹克隆和 WAV 音轨裁剪、静音、淡入淡出。适用于用户要旁白、配音文件或编辑已有语音时。
---

## 找到命令

macOS 和 Windows 都使用 `sonora`。若 PATH 中找不到命令，macOS 可直接用 `~/.local/bin/sonora`，Windows PowerShell 可用 `& "$env:LOCALAPPDATA\Sonora\bin\sonora.exe" status`。若命令缺失或关联失效，提示用户在 Sonora 的「设置 → 命令行」点击「安装 CLI」或「修复关联」。加入 PATH 为可选项。

运行 `sonora status` 和 `sonora voices`，读取 JSON 的模型状态和音色 ID。命令成功时标准输出是 JSON，诊断在标准错误。系统音色 ID 以 `sys:` 开头，只支持其自身语言。模型和声纹编码器已内置，模型未就绪说明当前安装包不完整，请报告异常。用户指定 NeuTTS 或克隆音色时不要自行换用系统声音。不要在对话中索取访问令牌。

## 合成与剪辑

```sh
sonora say --text "今天，我们沿着海岸出发。" --voice lin --lang zh -o coast.wav
sonora say --file narration.txt --voice nora --lang en --speed 1.1 -o story.wav
sonora edit story.wav --op trim --start 0.2 --end 3.5 -o cut.wav
sonora edit cut.wav --op fade-in --end 0.3 -o final.wav
```

- 文稿用 UTF-8，每次至多 2000 字符。长篇按自然段分文件生成。语速 0.5–2，音量 0–2，默认均为 1。
- 输出为 24 kHz 单声道 WAV。根据生成结果的 seconds 决定编辑范围。时间单位为秒，trim 保留选区，cut 删除选区，其余操作有 mute、fade-in、fade-out、gain（配合 --gain 倍数）。
- 默认保留原文件。确认结果路径和时长后交付。仅在明确要求覆盖时使用 --force。

## 克隆声音

仅在确认说话人授权且有对应逐字稿时使用 --consent。使用 1–20 秒清晰单人录音，优先 5–8 秒。先检查 status 中 encoder 为 true。保留返回的 id，作为后续 --voice 参数。

```sh
sonora clone --name "旁白" --audio reference.wav --transcript "与录音完全一致的文字" --lang zh --consent
```
