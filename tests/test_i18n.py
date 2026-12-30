"""The saved interface language never selects or rewrites project audio."""

import pytest

from studio import i18n, read_json, write_json
from studio.cli import parser
from studio.desktop import Bridge, native_labels
from studio.engine import Engine


@pytest.fixture(autouse=True)
def isolated_locale(monkeypatch):
    monkeypatch.setattr(i18n, "_current", {"preference": "system", "language": "zh"})
    monkeypatch.setattr(i18n, "system_language", lambda: "zh")


def test_language_switch_and_reload(tmp_path, monkeypatch):
    engine = Engine(tmp_path)
    monkeypatch.setattr(engine, "voices", lambda: [])
    bridge = Bridge(engine)
    workspace = {"current": "a", "projects": [{"title": "早安", "lang": "zh", "voice": "lin"}]}
    bridge.save(workspace, 1)
    assert i18n.load(tmp_path) == {"preference": "system", "language": "zh"}
    assert native_labels()["sonora.settings"] == "设置…"
    assert bridge.set_language("en") == {"preference": "en", "language": "en"}
    assert native_labels()["sonora.settings"] == "Settings…"
    assert "Local speech studio" in parser().format_help()
    assert read_json(tmp_path / "interface.json") == {"preference": "en"}
    assert i18n.load(tmp_path)["language"] == "en"
    assert bridge.boot()["interface"]["language"] == "en"
    assert bridge.boot()["workspace"] == workspace
    with pytest.raises(ValueError, match="permission"):
        engine.clone("test", None, "test", "en", False)
    assert bridge.set_language("system")["language"] == "zh"
    monkeypatch.setattr(i18n, "system_language", lambda: "en")
    assert i18n.load(tmp_path)["language"] == "en"
    assert bridge.set_language("zh")["language"] == "zh"
    assert i18n.load(tmp_path)["language"] == "zh"
    assert "本地语音工作室" in parser().format_help()
    assert bridge.boot()["workspace"] == workspace


def test_invalid_preference_does_not_break_startup(tmp_path):
    write_json(tmp_path / "interface.json", {"preference": "unsupported"})
    assert i18n.load(tmp_path)["preference"] == "system"
    (tmp_path / "interface.json").write_text("{")
    assert i18n.load(tmp_path)["language"] == "zh"
    i18n.change(tmp_path, "en")
    with pytest.raises(ValueError, match="Unsupported"):
        i18n.change(tmp_path, "bad")
    assert i18n.load(tmp_path)["language"] == "en"
