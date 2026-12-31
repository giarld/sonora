import hashlib
import json
from io import BytesIO
from unittest.mock import Mock
from urllib.error import URLError

import pytest

from studio import desktop, updates
from studio.engine import Engine

DMG = "Sonora-macOS-arm64.dmg"
MSI = "Sonora-Windows-x64.msi"
PACKAGE = b"Sonora package"


def metadata(tag="v1.10.0", **fields):
    assets = [
        {
            "name": name,
            "size": len(PACKAGE),
            "digest": "sha256:" + hashlib.sha256(PACKAGE).hexdigest(),
            "browser_download_url": "https://example.org/untrusted",
        }
        for name in (MSI, DMG)
    ]
    return BytesIO(json.dumps({"tag_name": tag, "assets": assets, **fields}).encode())


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "VERSION", "1.2.0")
    monkeypatch.setattr(updates, "installer_name", lambda: DMG)
    return desktop.Bridge(Engine(tmp_path))


@pytest.mark.parametrize(
    "tag,flags",
    [
        ("v1.2.0", {}),
        ("1.1.99", {}),
        ("v2.0.0", {"prerelease": True}),
        ("v2.0.0", {"draft": True}),
    ],
)
def test_only_newer_stable_releases(bridge, monkeypatch, tag, flags):
    monkeypatch.setattr(updates, "urlopen", Mock(return_value=metadata(tag, **flags)))
    assert bridge.check_update() == {"status": "current"}


def test_offline_and_invalid_responses_allow_retry(bridge, monkeypatch):
    request = Mock(side_effect=[URLError("offline"), BytesIO(b"{"), metadata("../../bad"), metadata()])
    monkeypatch.setattr(updates, "urlopen", request)
    monkeypatch.setattr(bridge._engine, "voices", list)
    bridge.boot()
    request.assert_not_called()
    for _ in range(3):
        assert bridge.check_update() == {"status": "failed"}
    assert bridge.check_update() == {
        "status": "available",
        "tag": "v1.10.0",
        "filename": DMG,
        "size": len(PACKAGE),
    }
    assert (
        request.call_args.args[0].full_url
        == "https://api.github.com/repos/giarld/sonora/releases/latest"
    )
    assert request.call_args.kwargs["timeout"] > 0


@pytest.mark.parametrize("assets", [[], [{"name": DMG, "digest": None, "size": 50}]])
def test_release_page_fallback_and_repository_link(bridge, monkeypatch, assets):
    browser = Mock(return_value=True)
    monkeypatch.setattr(desktop.webbrowser, "open", browser)
    monkeypatch.setattr(updates, "urlopen", Mock(return_value=metadata(assets=assets)))
    assert bridge.check_update()["filename"] == ""
    with pytest.raises(ValueError):
        bridge.download_update("v1.10.0")
    bridge.github(True)
    browser.assert_called_with("https://github.com/giarld/sonora/releases/tag/v1.10.0")
    bridge.github(False)
    browser.assert_called_with("https://github.com/giarld/sonora")
    bridge.website()
    browser.assert_called_with("https://github.com/neuphonic/neutts")


@pytest.mark.parametrize("machine,filename", [("arm64", DMG), ("AMD64", MSI)])
def test_download_verify_and_open_on_request(tmp_path, monkeypatch, machine, filename):
    monkeypatch.setattr(updates, "VERSION", "1.2.0")
    monkeypatch.setattr(updates, "MAC", filename == DMG)
    monkeypatch.setattr(updates, "WINDOWS", filename == MSI)
    monkeypatch.setattr(updates.platform, "machine", lambda: machine)
    request = Mock(side_effect=[metadata(), BytesIO(PACKAGE)])
    monkeypatch.setattr(updates, "urlopen", request)
    launch = Mock()
    monkeypatch.setattr(updates.subprocess, "run", launch)
    monkeypatch.setattr(updates.os, "startfile", launch, raising=False)
    bridge = desktop.Bridge(Engine(tmp_path))
    assert bridge.check_update()["filename"] == filename
    with pytest.raises(ValueError):
        bridge.download_update("v9.9.9")
    assert request.call_count == 1
    assert bridge.download_update("v1.10.0")
    assert (
        request.call_args.args[0]
        == f"https://github.com/giarld/sonora/releases/download/v1.10.0/{filename}"
    )
    assert bridge.update_progress() == len(PACKAGE)
    path = tmp_path / "cache" / "updates" / filename
    assert path.read_bytes() == PACKAGE
    assert bridge.download_update("v1.10.0")  # A verified copy can be reused without a new download.
    assert request.call_count == 2
    launch.assert_not_called()
    assert bridge.open_update("v1.10.0")
    if filename == DMG:
        assert launch.call_args.args[0] == ["/usr/bin/open", str(path)]
    else:
        launch.assert_called_once_with(path)
    path.write_bytes(b"x" * len(PACKAGE))
    assert not bridge.open_update("v1.10.0")
    assert launch.call_count == 1


@pytest.mark.parametrize("content", [b"short", b"x" * len(PACKAGE), PACKAGE + b"x"])
def test_invalid_download_is_discarded(bridge, monkeypatch, content):
    monkeypatch.setattr(updates, "urlopen", Mock(side_effect=[metadata(), BytesIO(content)]))
    bridge.check_update()
    with pytest.raises(ValueError):
        bridge.download_update("v1.10.0")
    assert not list(bridge._updates.folder.iterdir())


def test_cancel_and_retry(bridge, monkeypatch):
    class Canceled(BytesIO):
        def read(self, size):
            bridge.cancel_update()
            return super().read(size)

    request = Mock(side_effect=[metadata(), Canceled(PACKAGE), URLError("offline"), BytesIO(PACKAGE)])
    monkeypatch.setattr(updates, "urlopen", request)
    bridge.check_update()
    assert not bridge.download_update("v1.10.0")
    assert not list(bridge._updates.folder.iterdir())
    with pytest.raises(RuntimeError):
        bridge.download_update("v1.10.0")
    assert not list(bridge._updates.folder.iterdir())
    assert bridge.download_update("v1.10.0")
