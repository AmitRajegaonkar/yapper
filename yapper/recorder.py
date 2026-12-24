"""Mic capture. The stream stays open; a hotkey just flips `capturing`, so
start/stop are instant. A short pre-roll is kept so the first syllable survives."""
from __future__ import annotations

import threading
import re
from collections import deque

import av
import numpy as np
import sounddevice as sd


def _microphone_label(name: str) -> str | None:
    """Physical-device label, or None for system/loopback pseudo inputs."""
    lowered = name.lower()
    if any(x in lowered for x in ("sound mapper", "primary sound capture", "stereo mix", "pc speaker", "loopback", "amdafdinstall")):
        return None
    if "(" in name:
        inner = name.rsplit("(", 1)[1].rstrip(")").strip()
        inner = re.sub(r"\s+(?:input|output)$", "", inner, flags=re.IGNORECASE).strip()
        inner = re.sub(r"\bDev$", "Device", inner, flags=re.IGNORECASE)
        if inner:
            if lowered.startswith("headset microphone"):
                return f"Headset ({inner})"
            return inner
    return re.sub(r"\s+(?:input|output)$", "", name, flags=re.IGNORECASE).strip() or None


def _device_key(label: str) -> str:
    # Some MME names are truncated ("Dev" instead of "Device").
    normalized = re.sub(r"\bdev\b", "device", label.lower())
    return re.sub(r"[^a-z0-9]+", "", normalized)


def _main_input_devices(devices: list[dict], selected: dict | None) -> list[dict]:
    priority = {"Windows WASAPI": 0, "MME": 1, "Windows DirectSound": 2, "Windows WDM-KS": 3}
    choices: dict[str, dict] = {}
    for device in devices:
        label = _microphone_label(device["name"])
        if label is None:
            if selected != {"name": device["name"], "hostapi": device["hostapi"]}:
                continue
            label = device["name"]
        key = _device_key(label)
        candidate = {**device, "label": label}
        previous = choices.get(key)
        chosen = selected == {"name": device["name"], "hostapi": device["hostapi"]}
        if previous is None or chosen or (selected != {"name": previous["name"], "hostapi": previous["hostapi"]}
                                            and priority.get(device["hostapi"], 9) < priority.get(previous["hostapi"], 9)):
            choices[key] = candidate
    return sorted(choices.values(), key=lambda item: item["label"].lower())


