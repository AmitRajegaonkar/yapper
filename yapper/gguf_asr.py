"""Local GGUF speech recognition and segmented capture through transcribe.cpp."""
from __future__ import annotations

import numpy as np
import av
import threading
import sys
import re
from queue import SimpleQueue
from pathlib import Path
from .download import download

from .asr import correct_spelling, latin_transcript, _normalize
from .models import CACHE

WHISPER_GGUF = Path(__file__).resolve().parent.parent / "models" / "whisper-tiny.en-Q8_0.gguf"

class SpeechGate:
    """Silero V6 streaming detection with pre-roll and a short speech tail."""

    def __init__(self):
        from faster_whisper.vad import SileroVADModel
        path = Path(__file__).resolve().parent.parent / "models" / "silero_vad_v6.onnx"
        self.session = SileroVADModel(str(path)).session
        self.h = np.zeros((1, 1, 128), np.float32)
        self.c = np.zeros((1, 1, 128), np.float32)
        self.context = np.zeros((1, 64), np.float32)
        self.buffer = np.zeros(0, np.float32)
        self.preroll = np.zeros(0, np.float32)
        self.hangover = 0
        self.silent_samples = 0
        self.discarded_samples = 0
        self.speech_frames = 0
        self.noise_rms = 0.0005
        self.gain = 1.0

    def feed(self, audio: np.ndarray) -> list[np.ndarray]:
        self.buffer = np.concatenate((self.buffer, audio))
        output = []
        while self.buffer.size >= 512:
            frame, self.buffer = self.buffer[:512].copy(), self.buffer[512:]
            rms = float(np.sqrt(np.mean(frame ** 2)))
            # Boost quiet speech for detection only. Retain untouched audio for ASR.
            target = min(8.0, max(1.0, 0.025 / max(rms, 0.001))) if rms > 2 * self.noise_rms else 1.0
            self.gain = 0.8 * self.gain + 0.2 * target
            detection = np.clip(frame * self.gain, -0.99, 0.99)
            model_input = np.concatenate((self.context, detection.reshape(1, -1)), axis=1)
            probability, self.h, self.c = self.session.run(None, {"input": model_input, "h": self.h, "c": self.c})
            self.context = detection[-64:].reshape(1, -1).copy()
            score = float(probability.reshape(-1)[0])
            is_speech = score >= (0.25 if rms > 3 * self.noise_rms else 0.35)
            # Once speech is established, retain a quiet voiced stretch that
            # remains clearly above the learned noise floor even if VAD dips.
            energy_continuation = self.hangover and rms > max(0.0005, 4 * self.noise_rms)
            if not is_speech:
                self.silent_samples += frame.size
                if score < 0.1 and not self.hangover:
                    self.noise_rms = 0.98 * self.noise_rms + 0.02 * rms
            if is_speech or energy_continuation:
                self.speech_frames += 1
                if self.preroll.size:
                    output.append(self.preroll)
                    self.preroll = np.zeros(0, np.float32)
                self.hangover = 16
                output.append(frame)
            elif self.hangover:
                self.hangover -= 1
                output.append(frame)
            else:
                joined = np.concatenate((self.preroll, frame))
                self.discarded_samples += max(0, joined.size - 4096)
                self.preroll = joined[-4096:]
        return output

    def finish(self) -> np.ndarray:
        # Keep the final partial frame whenever speech was recently detected.
        if self.hangover:
            return self.buffer
        self.discarded_samples += self.preroll.size + self.buffer.size
        return np.zeros(0, np.float32)


def _runtime_warning(level: int, message: str) -> None:
    # Keep warnings and errors, but omit per-chunk scheduler allocation logs.
    if level in (2, 3):
        print(f"[yapper] speech runtime: {message.strip()}", file=sys.stderr, flush=True)


