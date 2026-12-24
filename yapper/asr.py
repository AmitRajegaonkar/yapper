"""Speech-to-text: fine-tuned Whisper (tiny or base) on faster-whisper / CTranslate2.
Output is romanized Hindi / English / Hinglish.

Device: "auto" uses an NVIDIA GPU when one is usable, else CPU.
Precision: "int8" (default, small + fast) or "fp32" (full precision).
"""
from __future__ import annotations

import glob
import os
import re
import sys
import unicodedata

import numpy as np

from . import models

_COMPUTE = {("int8", "cuda"): "int8_float16", ("int8", "cpu"): "int8",
            ("fp32", "cuda"): "float32", ("fp32", "cpu"): "float32"}


def cuda_dirs() -> list:
    """Folders that may hold the CUDA 12 / cuDNN 9 runtime: Yapper's own pip copy first,
    then a system-wide CUDA Toolkit / cuDNN install."""
    dirs = []
    for sp in sys.path:                                         # pip: nvidia-cublas-cu12, ...
        dirs += glob.glob(os.path.join(sp, "nvidia", "*", "bin" if os.name == "nt" else "lib"))
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        roots = [v for k, v in os.environ.items() if k.upper().startswith("CUDA_PATH")]
        roots += glob.glob(os.path.join(pf, "NVIDIA GPU Computing Toolkit", "CUDA", "v12*"))
        dirs += [os.path.join(r, "bin") for r in roots]
        dirs += glob.glob(os.path.join(pf, "NVIDIA", "CUDNN", "v9*", "bin", "12*"))
        dirs += glob.glob(os.path.join(pf, "NVIDIA", "CUDNN", "v9*", "bin"))
    else:
        dirs += glob.glob("/usr/local/cuda*/lib64")
    return [d for d in dict.fromkeys(dirs) if os.path.isdir(d)]


def _add_cuda_dlls() -> None:
    """Windows: make the CUDA libraries findable (Linux uses LD_LIBRARY_PATH, set by run.py)."""
    if os.name != "nt":
        return
    for d in cuda_dirs():
        try:
            os.add_dll_directory(d)
        except OSError:
            pass
        if d not in os.environ.get("PATH", ""):
            os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + d


def cuda_available() -> bool:
    _add_cuda_dlls()
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def gpu_works() -> bool:
    """True if Whisper actually runs on the GPU with the CUDA libraries available right now."""
    _add_cuda_dlls()
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel(str(models.BUNDLED), device="cuda", compute_type="int8_float16")
        list(m.transcribe(np.zeros(16000, np.float32), language="en", beam_size=1, without_timestamps=True)[0])
        return True
    except Exception:
        return False


def _lead_pad(audio: np.ndarray, sr: int, seconds: float = 0.4) -> np.ndarray:
    # a little leading silence stops the decoder mangling the first word
    n = int(sr * seconds)
    a = audio.astype(np.float32)
    return np.concatenate([np.zeros(n, np.float32), a]) if n else a


def _normalize(audio: np.ndarray, target_rms: float = 0.08,
               floor: float = 1e-4, max_gain: float = 20.0) -> np.ndarray:
    """Loudness-normalize so quiet / far-away speech reaches the level Whisper
    expects (quiet input -> low-energy mels -> hallucination). RMS-based with a
    gain cap (so we don't blow up pure noise) and peak safety (no clipping)."""
    if audio.size == 0:
        return audio
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    if rms < floor:                       # essentially silence -> leave as-is
        return audio.astype(np.float32)
    a = audio * min(target_rms / rms, max_gain)
    peak = float(np.abs(a).max())
    if peak > 0.99:
        a = a * (0.99 / peak)
    return a.astype(np.float32)


def latin_transcript(text: str) -> str:
    """Keep Roman-script text, punctuation, numbers and symbols in transcripts."""
    if text.isascii():
        return text
    output = []
    foreign = False
    rejected = False
    for char in text:
        category = unicodedata.category(char)
        if category.startswith("L"):
            foreign = "LATIN" not in unicodedata.name(char, "")
            if foreign:
                rejected = True
                if not output or output[-1] != " ":
                    output.append(" ")
            else:
                output.append(char)
        elif category.startswith("M") and foreign:
            continue
        else:
            output.append(char)
            foreign = False
    # Preserve formatting and newlines while removing gaps left by rejected letters.
    if not rejected:
        return text
    cleaned = re.sub(r"[^\S\r\n]+", " ", "".join(output)).strip()
    return cleaned if any(char.isalnum() for char in cleaned) else ""


