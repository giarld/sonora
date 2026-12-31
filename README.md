# Sonora

English · [简体中文](README.zh-CN.md)

Sonora is a local speech studio for macOS and Windows. Turn a script into speech, clone an authorized voice and edit the result on a waveform. The desktop app and the `sonora` command share one [NeuTTS Mini 1](https://github.com/neuphonic/neutts) model and voice library.

[Download for macOS (Apple silicon)](https://github.com/giarld/sonora/releases/latest/download/Sonora-macOS-arm64.dmg) · [Download for Windows (x64)](https://github.com/giarld/sonora/releases/latest/download/Sonora-Windows-x64.msi) · [Release notes and checksums](https://github.com/giarld/sonora/releases/latest)

**Offline use** · A full build includes the model, 20 preset voices, the voice encoder and the Japanese dictionary. Once you have the app, you can work offline without installing Python, signing in or downloading weights.

## Use the app

- **macOS 14 or later, Apple silicon** · Open the DMG, drag Sonora to **Applications**, eject the disk image and open Sonora from Applications. The app is ad hoc signed and has not been notarized by Apple.
- **Windows x64** · Run the unsigned MSI with administrator approval, then open Sonora from Start. The desktop app requires the WebView2 Runtime.

Sonora creates a sample project on first launch.

**App language** · Sonora follows the system language by default. Choose **Settings → App Language** (设置 → 界面语言) to switch between English and Simplified Chinese. The change takes effect immediately and is saved for future launches. It also localizes CLI help and errors. Existing scripts, voices and speech languages stay unchanged.

**Updates** · At startup, the desktop app checks GitHub for the latest stable Sonora release in the background. This check sends no scripts, recordings or voice profiles. You can still work offline. In the sidebar, **GitHub** opens the repository. Below **Settings**, you can see the installed version and check for updates. Select the new version, then **Download update**. Once Sonora verifies the SHA-256 checksum, select **Open installer**, quit Sonora and follow the installation instructions. The CLI skips update checks.

1. **Write or import a script.** Paste up to 2,000 characters into the studio or open a UTF-8 text or Markdown file. Preview voices in the Voice Library. The model supports Chinese, English, Japanese, Korean, French, German, Spanish, Portuguese and Italian.
2. **Choose a voice.** Use a preset or open Voice Cloning. Import a WAV, FLAC or AIFF file with an exact transcript. On macOS you can also record the displayed passage directly. Aim for 5–8 seconds of clear speech from one speaker. Only clone your own voice or a voice you have permission to use.
3. **Generate and review.** Adjust speed and volume, generate a take, then drag across the waveform to audition a selection. Trim, cut, mute or apply fades. Compare takes in History and export 24 kHz, 16-bit mono WAV.

Sonora stores projects, edits, voice profiles and inference caches in `~/Library/Application Support/Sonora` on macOS and `%LOCALAPPDATA%\Sonora` on Windows. Cloning keeps the encoded voice, name, transcript and language locally. Sonora does not upload recordings.

| Shortcut | Action |
| --- | --- |
| ⌘ N | New project |
| ⌘ Return | Generate speech |
| ⌘ E | Export the current track |
| ⌘ , | Open Settings |
| Space | Play or pause |
| ← / → | Seek by one second |
| ⌘ Z / ⇧ ⌘ Z | Undo or redo an edit |

## CLI and agent skill

Select **Settings → Command Line → Install CLI** to create a per-user `sonora` command. Adding its directory to PATH is optional. Open a new terminal after changing PATH. If you move the app, open it at its new location and select **Repair Link** to repair the command.

| Platform | Command location | Optional PATH change |
| --- | --- | --- |
| macOS | `~/.local/bin/sonora` | Add the command directory in `~/.zshrc` |
| Windows x64 | `%LOCALAPPDATA%\Sonora\bin\sonora.exe` | Add the command directory to the user PATH |

You can also pass arguments directly to `Sonora.app/Contents/MacOS/Sonora` or the Windows application executable. Keep the Windows launcher and its adjacent `sonora.ini` together.

```sh
sonora status
sonora voices
sonora say --text "The first train leaves at sunrise." --voice nora --lang en -o train.wav
sonora edit train.wav --op fade-in --end 0.25 -o final.wav
sonora say --file narration.txt --voice nora --speed 1.1 -o story.wav
```

For a voice you are authorized to clone, supply the exact words in the reference recording. Use the returned `id` as the value of `--voice` on subsequent calls.

```sh
sonora clone --name "Narrator" --audio reference.wav --transcript "These are the words I recorded." --lang en --consent
```

Use `sonora --help` for details. Successful commands return JSON. Errors go to stderr with a nonzero exit code. Existing output files are protected unless you pass `--force`.

Install or update the bundled [sonora-tts skill](skills/sonora-tts/SKILL.md) in **Settings → Skill**. Its default location is `~/.agents/skills/sonora-tts`. You can choose another parent directory. Updates preserve local edits.

## Build from source

On an Apple silicon Mac, install Xcode Command Line Tools, Python 3.12, [uv](https://docs.astral.sh/uv/) and Node.js 22 or later.

```sh
git clone https://github.com/giarld/sonora.git
cd sonora
uv venv --python 3.12
uv pip install -r requirements-dev.txt
npm ci
```

### Model access on the build machine

The repository tracks a [manifest of filenames, sizes and hashes](scripts/model-files.json). Weights stay out of Git. For a first build without a local copy, accept the terms on [Hugging Face](https://huggingface.co/neuphonic/neutts-mini-1) and sign in on the build machine.

```sh
.venv/bin/hf auth login
npm run package
```

The build verifies `build/models/neutts-mini-1/` before compiling the UI. For each missing or damaged file, it checks the local Hugging Face cache and then downloads the pinned revision if needed. It verifies replacement files before installing them. For an offline build, set `SONORA_MODEL_SOURCE` to the root of an authorized model snapshot. The packager includes only files on the manifest, along with the application and its dependencies.

The macOS build creates an ad hoc signed `dist/Sonora.app` and packages it in a compressed, read-only disk image at `dist/Sonora-macOS-arm64.dmg`. Developer ID signing and Apple notarization are separate steps outside this build.

| Command | Purpose |
| --- | --- |
| `npm run model` | Verify and prepare only the model files |
| `npm run build` | Prepare the model, type-check the UI and build assets |
| `npm run dev` | Build and open the desktop app from source |
| `npm run package` | Build and package the full offline app |
| `npm test` | Run the test suite, including inference when weights are available |
| `.venv/bin/python tests/check_release.py dist/Sonora-macOS-arm64.dmg` | Mount the DMG, copy the app, eject and verify the signature, CLI, offline synthesis, cloning and editing |

For a UI preview without model access, run `npm run build:ui` followed by `.venv/bin/python -m scripts.package_app --preview`. The preview in `dist/preview/` uses system voices.

## Release builds

The [Release workflow](https://github.com/giarld/sonora/actions/workflows/release.yml) builds only macOS on Apple silicon (arm64) and Windows x64. Set the repository Actions secret `HF_TOKEN` to a read token with access to [NeuTTS Mini 1](https://huggingface.co/neuphonic/neutts-mini-1). Only the model download step receives the token.

- **Verify a build** · Choose **Run workflow** on `master`. Both jobs check the model and run the tests. The macOS job mounts the DMG, copies Sonora to a temporary Applications folder, ejects the image and verifies the copy’s signature. The Windows job installs the MSI, checks the Start menu shortcut and uninstalls the app after testing. Both run offline checks for the CLI launcher, speech synthesis, cloning and audio editing. Manual runs leave no downloadable package and create no release.
- **Prepare a draft** · Push a tag of the form `vX.Y.Z` matching both `package.json` and `studio.VERSION`. After both builds pass, the workflow attaches `Sonora-macOS-arm64.dmg`, `Sonora-Windows-x64.msi` and `SHA256SUMS.txt` to a draft GitHub Release. Publishing is a separate manual step.

### Windows x64 installer

For a local Windows build, install the .NET SDK in addition to Python 3.12 x64, uv and Node.js 22 or later. Follow the source build steps above, using `.venv\Scripts\hf.exe auth login` for model access. `npm run package` restores WiX via NuGet and creates `dist\Sonora-Windows-x64.msi` with the model embedded.

The unsigned MSI installs Sonora for all users and requires administrator approval. The default location is `%ProgramFiles%\Sonora`. Open Sonora from Start. The desktop UI requires the WebView2 Runtime. CLI setup, PATH changes and skill installation remain optional per-user actions in Settings. Uninstalling from **Settings → Apps → Installed apps** preserves projects and voices in `%LOCALAPPDATA%\Sonora`.

## Repository layout

| Directory | Contents |
| --- | --- |
| [studio/](studio/) | Python engine, audio editing, native bridge and CLI |
| [ui/](ui/) | React, TypeScript, styles and app artwork |
| [scripts/](scripts/) | Build tools, model manifest and Windows launcher source |
| [skills/](skills/) | Bundled agent skill |
| [tests/](tests/) | Automated tests and release checks |

## License

Sonora's original source code and documentation are available under the [MIT License](LICENSE). NeuTTS, the model, stock voices and third-party dependencies retain their own licenses. Review the [NeuTTS Open License](https://github.com/neuphonic/neutts/blob/main/LICENSE) and [voice credits](https://github.com/neuphonic/neutts/blob/main/neutts/voices/VOICES.md) before redistribution or commercial use. The app includes license notices in **Settings → Model**.