class GGUFASR:
    def __init__(self, cfg):
        self.cfg = cfg
        self.source = "GGUF speech model"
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
        raise NotImplementedError("Select a GGUF speech model")

    def _recognition_options(self) -> dict:
        return {}

    def decode_segment(self, audio: np.ndarray) -> str:
        """Recover bounded decoder failures without losing the entire dictation."""
        from transcribe_cpp import OutputTruncated

        rate = self.cfg.sample_rate
        options = self._recognition_options()
        confidence = None

        def run(samples):
            nonlocal confidence
            confidence = None
            with self._inference_lock:
                with self._model.session() as session:
                    result = session.run(np.ascontiguousarray(_normalize(samples), dtype=np.float32), **options)
                    scores = [token.p for token in getattr(result, 'tokens', ())
                              if token.text.strip() and 0 < token.p <= 1]
                    if len(scores) >= 3:
                        confidence = float(np.median(scores))
                    return result.text.strip()

        def recover(samples, split=True):
            try:
                return run(samples)
            except OutputTruncated as exc:
                partial = getattr(exc.partial_result, "text", "").strip()
                # A little silence gives short speech clips more room to end cleanly.
                padding = round(0.4 * rate)
                try:
                    return run(np.pad(samples, (padding, padding))) or partial
                except OutputTruncated as retry:
                    retry_text = getattr(retry.partial_result, "text", "").strip()
                    if split and samples.size >= 3 * rate:
                        middle = samples.size // 2
                        step = max(1, rate // 20)
                        candidates = range(middle - rate // 2, middle + rate // 2, step)
                        cut = min(candidates, key=lambda i: float(np.mean(samples[i:i + step] ** 2))) + step // 2
                        recovered = " ".join(filter(None, (recover(samples[:cut], False), recover(samples[cut:], False))))
                        if recovered:
                            return recovered
                    print(f"[yapper] {self.source} decode incomplete after retry; retaining available transcript", flush=True)
                    return partial or retry_text

        raw = recover(audio)
        cleaned = latin_transcript(raw)
        original_confidence = confidence
        script_error = bool(raw and cleaned != raw)
        low_confidence = confidence is not None and confidence < 0.25
        if script_error or low_confidence or (not cleaned and audio.size >= rate // 2 and
                                               float(np.sqrt(np.mean(audio ** 2))) >= 0.002):
            # Retry only suspicious output, with context at the edges.
            try:
                retry = latin_transcript(recover(np.pad(audio, (rate // 5, rate // 5))))
            except Exception as exc:
                print(f"[yapper] optional speech retry failed: {exc}", flush=True)
                return cleaned
            improved = original_confidence is not None and confidence is not None and confidence > original_confidence + 0.05
            if retry and (not cleaned or (script_error and len(retry.split()) >= len(cleaned.split())) or improved):
                cleaned = retry
        return cleaned

    def transcribe(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        self.load()
        # Bound the amount of audio passed to each recognition call.
        chunk_size = 60 * self.cfg.sample_rate
        parts = []
        for start in range(0, audio.size, chunk_size):
            part = self.decode_segment(audio[start:start + chunk_size])
            if part:
                parts.append(part)
        return " ".join(parts)

    def begin_stream(self, normalizer=None):
        self.load()
        return SegmentedStream(self, normalizer)


class SegmentedStream:
    """Decode short utterances during capture so work does not grow with the whole clip.

    Decode completed segments independently while recording continues.
    The PortAudio callback only enqueues blocks; inference runs on this worker.
    """
    def __init__(self, asr: GGUFASR, normalizer=None):
        self.asr = asr
        self.normalizer = normalizer
        self._blocks = SimpleQueue()
        self._done = threading.Event()
        self._text = ""
        self._error = None
        self._closed = False
        self.wait_seconds = 0.0
        self.asr_seconds = 0.0
        self.vad_silence_seconds = None
        self.vad_removed_seconds = None
        self.decoded_audio_seconds = 0.0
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
        return self._text

    def _run(self) -> None:
        import time

        rate_out = self.asr.cfg.sample_rate
        pending = np.zeros(0, np.float32)
        parts: list[str] = []
        last_audio = None
        resampler = None
        capture_rate = None
        silence_peak = self.asr.cfg.silence_peak
        edge_padding = round(0.25 * rate_out)
        gate = None
        if rate_out == 16000:
            try:
                gate = SpeechGate()
            except Exception as exc:
                print(f"[yapper] Silero VAD unavailable; using volume detection: {exc}", flush=True)

        overlap = np.zeros(0, np.float32)

        def process(audio: np.ndarray, *, pause: bool = False, replace_tail: bool = False) -> None:
            nonlocal last_audio
            threshold = min(silence_peak, 0.0005) if gate is not None else silence_peak
            active = np.flatnonzero(np.abs(audio) >= threshold)
            if not active.size:
                return
            # Keep quiet consonants and word boundaries adjacent to voiced audio.
            start = max(0, int(active[0]) - edge_padding)
            end = min(audio.size, int(active[-1]) + edge_padding + 1)
            audio = audio[start:end]
            self.decoded_audio_seconds += audio.size / rate_out
            started = time.perf_counter()
            raw = self.asr.decode_segment(audio)
            self.asr_seconds += time.perf_counter() - started
            result = correct_spelling(raw, self.asr.cfg.spelling)
            if result:
                if replace_tail and parts:
                    # Retain the earlier decode unless the retry preserves its words.
                    old = re.findall(r"\w+", parts[-1].casefold())
                    new = re.findall(r"\w+", result.casefold())
                    if new[:len(old)] != old or len(new) <= len(old):
                        return
                    parts.pop()
                    self.segments -= 1
                elif overlap.size and parts:
                    # Only deduplicate at an artificial audio overlap, and require
                    # two matching words to avoid deleting intentional repetitions.
                    old = parts[-1].split()
                    new = result.split()
                    for count in range(min(5, len(old), len(new)), 1, -1):
                        if [w.casefold().strip('.,!?;:') for w in old[-count:]] == [w.casefold().strip('.,!?;:') for w in new[:count]]:
                            result = ' '.join(new[count:])
                            break
                    if not result:
                        return
                if (parts and len(parts[-1]) > 1 and result[0].islower() and parts[-1].endswith('.') and
                        not re.search(r'\b(?:[A-Za-z]{1,2}|Mr|Mrs|Dr|Prof|etc|vs)\.$', parts[-1], re.I)):
                    # A lowercase continuation suggests the previous period was
                    # inserted at a segment boundary rather than a sentence end.
                    parts[-1] = parts[-1][:-1]
                parts.append(result)
                last_audio = audio
                self.segments += 1
                if self.normalizer is not None and (pause or result.endswith(('.', '!', '?'))):
                    self.normalizer.submit(" ".join(parts))

        def add(samples: np.ndarray) -> None:
            nonlocal pending, overlap
            if not samples.size:
                return
            pending = np.concatenate((pending, samples.astype(np.float32, copy=False)))
            # Retain a short pre-roll while the microphone is quiet, even during
            # a long thinking pause. Keep the recorder's original audio intact.
            threshold = min(silence_peak, 0.0005) if gate is not None else silence_peak
            if pending.size > edge_padding and float(np.abs(pending).max()) < threshold:
                pending = pending[-edge_padding:].copy()
                return
            # Start decoding completed phrases early, including short dictations.
            # Require a sustained quiet tail so we do not split at brief gaps inside words.
            # Cleanup still receives the accumulated transcript for cross-phrase corrections.
            if pending.size >= round(2.2 * rate_out):
                pause_samples = round(0.32 * rate_out)
                tail = pending[-pause_samples:]
                speech = pending[:-pause_samples]
                speech_rms = float(np.sqrt(np.mean(speech ** 2)))
                tail_rms = float(np.sqrt(np.mean(tail ** 2)))
                if speech_rms > threshold / 2 and tail_rms < max(threshold / 2, speech_rms * 0.18):
                    process(np.concatenate((overlap, pending)), pause=True)
                    overlap = np.zeros(0, np.float32)
                    pending = np.zeros(0, np.float32)
                    return
            # Continuous speech: cut near the quietest 100 ms in the last 2 s.
            if pending.size >= 7 * rate_out:
                start = 5 * rate_out
                step = round(0.1 * rate_out)
                stops = range(start, pending.size - step + 1, step)
                quietest = min(stops, key=lambda at: float(np.mean(pending[at:at + step] ** 2)))
                # Give continuous, fast speech a little more time to find a natural break.
                quiet_rms = float(np.sqrt(np.mean(pending[quietest:quietest + step] ** 2)))
                full_rms = float(np.sqrt(np.mean(pending ** 2)))
                if pending.size < 9 * rate_out and quiet_rms > max(0.0015, full_rms * 0.25):
                    return
                cut = quietest + step // 2
                natural = quiet_rms <= max(threshold / 2, full_rms * 0.25)
                process(np.concatenate((overlap, pending[:cut])), pause=natural)
                overlap = np.zeros(0, np.float32) if natural else pending[max(0, cut - round(0.4 * rate_out)):cut].copy()
                pending = pending[cut:].copy()

        def add_captured(samples: np.ndarray) -> None:
            nonlocal gate
            if gate is None:
                add(samples)
                return
            buffered = np.concatenate((gate.preroll, gate.buffer, samples))
            try:
                speech_frames = gate.feed(samples)
            except Exception as exc:
                print(f"[yapper] Silero VAD failed; using volume detection: {exc}", flush=True)
                # Preserve buffered samples if inference fails during a dictation.
                gate = None
                add(buffered)
                return
            for speech in speech_frames:
                add(speech)

        try:
            while (item := self._blocks.get()) is not None:
                block, rate = item
                if rate == rate_out:
                    add_captured(block)
                else:
                    if resampler is None:
                        capture_rate = rate
                        resampler = av.AudioResampler(format="fltp", layout="mono", rate=rate_out)
                    if capture_rate != rate:
                        raise RuntimeError("microphone rate changed during recording")
                    frame = av.AudioFrame.from_ndarray(block.reshape(1, -1), format="fltp", layout="mono")
                    frame.sample_rate = rate
                    for converted in resampler.resample(frame):
                        add_captured(converted.to_ndarray().reshape(-1))
            if resampler is not None:
                for converted in resampler.resample(None):
                    add_captured(converted.to_ndarray().reshape(-1))
            if gate is not None:
                add(gate.finish())
                self.vad_silence_seconds = gate.silent_samples / rate_out
                self.vad_removed_seconds = gate.discarded_samples / rate_out
            # A tiny trailing piece is better decoded with the preceding context.
            if pending.size and last_audio is not None and pending.size < round(0.7 * rate_out) and not overlap.size:
                threshold = min(silence_peak, 0.0005) if gate is not None else silence_peak
                if float(np.abs(pending).max()) >= threshold:
                    before = last_audio
                    process(np.concatenate((last_audio, pending)), replace_tail=True)
                    if last_audio is before:
                        process(pending)
            elif pending.size:
                process(np.concatenate((overlap, pending)))
            self._text = " ".join(parts).strip()
        except Exception as e:
            self._error = e
        finally:
            self._done.set()


class CohereNanoASR(GGUFASR):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.source = "Cohere Transcribe 2.0 Nano (Q4_K_M, English)"

    @staticmethod
    def model_path() -> Path:
        name = "cohere-transcribe-2.0-nano-Q4_K_M.gguf"
        local = Path(__file__).resolve().parent.parent / "models" / name
        path = local if local.is_file() else CACHE / name
        if path != local:
            download(f"https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/main/{name}",
                     path, 330_000_000, "Cohere Transcribe 2.0 Nano Q4_K_M")
        if path.stat().st_size < 330_000_000:
            raise ValueError(f"Cohere Nano model download is incomplete: {path}")
        with path.open("rb") as model:
            if model.read(4) != b"GGUF":
                raise ValueError(f"Cohere Nano model is not a GGUF file: {path}")
        return path

    def _recognition_options(self) -> dict:
        options = {"language": "en", "transcript_style": "verbatim", "timestamps": "none"}
        if self._model.supports("vocabulary"):
            terms = list(dict.fromkeys([*self.cfg.vocabulary, *self.cfg.spelling.values()]))[:20]
            if terms:
                options["vocabulary"] = terms
        return options


class WhisperGGUFASR(GGUFASR):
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
        dictionary_terms = (value for value in self.cfg.spelling.values()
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
                part = latin_transcript(session.run(chunk, **options).text.strip())
                if part:
                    parts.append(part)
        return " ".join(parts)


class LocalWhisperGGUFASR(WhisperGGUFASR):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.source = "Local Whisper GGUF"

    def model_path(self) -> Path:
        return Path(self.cfg.local_model_path)