def correct_words(text: str, corrections: dict[str, str]) -> str:
    # Match whole phrases once, so a replacement cannot trigger another rule.
    words = {k.strip().lower(): v.strip() for k, v in corrections.items() if k.strip() and v.strip()}
    if not words:
        return text
    phrases = "|".join(map(re.escape, sorted(words, key=len, reverse=True)))
    return re.sub(rf"(?<!\w)(?:{phrases})(?!\w)", lambda m: words.get(m[0].lower(), m[0]),
                  text, flags=re.IGNORECASE)


def correct_spelling(text: str, rules: dict[str, str]) -> str:
    """Match confirmed phrases with equivalent spacing or hyphenation."""
    normalize = lambda value: re.sub(r"[\s\-‐‑–]+", " ", value.strip().lower())
    words = {normalize(key): value.strip() for key, value in rules.items() if key.strip() and value.strip()}
    if not words:
        return text
    patterns = [r"[\s\-‐‑–]+".join(map(re.escape, key.split())) for key in sorted(words, key=len, reverse=True)]
    return re.sub(r"(?<!\w)(?:" + "|".join(patterns) + r")(?!\w)",
                  lambda match: words[normalize(match.group())], text, flags=re.I)


class ASR:
    def __init__(self, cfg):
        self.cfg = cfg
        self._m = None
        self.source = f"{cfg.model} ({cfg.precision})"
        self.device = "cpu"

    # -- loading ------------------------------------------------------------
    def _path(self):
        if self.cfg.model == "local-whisper-ct2":
            return "Local Whisper", self.cfg.precision, self.cfg.local_model_path
        try:
            return self.cfg.model, self.cfg.precision, models.resolve(self.cfg.model, self.cfg.precision)
        except Exception as e:
            if (self.cfg.model, self.cfg.precision) == ("tiny", "int8"):
                raise
            reason = (str(e).strip().splitlines() or [type(e).__name__])[0]
            print(f"[yapper] could not download the {self.cfg.model} model ({reason}); "
                  f"using the bundled tiny model for now.", flush=True)
            return "tiny", "int8", models.resolve("tiny", "int8")

    def _open(self, path, precision, device):
        from faster_whisper import WhisperModel
        m = WhisperModel(str(path), device=device, compute_type=_COMPUTE[(precision, device)],
                         cpu_threads=self.cfg.cpu_threads or 0)
        list(m.transcribe(np.zeros(16000, np.float32), language="en", beam_size=1, without_timestamps=True)[0])  # warm-up: surfaces missing CUDA libs now
        return m

    def load(self):
        if self._m is not None:
            return self
        model, precision, path = self._path()
        _add_cuda_dlls()
        want_gpu = self.cfg.device in ("cuda", "gpu") or (self.cfg.device == "auto" and cuda_available())
        if want_gpu:
            try:
                self._m, self.device = self._open(path, precision, "cuda"), "cuda"
            except Exception as e:
                print(f"[yapper] GPU unavailable ({str(e).splitlines()[0]}); using CPU. "
                      f"To re-run the GPU setup, delete .venv/.installed and start Yapper again.")
        if self._m is None:
            self._m, self.device = self._open(path, precision, "cpu"), "cpu"
        self.source = f"{model} ({precision})"
        return self

    # -- inference ----------------------------------------------------------
    def transcribe(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        self.load()
        terms = list(dict.fromkeys([*self.cfg.vocabulary, *self.cfg.spelling.values()]))[:20]
        segs, _ = self._m.transcribe(
            _lead_pad(_normalize(audio), self.cfg.sample_rate), language="en",
            beam_size=self.cfg.beam_size, temperature=0,
            condition_on_previous_text=False, vad_filter=False,
            without_timestamps=True,                          # the models were fine-tuned without timestamps
            no_repeat_ngram_size=8, repetition_penalty=1.05,
            hotwords=", ".join(terms) or None)
        text = "".join(s.text for s in segs).strip()
        return latin_transcript(text)


def build(cfg) -> ASR:
    if cfg.model == "cohere-nano":
        from .gguf_asr import CohereNanoASR
        return CohereNanoASR(cfg)
    if cfg.model == "whisper-gguf":
        from .gguf_asr import WhisperGGUFASR
        return WhisperGGUFASR(cfg)
    if cfg.model == "local-whisper-gguf":
        from .gguf_asr import LocalWhisperGGUFASR
        return LocalWhisperGGUFASR(cfg)
    return ASR(cfg)
