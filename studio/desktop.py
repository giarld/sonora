"""Native window, dialogs and a local-only bridge. No application HTTP server."""

import base64
import re
import threading
import webbrowser
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import webview

from . import ASSETS, MAC, VERSION, atomic, audio, i18n, install, read_json, write_json
from .engine import Engine
from .i18n import t
from .microphone import Microphone
from .updates import GITHUB, Updater

LIMIT = 768 * 1024


def dialog_path(window, kind, **options):
    result = window.create_file_dialog(kind, **options)
    if not result:
        return None
    return Path(result if isinstance(result, str) else result[0])


class Bridge:
    def __init__(self, engine):
        self._engine = engine
        self._home = engine.home
        self._window = None
        self._workspace = self._home / "studio.json"
        self._prefs = self._home / "skill-folder.json"
        self._skills = Path(read_json(self._prefs, {}).get("path", Path.home() / ".agents/skills"))
        self._mic = Microphone()
        self._updates = Updater(self._home)
        self._save_lock = threading.Lock()
        self._revision = -1

    def boot(self):
        return dict(
            version=VERSION,
            interface=i18n.current(),
            model=self._engine.status(),
            voices=self.voices(),
            workspace=read_json(self._workspace),
            cli=install.cli_state(),
            skill=install.skill_state(self._skills),
        )

    def set_language(self, preference):
        old = native_labels()
        result = i18n.change(self._home, preference)
        labels = native_labels()
        if self._window is not None and old != labels:
            self._window.localization.update(labels)
            if MAC:
                update_mac_menu(old, labels)
        return result

    def voices(self):
        return [{k: v for k, v in voice.items() if k != "transcript"} for voice in self._engine.voices()]

    def save(self, workspace, revision):
        # pywebview invokes each call on its own thread, sometimes out of order.
        with self._save_lock:
            if revision > self._revision:
                write_json(self._workspace, workspace)
                self._revision = revision

    def _track(self, key):
        if not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError(t("无效音轨", "Invalid track."))
        return self._home / "tracks" / (key + ".wav")

    def _store(self, samples):
        key = uuid4().hex
        content = audio.wav(samples)
        atomic(self._track(key), content)
        return {"id": key, "seconds": len(samples) / audio.RATE}

    def audio_chunk(self, key, offset):
        with self._track(key).open("rb") as f:
            f.seek(offset)
            return base64.b64encode(f.read(LIMIT)).decode()

    def discard(self, keys):
        for key in keys:
            self._track(key).unlink(missing_ok=True)

    def generate(self, text, voice, lang, speed, volume):
        return self._store(self._engine.speak(text, voice, lang, speed, volume))

    def preview(self, text, voice, lang):
        return base64.b64encode(audio.wav(self._engine.speak(text[:120], voice, lang))).decode()

    def edit(self, key, op, start, end):
        return self._store(audio.edit(audio.read(self._track(key)), op, start, end))

    def export(self, key, title):
        safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title)[:80].strip()
        path = dialog_path(
            self._window,
            webview.FileDialog.SAVE,
            save_filename=(safe or "Sonora") + ".wav",
            file_types=("Wave (*.wav)",),
        )
        if path:
            if not path.suffix:
                path = path.with_suffix(".wav")
                if path.exists():
                    raise ValueError(
                        t(
                            "该 WAV 文件已经存在，请换一个名称",
                            "A WAV file with that name already exists. Choose another name.",
                        )
                    )
            if path.suffix.lower() != ".wav":
                raise ValueError(t("请将音轨保存为 .wav 文件", "Save the track as a .wav file."))
            atomic(path, self._track(key).read_bytes())
            return str(path)

    def import_text(self):
        path = dialog_path(self._window, webview.FileDialog.OPEN, file_types=("Text (*.txt;*.md)",))
        if path:
            with path.open(encoding="utf-8-sig") as f:
                text = f.read(2001)
            if len(text) > 2000:
                raise ValueError(
                    t(
                        "文稿超过 2000 字，请拆分后导入",
                        "The script exceeds 2,000 characters. Split it before importing.",
                    )
                )
            return text

    def recording(self):
        path = dialog_path(
            self._window, webview.FileDialog.OPEN, file_types=("Audio (*.wav;*.flac;*.aiff)",)
        )
        if path:
            return self._reference(path.name, audio.read(path, limit=20))

    def _reference(self, name, samples):
        return {
            "name": name,
            "seconds": len(samples) / audio.RATE,
            "audio": base64.b64encode(audio.wav(samples)).decode(),
        }

    def mic_start(self, key):
        return self._mic.start(key)

    def mic_status(self, key):
        return self._mic.status(key)

    def mic_finish(self, key):
        return self._reference(t("现场录音", "Microphone recording"), self._mic.finish(key))

    def mic_cancel(self, key):
        self._mic.cancel(key)

    def clone(self, name, transcript, lang, consent, encoded):
        # Clone the exact preview, even if an imported file changes after selection.
        if not encoded or len(encoded) > 1_300_000:
            raise ValueError(t("请选择参考录音", "Choose a reference recording."))
        reference = BytesIO(base64.b64decode(encoded, validate=True))
        voice = self._engine.clone(name, reference, transcript, lang, consent)
        return voice["id"]

    def remove_clone(self, key):
        self._engine.remove_clone(key)

    def notices(self):
        import neutts

        voices = Path(neutts.__file__).parent / "voices/VOICES.md"
        files = [
            self._engine.folder / name
            for name in (
                "LICENSE",
                "THIRD_PARTY_NOTICES.md",
                "licenses/Apache-2.0.txt",
                "japanese/COPYING",
            )
        ]
        files.extend([voices, ASSETS / "NOTICES.txt"])
        return "\n\n".join(
            path.read_text(encoding="utf-8", errors="replace") for path in files if path.is_file()
        )

    def website(self):
        webbrowser.open("https://github.com/neuphonic/neutts")

    def github(self, release):
        latest = self._updates.release
        url = f"{GITHUB}/releases/tag/{latest.tag}" if release and latest else GITHUB
        if not webbrowser.open(url):
            raise RuntimeError(t("无法打开浏览器", "Couldn’t open the browser."))

    def check_update(self):
        return self._updates.check()

    def download_update(self, tag):
        return self._updates.download(tag)

    def update_progress(self):
        return self._updates.downloaded

    def cancel_update(self):
        self._updates.cancelled.set()

    def open_update(self, tag):
        return self._updates.open_installer(tag)

    def cli_state(self):
        return install.cli_state()

    def install_cli(self, add_path):
        return install.install_cli(add_path)

    def skill_folder(self):
        path = dialog_path(self._window, webview.FileDialog.FOLDER)
        if path:
            self._skills = path
            write_json(self._prefs, {"path": str(path)})
        return install.skill_state(self._skills)

    def install_skill(self):
        return install.install_skill(self._skills)