class Recorder:
    def __init__(self, sample_rate: int = 16000, preroll_s: float = 0.6,
                 input_device: dict | None = None):
        self.sample_rate = sample_rate
        self.input_device = input_device
        self._block = 1600  # 100 ms
        self._preroll = deque(maxlen=max(1, round(preroll_s * sample_rate / self._block)))
        self._capturing = False
        self._meter_block = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._stream: sd.InputStream | None = None
        self._capture_rate = sample_rate
        self._channels = 1
        self._capture_errors = 0
        self._clipped_samples = 0
        self.on_block = None  # callback(block, capture_rate), called only while capturing

    @staticmethod
    def _all_input_devices() -> list[dict]:
        hostapis = sd.query_hostapis()
        return [dict(index=d["index"], name=d["name"], hostapi=hostapis[d["hostapi"]]["name"])
                for d in sd.query_devices() if d["max_input_channels"] > 0]

    def input_devices(self) -> list[dict]:
        return _main_input_devices(self._all_input_devices(), self.input_device)

    def _device(self) -> dict:
        if self.input_device is None:
            return sd.query_devices(kind="input")
        if not isinstance(self.input_device, dict):
            raise RuntimeError("invalid saved microphone selection; choose one from the tray menu")
        for item in self._all_input_devices():
            if (item["name"] == self.input_device.get("name") and
                    item["hostapi"] == self.input_device.get("hostapi")):
                return sd.query_devices(item["index"])
        raise RuntimeError(f"microphone {self.input_device.get('name')!r} is unavailable; "
                           "choose another input from the tray menu")

    def ensure_open(self) -> None:
        if self._stream is not None:
            return
        device = self._device()
        native_rate = round(device["default_samplerate"])
        formats = list(dict.fromkeys(((self.sample_rate, 1), (native_rate, 1),
                                      (native_rate, min(2, device["max_input_channels"])))))
        errors = []
        for rate, channels in formats:
            stream = None
            try:
                stream = sd.InputStream(device=device["index"], samplerate=rate, channels=channels, dtype="float32",
                                        blocksize=round(rate * 0.1), callback=self._callback)
                self._capture_rate = rate
                self._channels = channels
                stream.start()
                self._stream = stream
                if rate != self.sample_rate or channels != 1:
                    print(f"[yapper] microphone: {device['name']} at {rate} Hz, {channels} channel(s); "
                          f"converting to {self.sample_rate} Hz mono", flush=True)
                return
            except Exception as e:
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                errors.append(f"{rate} Hz/{channels} channel(s): {e}")
        raise RuntimeError(f"could not open microphone {device['name']!r}. "
                           f"Check that it is connected and selected as the system input device. "
                           + "; ".join(errors))

    def _callback(self, indata, frames, time_info, status):
        if self._channels > 1:
            block = indata.mean(axis=1)
            channel_power = np.mean(indata ** 2, axis=0)
            # Avoid cancellation and dilution when only one channel contains speech.
            if np.mean(block ** 2) < 0.55 * float(channel_power.max()):
                block = indata[:, int(channel_power.argmax())]
            block = block.astype(np.float32, copy=True)
        else:
            block = indata.copy().reshape(-1)
        with self._lock:
            (self._chunks if self._capturing else self._preroll).append(block)
            if self._capturing:
                self._meter_block = block
                self._capture_errors += int(bool(status))
                self._clipped_samples += int(np.count_nonzero(np.abs(block) >= 0.999))
            if self._capturing and self.on_block is not None:
                self.on_block(block, self._capture_rate)

    def meter_levels(self) -> list[float] | None:
        """Seven short RMS measurements from the newest 100 ms of live audio."""
        with self._lock:
            block, self._meter_block = self._meter_block, None
        if block is None or block.size < 7:
            return None
        samples = block[:block.size // 7 * 7].reshape(7, -1)
        rms = np.sqrt(np.mean(samples * samples, axis=1))
        # Map RMS to a dBFS scale with room for normal and loud speech.
        # -60 dBFS is the meter floor; only near full scale reaches the top.
        db = 20 * np.log10(np.maximum(rms, 1e-6))
        return np.clip((db + 60) / 60, 0, 1).round(2).tolist()

    def tail_active(self) -> bool:
        """Check for sustained speech near the end of the capture tail."""
        with self._lock:
            recent = self._chunks[-12:]
        if len(recent) < 3:
            return False
        levels = [float(np.sqrt(np.mean(block ** 2))) for block in recent if block.size]
        if len(levels) < 3:
            return False
        floor = float(np.percentile(levels[:-2], 20))
        return min(levels[-2:]) > max(0.003, floor * 2.5)

    def start(self) -> None:
        self.ensure_open()
        with self._lock:
            self._chunks = list(self._preroll)
            self._preroll.clear()
            self._meter_block = None
            self._capture_errors = self._clipped_samples = 0
            self._capturing = True
            if self.on_block is not None:
                for block in self._chunks:
                    self.on_block(block, self._capture_rate)

    def stop(self) -> np.ndarray:
        with self._lock:
            self._capturing = False
            self._meter_block = None
            chunks, self._chunks = self._chunks, []
            self.on_block = None
            capture_errors, clipped = self._capture_errors, self._clipped_samples
        if capture_errors or clipped:
            print(f"[yapper] microphone quality: callback errors={capture_errors}, clipped samples={clipped}", flush=True)
        audio = np.concatenate(chunks).astype(np.float32) if chunks else np.zeros(0, np.float32)
        if audio.size and self._capture_rate != self.sample_rate:
            frame = av.AudioFrame.from_ndarray(audio.reshape(1, -1), format="fltp", layout="mono")
            frame.sample_rate = self._capture_rate
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=self.sample_rate)
            converted = resampler.resample(frame) + resampler.resample(None)
            audio = np.concatenate([f.to_ndarray().reshape(-1) for f in converted]).astype(np.float32)
        return audio

    @property
    def recording(self) -> bool:
        return self._capturing

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop(); self._stream.close()
            finally:
                self._stream = None
        with self._lock:
            self._capturing = False
            self._chunks = []
            self._preroll.clear()
            self.on_block = None
