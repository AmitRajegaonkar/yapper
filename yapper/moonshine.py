"""Moonshine Streaming Medium GGUF through the local transcribe.cpp runtime."""
from __future__ import annotations

import numpy as np
import av
import threading
import sys
from queue import SimpleQueue
from pathlib import Path
from urllib.request import urlopen

from .asr import correct_words, _normalize
from .models import CACHE

WHISPER_GGUF = Path(__file__).resolve().parent.parent / "models" / "whisper-tiny.en-Q8_0.gguf"

REPO = "BadRobots/moonshine-streaming-medium-gguf"
FILE = "moonshine-streaming-medium-Q8_0.gguf"
URL = f"https://huggingface.co/{REPO}/resolve/main/{FILE}"


def _runtime_warning(level: int, message: str) -> None:
    # Keep warnings and errors, but omit per-chunk scheduler allocation logs.
    if level in (2, 3):
        print(f"[yapper] speech runtime: {message.strip()}", file=sys.stderr, flush=True)


def model_path() -> Path:
    path = CACHE / FILE
    if path.is_file() and path.stat().st_size > 290_000_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".download")
    print(f"[yapper] downloading Moonshine Q8 (~296 MB) from {REPO} ...", flush=True)
    try:
        with urlopen(URL, timeout=60) as source, temp.open("wb") as output:
            while block := source.read(1024 * 1024):
                output.write(block)
        if temp.stat().st_size < 290_000_000:
            raise OSError("Moonshine download was incomplete")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path