def native_labels():
    return {
        "global.saveFile": t("导出音频", "Export Audio"),
        "global.cancel": t("取消", "Cancel"),
        "global.ok": t("确定", "OK"),
        "cocoa.menu.about": t("关于", "About"),
        "cocoa.menu.hide": t("隐藏", "Hide"),
        "cocoa.menu.quit": t("退出", "Quit"),
        "cocoa.menu.services": t("服务", "Services"),
        "cocoa.menu.view": t("显示", "View"),
        "cocoa.menu.edit": t("编辑", "Edit"),
        "cocoa.menu.hideOthers": t("隐藏其他", "Hide Others"),
        "cocoa.menu.showAll": t("显示全部", "Show All"),
        "cocoa.menu.cut": t("剪切", "Cut"),
        "cocoa.menu.copy": t("拷贝", "Copy"),
        "cocoa.menu.paste": t("粘贴", "Paste"),
        "cocoa.menu.selectAll": t("全选", "Select All"),
        "cocoa.menu.fullscreen": t("进入全屏幕", "Enter Full Screen"),
        "sonora.settings": t("设置…", "Settings…"),
    }


def update_mac_menu(previous, current):
    """Rename the existing items on the main thread, keeping their actions and shortcuts."""
    import AppKit
    from Foundation import NSOperationQueue

    changes = {old: current[key] for key, old in previous.items()}

    def refresh():
        menu = AppKit.NSApp.mainMenu()
        if menu is None:
            return
        for root in menu.itemArray():
            submenu = root.submenu()
            if submenu is None:
                continue
            title = submenu.title()
            if title in changes:
                submenu.setTitle_(changes[title])
                root.setTitle_(changes[title])
            for item in submenu.itemArray():
                title = item.title()
                if title in changes:
                    item.setTitle_(changes[title])
                    continue
                for key in ("about", "hide", "quit"):
                    prefix = previous["cocoa.menu." + key]
                    if title.startswith(prefix + " "):
                        item.setTitle_(changes[prefix] + title[len(prefix) :])
                        break

    NSOperationQueue.mainQueue().addOperationWithBlock_(refresh)


def mac_titlebar(window):
    import AppKit

    native = window.native
    native.setStyleMask_(native.styleMask() | AppKit.NSWindowStyleMaskFullSizeContentView)
    native.setTitleVisibility_(AppKit.NSWindowTitleHidden)
    native.setTitlebarAppearsTransparent_(True)
    titlebar = native.contentView().superview().subviews().lastObject()
    if hasattr(titlebar, "setBackgroundColor_"):
        titlebar.setBackgroundColor_(AppKit.NSColor.clearColor())
    if hasattr(native, "setTitlebarSeparatorStyle_"):
        native.setTitlebarSeparatorStyle_(AppKit.NSTitlebarSeparatorStyleNone)


def start():
    html = ASSETS / "index.html"
    if not html.is_file():
        raise RuntimeError(t("请先执行 npm run build", "Run npm run build first."))
    bridge = Bridge(Engine())
    webview.settings["ALLOW_FILE_URLS"] = False
    window = webview.create_window(
        "Sonora",
        html=html.read_text(encoding="utf-8").replace(
            '<html lang="zh-CN">', t('<html lang="zh-CN">', '<html lang="en">'), 1
        ),
        js_api=bridge,
        width=1180,
        height=800,
        min_size=(940, 680),
        background_color="#F6F7FB",
        text_select=True,
        easy_drag=False,
    )
    bridge._window = window
    window.events.closing += lambda: bridge._mic.cancel()
    window.events.closing += bridge.cancel_update
    if MAC:
        # The web view fills the title bar. Keep its buttons and their icons out of window drags.
        webview.settings["DRAG_REGION_SELECTOR"] = (
            ".brand, .brand img, main > header, main > header > div"
        )
        webview.settings["DRAG_REGION_DIRECT_TARGET_ONLY"] = True
        window.events.before_show += mac_titlebar
    menu = []
    if MAC:
        from webview.menu import Menu, MenuAction

        def preferences():
            window.evaluate_js("window.dispatchEvent(new Event('sonoraSettings'))")

        menu.append(Menu("__app__", [MenuAction(native_labels()["sonora.settings"], preferences)]))
    webview.start(menu=menu, localization=native_labels())
