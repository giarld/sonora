"""One short, user-initiated recording at a time, with a native duration limit."""

import tempfile
import threading
from pathlib import Path

import numpy as np

from . import MAC, audio

MAX_SECONDS = 20
PERMISSION_ERROR = "未获麦克风权限。请在「系统设置 → 隐私与安全性 → 麦克风」中允许 Sonora 访问，再重试。"


def authorize():
    if not MAC:
        raise RuntimeError("当前平台请使用导入录音")
    import AVFoundation as av

    status = av.AVCaptureDevice.authorizationStatusForMediaType_(av.AVMediaTypeAudio)
    if status == av.AVAuthorizationStatusAuthorized:
        return
    if status == av.AVAuthorizationStatusNotDetermined:
        # pywebview runs bridge calls on worker threads. Leave the main event loop
        # free for the permission dialog and never start from the callback itself.
        event = threading.Event()
        granted = False

        def result(allowed):
            nonlocal granted
            granted = bool(allowed)
            event.set()

        av.AVCaptureDevice.requestAccessForMediaType_completionHandler_(av.AVMediaTypeAudio, result)
        if not event.wait(90):
            raise TimeoutError("等待麦克风授权超时，请重试")
        if granted:
            return
    raise PermissionError(PERMISSION_ERROR)


def create_recorder(path):
    import AVFoundation as av
    from Foundation import NSURL

    if av.AVCaptureDevice.defaultDeviceWithMediaType_(av.AVMediaTypeAudio) is None:
        raise RuntimeError("没有找到可用的麦克风，请检查系统的声音输入设置")
    settings = {
        av.AVFormatIDKey: av.kAudioFormatLinearPCM,
        av.AVNumberOfChannelsKey: 1,
        av.AVSampleRateKey: float(audio.RATE),
        av.AVLinearPCMBitDepthKey: 16,
        av.AVLinearPCMIsFloatKey: False,
        av.AVLinearPCMIsBigEndianKey: False,
    }
    recorder, error = av.AVAudioRecorder.alloc().initWithURL_settings_error_(
        NSURL.fileURLWithPath_(str(path)), settings, None
    )
    if recorder is None:
        raise RuntimeError(error.localizedDescription() if error else "无法初始化麦克风")
    recorder.setMeteringEnabled_(True)
    return recorder


class Microphone:
    def __init__(self):
        self.lock = threading.Lock()
        self.key = None
        self.recorder = None
        self.folder = None

    def start(self, key):
        with self.lock:
            if not key or self.key:
                raise RuntimeError("已有录音任务，请先停止")
            self.key = key
        try:
            authorize()
            with self.lock:
                # The dialog might have been closed while macOS asked for permission.
                if self.key != key:
                    return False
                self.folder = tempfile.TemporaryDirectory(prefix="sonora-mic-")
                self.recorder = create_recorder(Path(self.folder.name) / "take.wav")
                if not self.recorder.recordForDuration_(MAX_SECONDS):
                    raise RuntimeError("无法开始录音，请检查麦克风权限和声音输入设备")
                return True
        except Exception:
            self.cancel(key)
            raise

    def _active(self, key):
        if key != self.key or self.recorder is None:
            raise ValueError("录音已结束，请重新录制")
        return self.recorder

    def status(self, key):
        with self.lock:
            recorder = self._active(key)
            if not recorder.isRecording():
                return {"active": False, "seconds": 0, "level": 0}
            recorder.updateMeters()
            db = recorder.averagePowerForChannel_(0)
            return {
                "active": True,
                "seconds": min(MAX_SECONDS, recorder.currentTime()),
                "level": max(0, min(1, (db + 55) / 52)),
            }

    def _reset(self):
        self.key = None
        self.recorder = None
        if self.folder is not None:
            self.folder.cleanup()
            self.folder = None

    def finish(self, key):
        with self.lock:
            recorder = self._active(key)
            try:
                recorder.stop()
                path = Path(self.folder.name) / "take.wav"
                # Hardware may finish a buffer just after the requested end time.
                try:
                    samples = audio.read(path, limit=MAX_SECONDS + 1)[: MAX_SECONDS * audio.RATE]
                except (OSError, ValueError, RuntimeError) as exc:
                    raise ValueError("没有录到有效声音，请检查麦克风后重新朗读") from exc
                if len(samples) < audio.RATE:
                    raise ValueError("录音不足 1 秒，请完整朗读上面的文字")
                if np.max(np.abs(samples)) < 0.001:
                    raise ValueError("录音接近静音，请靠近麦克风并重新朗读")
                return samples
            finally:
                self._reset()

    def cancel(self, key=None):
        with self.lock:
            if key is not None and key != self.key:
                return
            try:
                if self.recorder is not None:
                    self.recorder.stop()
            finally:
                self._reset()