class MoonshineASR:
    def __init__(self, cfg):
        self.cfg = cfg
        self.source = "Moonshine Streaming Medium (Q8)"
        self.device = "cpu"
        self._model = None
        self._inference_lock = threading.Lock()

    def load(self):
        if self._model is not None:
            return self
        import transcribe_cpp
        transcribe_cpp.set_log_callback(_runtime_warning)
        path = self.model_path()
        backend = "cpu" if self.cfg.device == "cpu" else "auto"
        self._model = transcribe_cpp.Model(path, backend=backend)
        device = self._model.device
        self.device = f"{device.kind} ({device.description.strip()})" if device.kind != "cpu" else "cpu"
        return self

    @staticmethod
    def model_path() -> Path:
        return model_path()

    def transcribe(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        self.load()
        # Moonshine's positional table accepts at most 81.9 seconds per run.
        chunk_size = 60 * self.cfg.sample_rate
        parts = []
        with self._inference_lock:
            with self._model.session() as session:
                for start in range(0, audio.size, chunk_size):
                    chunk = np.ascontiguousarray(_normalize(audio[start:start + chunk_size]), dtype=np.float32)
                    part = session.run(chunk).text.strip()
                    if part:
                        parts.append(part)
        return correct_words(" ".join(parts), self.cfg.corrections)

    def begin_stream(self, cleanup=None):
        self.load()
        return MoonshineStream(self, cleanup)


class MoonshineStream:
    """Decode short utterances during capture so work does not grow with the whole clip.

    Moonshine's native stream repeatedly revisits its history on this machine,
    making later feeds slower than real time. Short offline runs are much faster.
    The PortAudio callback only enqueues blocks; inference runs on this worker.
    """
    def __init__(self, asr: MoonshineASR, cleanup=None):
        self.asr = asr
        self.cleanup = cleanup
        self.applied_cleanup = cleanup is not None
        self._blocks = SimpleQueue()
        self._done = threading.Event()
        self._text = ""
        self._error = None
        self._closed = False
        self.wait_seconds = 0.0
        self.asr_seconds = 0.0
        self.cleanup_seconds = 0.0
        self.segments = 0
        threading.Thread(target=self._run, daemon=True).start()

    def feed(self, block: np.ndarray, rate: int) -> None:
        if not self._closed:
            self._blocks.put((block, rate))

    def finish(self) -> None:
        if not self._closed:
            self._closed = True
            self._blocks.put(None)

    def result(self) -> str:
        import time
        start = time.perf_counter()
        self._done.wait()
        self.wait_seconds = time.perf_counter() - start
        if self._error is not None:
            raise self._error
        return correct_words(self._text, self.asr.cfg.corrections)

    def _run(self) -> None:
        import time

        rate_out = self.asr.cfg.sample_rate
        pending = np.zeros(0, np.float32)
        parts: list[str] = []
        last_audio = None
        resampler = None
        capture_rate = None

        def process(audio: np.ndarray) -> None:
            nonlocal last_audio
            if audio.size == 0 or float(np.abs(audio).max()) < self.asr.cfg.silence_peak:
                return
            started = time.perf_counter()
            with self.asr._inference_lock:
                with self.asr._model.session() as session:
                    raw = session.run(np.ascontiguousarray(_normalize(audio), dtype=np.float32)).text.strip()
            self.asr_seconds += time.perf_counter() - started
            result = correct_words(raw, self.asr.cfg.corrections)
            if result and self.cleanup is not None:
                started = time.perf_counter()
                try:
                    before = " ".join(" ".join(parts).split())[-160:]
                    result = self.cleanup.apply(result, self.asr.cfg.cleanup_tone, before=before)
                    result = correct_words(result, self.asr.cfg.corrections)
                except Exception as exc:
                    print(f"[yapper] segment cleanup failed; using raw text: {exc}", flush=True)
                self.cleanup_seconds += time.perf_counter() - started
            if result:
                parts.append(result)
                last_audio = audio
                self.segments += 1

        def add(samples: np.ndarray) -> None:
            nonlocal pending
            if not samples.size:
                return
            pending = np.concatenate((pending, samples.astype(np.float32, copy=False)))
            # Wait long enough to keep spoken self-corrections in one piece.
            if pending.size >= round(4.5 * rate_out):
                tail = pending[-round(0.35 * rate_out):]
                whole_rms = float(np.sqrt(np.mean(pending ** 2)))
                tail_rms = float(np.sqrt(np.mean(tail ** 2)))
                if whole_rms > 0.002 and tail_rms < max(0.0015, whole_rms * 0.18):
                    process(pending)
                    pending = np.zeros(0, np.float32)
                    return
            # Continuous speech: cut near the quietest 100 ms in the last 2 s.
            if pending.size >= 7 * rate_out:
                start = 5 * rate_out
                step = round(0.1 * rate_out)
                stops = range(start, pending.size - step + 1, step)
                quietest = min(stops, key=lambda at: float(np.mean(pending[at:at + step] ** 2)))
                cut = quietest + step
                process(pending[:cut])
                pending = pending[cut:].copy()

        try:
            while (item := self._blocks.get()) is not None:
                block, rate = item
                if rate == rate_out:
                    add(block)
                else:
                    if resampler is None:
                        capture_rate = rate
                        resampler = av.AudioResampler(format="fltp", layout="mono", rate=rate_out)
                    if capture_rate != rate:
                        raise RuntimeError("microphone rate changed during recording")
                    frame = av.AudioFrame.from_ndarray(block.reshape(1, -1), format="fltp", layout="mono")
                    frame.sample_rate = rate
                    for converted in resampler.resample(frame):
                        add(converted.to_ndarray().reshape(-1))
            if resampler is not None:
                for converted in resampler.resample(None):
                    add(converted.to_ndarray().reshape(-1))
            # A tiny trailing piece is better decoded with the preceding context.
            if pending.size and last_audio is not None and pending.size < round(0.7 * rate_out):
                if float(np.abs(pending).max()) >= self.asr.cfg.silence_peak:
                    pending = np.concatenate((last_audio, pending))
                    parts.pop()
                    self.segments -= 1
                else:
                    pending = np.zeros(0, np.float32)
            if pending.size:
                process(pending)
            self._text = " ".join(parts).strip()
        except Exception as e:
            self._error = e
        finally:
            self._done.set()


class WhisperGGUFASR(MoonshineASR):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.source = "Whisper Tiny English (Q8 GGUF)"

    @staticmethod
    def model_path() -> Path:
        if not WHISPER_GGUF.is_file():
            raise FileNotFoundError(f"Whisper GGUF not found at {WHISPER_GGUF}")
        return WHISPER_GGUF

    def transcribe(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        self.load()
        # Saved dictionary replacements are also useful during recognition.
        # Prefer explicit terms, and avoid biasing Whisper with whole sentences.
        dictionary_terms = (value for value in self.cfg.corrections.values()
                            if isinstance(value, str) and len(value.strip()) <= 40
                            and len(value.split()) <= 4)
        terms = list(dict.fromkeys(term.strip() for term in
                                   [*self.cfg.vocabulary, *dictionary_terms]
                                   if isinstance(term, str) and term.strip()))[:20]
        # Whisper shares a small prompt budget between vocabulary and context.
        options = {"vocabulary": terms} if terms and self._model.supports("vocabulary") else {}
        chunk_size = 60 * self.cfg.sample_rate
        parts = []
        with self._model.session() as session:
            for start in range(0, audio.size, chunk_size):
                chunk = np.ascontiguousarray(_normalize(audio[start:start + chunk_size]), dtype=np.float32)
                part = session.run(chunk, **options).text.strip()
                if part:
                    parts.append(part)
        return correct_words(" ".join(parts), self.cfg.corrections)


class LocalMoonshineASR(MoonshineASR):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.source = "Local Moonshine GGUF"

    def model_path(self) -> Path:
        return Path(self.cfg.local_model_path)


class LocalWhisperGGUFASR(WhisperGGUFASR):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.source = "Local Whisper GGUF"

    def model_path(self) -> Path:
        return Path(self.cfg.local_model_path)
