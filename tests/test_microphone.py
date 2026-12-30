"""No physical microphone or personal audio is accessed by these tests."""

import base64
import threading
from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest

from studio import audio, microphone
from studio.desktop import Bridge
from studio.engine import Engine


@pytest.fixture
def recorder(monkeypatch):
    monkeypatch.setattr(microphone, "authorize", lambda: None)
    device = Mock()
    device.recordForDuration_.return_value = True
    device.currentTime.return_value = 3.4
    device.averagePowerForChannel_.return_value = -29.0
    device.isRecording.return_value = True

    def create(path):
        device.path = path
        return device

    monkeypatch.setattr(microphone, "create_recorder", create)
    return device


def test_authorization_cancelled_while_waiting(monkeypatch):
    mic = microphone.Microphone()
    entered, release = threading.Event(), threading.Event()

    def wait():
        entered.set()
        assert release.wait(timeout=3)

    forbidden = Mock(side_effect=AssertionError("must not activate a cancelled recording"))
    monkeypatch.setattr(microphone, "authorize", wait)
    monkeypatch.setattr(microphone, "create_recorder", forbidden)
    result = []
    thread = threading.Thread(target=lambda: result.append(mic.start("a")))
    thread.start()
    assert entered.wait(timeout=3)
    mic.cancel("a")
    release.set()
    thread.join(timeout=3)
    assert result == [False]
    forbidden.assert_not_called()


def test_denied_and_retry(recorder, monkeypatch):
    mic = microphone.Microphone()
    with monkeypatch.context() as m:
        m.setattr(
            microphone, "authorize", Mock(side_effect=PermissionError(microphone.PERMISSION_ERROR))
        )
        with pytest.raises(PermissionError):
            mic.start("a")
    recorder.recordForDuration_.return_value = False
    with pytest.raises(RuntimeError, match="无法开始"):
        mic.start("b")
    assert not recorder.path.parent.exists()
    recorder.recordForDuration_.return_value = True
    assert mic.start("c")
    mic.cancel()


def test_live_levels_cancel_and_retake(recorder):
    mic = microphone.Microphone()
    assert mic.start("a")
    recorder.recordForDuration_.assert_called_once_with(20)
    assert mic.status("a") == {"active": True, "seconds": 3.4, "level": 0.5}
    with pytest.raises(RuntimeError):
        mic.start("b")
    path = recorder.path
    path.write_bytes(b"draft")
    mic.cancel("a")
    recorder.stop.assert_called_once()
    assert not path.parent.exists()
    assert mic.start("b")
    mic.cancel("a")
    assert mic.status("b")["active"]
    with pytest.raises(ValueError):
        mic.finish("a")
    mic.cancel()


@pytest.mark.parametrize(("seconds", "level", "message"), [(0.5, 0.1, "不足"), (5, 0, "静音")])
def test_reject_and_erase_bad_audio(recorder, seconds, level, message):
    mic = microphone.Microphone()
    mic.start("a")
    recorder.path.write_bytes(audio.wav(np.full(round(seconds * audio.RATE), level, dtype="float32")))
    with pytest.raises(ValueError, match=message):
        mic.finish("a")
    assert not recorder.path.parent.exists()
    assert mic.key is None


def test_auto_stop_limit(recorder, tmp_path):
    bridge = Bridge(Engine(tmp_path))
    bridge.mic_start("live")
    recorder.path.write_bytes(audio.wav(np.full(20 * audio.RATE + 500, 0.1, dtype="float32")))
    recorder.isRecording.return_value = False
    assert not bridge.mic_status("live")["active"]
    ref = bridge.mic_finish("live")
    assert ref["seconds"] == 20
    assert len(ref["audio"]) < 1300000
    assert not recorder.path.parent.exists()


@pytest.mark.skipif(not Engine().status()["ready"], reason="model required for reference synthesis")
def test_record_to_clone(recorder, tmp_path):
    engine = Engine(tmp_path)
    bridge = Bridge(engine)
    prompt = "清晨，我推开窗，听见树上的小鸟在唱歌。今天的阳光真好，我们出去走走吧。"
    samples = engine.speak(prompt, "lin")
    assert bridge.mic_start("session")
    recorder.path.write_bytes(audio.wav(samples))
    recording = bridge.mic_finish("session")
    assert not recorder.path.exists()
    preview = audio.read(BytesIO(base64.b64decode(recording["audio"])))
    np.testing.assert_allclose(preview, samples, atol=1 / 32768)
    key = bridge.clone("测试", prompt, "zh", True, recording["audio"])
    saved = Engine(tmp_path).clones()[0]
    assert saved["id"] == key and saved["transcript"] == prompt
    assert np.max(abs(engine.speak("这是一个合成测试。", key))) > 0.001
    assert not list(tmp_path.rglob("*.wav"))


def test_import_still_uses_preview(tmp_path, monkeypatch):
    original = tmp_path / "recorded.wav"
    original.write_bytes(audio.wav(np.full(audio.RATE, 0.2, dtype="float32")))
    monkeypatch.setattr("studio.desktop.dialog_path", lambda *args, **kwargs: original)
    engine = Mock(home=tmp_path)
    engine.clone.return_value = {"id": "ok"}
    bridge = Bridge(engine)
    ref = bridge.recording()
    original.write_bytes(b"changed")
    assert bridge.clone("a", "a", "en", True, ref["audio"]) == "ok"
    np.testing.assert_allclose(audio.read(engine.clone.call_args.args[1]), 0.2, atol=1 / 32768)
