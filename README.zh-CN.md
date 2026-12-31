# Sonora

[English](README.md) · 简体中文

Sonora 是一款 macOS 和 Windows 本地语音工作室，基于 [Neuphonic NeuTTS](https://github.com/neuphonic/neutts) 的 NeuTTS Mini 1。

[下载 macOS 版（Apple 芯片）](https://github.com/giarld/sonora/releases/latest/download/Sonora-macOS-arm64.dmg) · [下载 Windows 版（x64）](https://github.com/giarld/sonora/releases/latest/download/Sonora-Windows-x64.msi) · [版本说明和校验文件](https://github.com/giarld/sonora/releases/latest)

正式包内置合成权重、20 种预设音色、声纹编码器和日语词典，使用者无需安装 Python、登录账号或下载模型。

## 使用应用

- **macOS 14 及以上，Apple 芯片** · 打开 DMG，将 Sonora 拖到「应用程序」，弹出磁盘映像，再从「应用程序」启动。应用使用本地临时签名，尚未通过 Apple 公证。
- **Windows x64** · 运行未签名的 MSI，授予管理员权限，安装完成后从开始菜单启动。桌面界面需要 WebView2 Runtime。

**界面语言** · 默认跟随系统语言。打开「设置 → 界面语言」可选择「跟随系统」「简体中文」或「English」。切换立即生效并自动保存，命令行帮助和应用提示也会随之切换。已有项目的文稿、音色和配音语言保持不变。

**版本更新** · 桌面端启动时会在后台向 GitHub 查询 Sonora 的最新正式版。检查不上传文稿、录音或声纹，离线时仍可正常使用。侧栏左下角的「GitHub」可打开项目仓库。「设置」下方显示当前版本，可手动检查更新。点击新版本提示后，选择「下载更新」。通过 SHA-256 校验后，点击「打开安装包」，退出 Sonora，按提示完成安装。命令行不会检查更新。

1. 首次启动会根据界面语言创建中文或英文示例项目，并合成一段旁白。
2. 在「创作台」中输入文稿或导入 UTF-8 的 TXT、Markdown。打开「声音库」选择音色或试听。输入语言与录音语言相同时效果通常更好。文稿最多 2000 字符，长文会分段合成。支持中文、英语、日语、韩语、法语、德语、西班牙语、葡萄牙语和意大利语。
3. 在「声音克隆」中新建音色，填写名称并选择录音语言。建议在安静环境下录制 5–8 秒清晰人声。请仅使用本人或已获授权的声音。
   - **现场录音（仅 macOS）**时，点击「开始录音」，首次使用时允许麦克风权限。看到电平和计时后，完整朗读所选语言的提示文字。读完点击「停止录音」，最长 20 秒自动停止。可以回放和重录，朗读稿自动作为逐字稿。切换语言后需重新录制。
   - **导入录音**时，选择 1–20 秒的 WAV、FLAC 或 AIFF 文件，再填写对应逐字稿。
   - 确认后点击「克隆并使用」。应用只保留编码后的声纹、名称、逐字稿和语言，原始录音不会上传。若误拒麦克风授权，可在「系统设置 → 隐私与安全性 → 麦克风」中允许 Sonora 访问。
4. 在波形上拖动或点击「选区」输入时间。播放会试听选区，裁剪保留选区，删除移除选区。也可静音、淡入、淡出、撤销和重做。单击波形取消选区，双击全选。导出格式为 24 kHz、16 位、单声道 WAV。
5. 不同生成结果保存在「生成历史」。文稿、音频及其编辑版本、克隆声纹与设备推理缓存在 macOS 上默认存放在 `~/Library/Application Support/Sonora`，在 Windows 上默认存放在 `%LOCALAPPDATA%\Sonora`。删除项目会清除该项目的本地音轨版本，已导出的文件不受影响。

| 快捷键 | 操作 |
| --- | --- |
| ⌘ N | 新建项目 |
| ⌘ Return | 生成语音 |
| ⌘ E | 导出当前音轨 |
| ⌘ , | 设置 |
| 空格 | 播放或暂停音轨 |
| ← / → | 在音轨上移动 1 秒 |
| ⌘ Z / ⇧ ⌘ Z | 撤销或重做音轨编辑 |

## 命令行与技能

在「设置 → 命令行」点击「安装 CLI」，为当前用户创建指向此应用的 `sonora` 命令。它与桌面端共用模型和音色库。勾选「安装时将命令目录加入 PATH」后，新开终端即可使用命令名。默认不修改 PATH，也可以直接使用设置中显示的完整路径。移动应用后，在新位置打开应用，点击「修复关联」。

| 平台 | 命令位置 | 可选的 PATH 配置 |
| --- | --- | --- |
| macOS | `~/.local/bin/sonora` | 在 `~/.zshrc` 中加入命令目录 |
| Windows x64 | `%LOCALAPPDATA%\Sonora\bin\sonora.exe` | 将命令目录加入当前用户的 PATH |

未安装命令时也可以直接给 macOS 应用包中的 `Contents/MacOS/Sonora` 或 Windows 主程序 `Sonora.exe` 传入 CLI 参数。Windows 的命令入口和同目录的 `sonora.ini` 应一起保留。

```sh
sonora status
sonora voices
sonora say --text "海风吹过窗台，带来了清晨的第一声问候。" --voice lin -o morning.wav
sonora say --file narration.txt --voice nora --lang en --speed 1.1 -o story.wav
sonora edit story.wav --op fade-in --end 0.25 -o final.wav
```

克隆时需获得说话人授权，逐字稿应与录音一致。下一次合成可将命令返回的 id 传给 `--voice`。应用和命令行共享克隆音色，命令行生成的文件保存在指定的输出路径。

```sh
sonora clone --name "旁白" --audio reference.wav --transcript "这里是录音的逐字稿。" --lang zh --consent
```

参数见 `sonora --help` 与子命令帮助。成功时标准输出为 JSON，错误写到标准错误，返回非零退出码。已有输出文件默认保留，显式传入 `--force` 可覆盖。

在「设置 → 技能」安装或更新 [sonora-tts](skills/sonora-tts/SKILL.md)。默认位置为 `~/.agents/skills/sonora-tts`，可以选择其他父目录。更新源是随当前应用打包的版本。检测到同名文件有本地改动时会保留原文件。

## 从源码构建 macOS 版

在 Apple 芯片 Mac 上安装 Xcode 命令行工具、Python 3.12、[uv](https://docs.astral.sh/uv/) 和 Node.js 22 或更高版本。

```sh
git clone https://github.com/giarld/sonora.git
cd sonora
uv venv --python 3.12
uv pip install -r requirements-dev.txt
npm ci
```

### 构建机的模型授权

Git 只跟踪[模型文件清单](scripts/model-files.json)中的文件名、大小、版本和校验值。首次构建时，若本地没有可用模型，请先在 [Hugging Face 模型页](https://huggingface.co/neuphonic/neutts-mini-1) 同意条款并取得访问权，然后在构建机登录。

```sh
.venv/bin/hf auth login
npm run package
```

构建流程会在编译界面前校验 `build/models/neutts-mini-1/`。对于缺失或损坏的文件，先检查本机 Hugging Face 缓存，仍缺少时自动下载锁定版本。所有待替换文件通过校验后才会写入构建目录。离线构建可将 `SONORA_MODEL_SOURCE` 指向已获授权的完整快照根目录。打包时只收录清单指定的模型文件，应用使用者无需登录或下载权重。

构建会生成使用本地临时签名的 `dist/Sonora.app`，再打包为压缩只读磁盘映像 `dist/Sonora-macOS-arm64.dmg`。当前构建流程不包含 Developer ID 签名与 Apple 公证。

| 命令 | 用途 |
| --- | --- |
| `npm run model` | 校验并准备模型 |
| `npm run build` | 准备模型、检查 TypeScript 类型并构建界面 |
| `npm run dev` | 构建并从源码启动应用 |
| `npm run package` | 构建并打包完整离线应用 |
| `npm test` | 运行自动化测试，模型已就绪时包含真实推理测试 |
| `.venv/bin/python tests/check_release.py dist/Sonora-macOS-arm64.dmg` | 挂载 DMG、复制应用并弹出映像，再验证签名、命令行、离线合成、克隆和编辑 |

只调试界面时，可以先运行 `npm run build:ui`，再运行 `.venv/bin/python -m scripts.package_app --preview`。该预览包输出到 `dist/preview/`，仅使用系统音色，无需模型授权。

## GitHub Actions 构建

[Release 工作流](https://github.com/giarld/sonora/actions/workflows/release.yml) 只构建 Apple 芯片 Mac（arm64）和 Windows x64 版本。在仓库的 Actions Secrets 中设置 `HF_TOKEN`，使用有权读取 [NeuTTS Mini 1](https://huggingface.co/neuphonic/neutts-mini-1) 的只读令牌。只有模型下载步骤会接收该令牌。

- **验证构建** · 点击「Run workflow」，选择 `master`。两个平台都会校验模型、运行测试。macOS 挂载 DMG，将应用复制到临时目录，弹出映像后验证应用签名。Windows 安装 MSI、检查开始菜单入口并在测试后卸载。两端都会离线验证 CLI 安装、语音合成、克隆与音轨编辑。手动运行不会上传安装包或创建 Release。
- **准备发布草稿** · 推送形如 `vX.Y.Z` 的标签，版本号须与 `package.json` 和 `studio.VERSION` 一致。两端验证都通过后，工作流会创建 GitHub Release 草稿，附上 `Sonora-macOS-arm64.dmg`、`Sonora-Windows-x64.msi` 和 `SHA256SUMS.txt`。正式发布需手动确认。

### Windows x64 安装包

在 Windows 上本地构建时，需安装 .NET SDK、Python 3.12 x64、uv 和 Node.js 22 或更高版本。按上面的源码构建流程操作，模型登录命令改为 `.venv\Scripts\hf.exe auth login`。`npm run package` 会通过 NuGet 获取 WiX，生成内置模型的 `dist\Sonora-Windows-x64.msi`。

MSI 当前未签名，安装范围为所有用户，需要管理员授权。默认安装到 `%ProgramFiles%\Sonora`，可从开始菜单启动。桌面界面需要 WebView2 Runtime。CLI、PATH 和技能仍由用户在应用设置中按需配置。在 Windows「设置 → 应用 → 已安装的应用」中卸载会保留 `%LOCALAPPDATA%\Sonora` 下的项目和音色。

## 目录结构

| 目录 | 内容 |
| --- | --- |
| [studio/](studio/) | Python 推理引擎、音轨编辑、桌面系统桥接和命令行 |
| [ui/](ui/) | React 界面、TypeScript、样式和图标 |
| [scripts/](scripts/) | 构建工具、模型清单和 Windows 命令入口源码 |
| [skills/](skills/) | 随应用分发的技能 |
| [tests/](tests/) | 自动化测试和发布包检查 |

## 许可证

Sonora 原创源码与文档采用 [MIT 许可证](LICENSE)。NeuTTS、模型、预设音色及其他第三方依赖保留各自的许可。分发或商用前请核对 [NeuTTS 开放许可证](https://github.com/neuphonic/neutts/blob/main/LICENSE) 及[音色来源](https://github.com/neuphonic/neutts/blob/main/neutts/voices/VOICES.md)。随应用提供的许可声明可在「设置 → 语音模型」查看。
