"""English text normalization using S1-mini by Superwhisper via llama.cpp."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from .models import CACHE
from .download import download
from .list_format import preserve_prose, validate_and_number

MODEL_NAME = "s1-mini-q4_k_m.gguf"
MODEL = CACHE / MODEL_NAME
LOCAL_MODEL = Path(__file__).resolve().parent.parent / "models" / MODEL_NAME
MODEL_URL = "https://huggingface.co/superwhisper/s1-mini-GGUF/resolve/main/" + MODEL_NAME
SYSTEM_PROMPT = "You are a text normalizer for speech-to-text transcripts. The input begins with a control line specifying the styling, structure, and context settings; clean the transcript to match those settings and output only the cleaned text."
STYLINGS = ("casual", "semi-casual", "semi-formal", "formal")
STRUCTURES = ("prose", "lists")
CONTEXTS = ("general", "email")
MODEL_BYTES = 484219808
RUNTIME = Path(__file__).resolve().parent.parent / ".venv" / "llama"
RUNTIME_URL = "https://github.com/ggml-org/llama.cpp/releases/download/b13418/llama-b13418-bin-win-cpu-x64.zip"
VULKAN_URL = RUNTIME_URL.replace("win-cpu", "win-vulkan")
VULKAN_RUNTIME = RUNTIME.with_name("llama-vulkan")
DEFAULT_CONTEXT = 4096
LONG_CONTEXT = 8192

_NORMALIZATION_CUES = re.compile(
    r"\b(?:um+|uh+|erm|hmm|like|actually|basically|sorry|wait|correction|rather|instead|"
    r"gonna|wanna|gotta|kinda|sorta|ain't|first|second|third|next|finally|"
    r"items|steps|things|and|or|also|then|plus|including|"
    r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|"
    r"dollars?|rupees?|percent|dot|at sign|am|pm|o'clock)\b", re.I
)


def already_clean(text: str, tone: str, *, structure: str, context: str) -> bool:
    """Only bypass English normalization for a small, already formatted sentence."""
    if tone != "semi-formal" or context != "general" or structure != "prose":
        return False
    text = text.strip()
    words = text.split()
    if not 3 <= len(words) <= 12 or not re.fullmatch(r"[A-Z][A-Za-z]*(?:[ '-][A-Za-z]+)*[.!?]", text):
        return False
    if _NORMALIZATION_CUES.search(text) or re.search(r"\b(\w+)\s+\1\b", text, re.I):
        return False
    if re.search(r"\bi\b|\b(?:im|ive|ill|dont|doesnt|didnt|cant|couldnt|wont|wouldnt|shouldnt|isnt|arent|wasnt|werent|havent|hasnt|youre|theyre|weve|thats|theres|its)\b", text):
        return False
    # Require a familiar sentence opening; fragments and unusual phrasing go to the model.
    return bool(re.match(r"(?:I|We|You|He|She|They|It|This|That|The|Please|Can|Could|Would|Will|Do|Does|Did)\b", text))


def _download(url: str, path: Path, minimum_size: int) -> None:
    name = "S1-mini Q4_K_M" if path == MODEL else f"Cleanup runtime ({path.name})" if path.suffix == ".zip" else f"S1-mini {path.name}"
    download(url, path, minimum_size, name, MODEL_BYTES if path == MODEL else None)


class Cleanup:
    def __init__(self, device: str = "cpu", cpu_threads: int = 0):
        self._lock = threading.RLock()
        self._request_lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._port: int | None = None
        self._prefer_gpu = device != "cpu"
        self._gpu_failed = False
        self._cpu_threads = cpu_threads or max(1, min(6, (os.cpu_count() or 4) // 2))
        self._context_size = DEFAULT_CONTEXT
        self.backend = ""

    def prepare(self, context_size: int = DEFAULT_CONTEXT) -> None:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                if self._context_size >= context_size:
                    return
                self.close()
            if sys.platform != "win32":
                raise RuntimeError("automatic cleanup runtime setup currently supports Windows")
            model = LOCAL_MODEL if LOCAL_MODEL.is_file() else MODEL
            if model == MODEL:
                _download(MODEL_URL, MODEL, MODEL_BYTES)
                license_dir = CACHE / "s1-mini-license"
                for filename in ("LICENSE", "NOTICE"):
                    _download(MODEL_URL.rsplit("/", 1)[0] + "/" + filename, license_dir / filename, 1)
            if model.stat().st_size != MODEL_BYTES:
                raise RuntimeError("S1-mini model file has an unexpected size")
            if self._prefer_gpu and not self._gpu_failed:
                try:
                    self._start(model, context_size, gpu=True)
                    return
                except Exception as exc:
                    self.close()
                    self._gpu_failed = True
                    print(f"[yapper] S1-mini Vulkan unavailable; using CPU: {exc}", flush=True)
            self._start(model, context_size, gpu=False)

    def _start(self, model: Path, context_size: int, *, gpu: bool) -> None:
        runtime = VULKAN_RUNTIME if gpu else RUNTIME
        binary = runtime / "llama-server.exe"
        if not binary.is_file():
            archive = runtime.parent / ("llama-win-vulkan.zip" if gpu else "llama-win-cpu.zip")
            _download(VULKAN_URL if gpu else RUNTIME_URL, archive, 20_000_000)
            runtime.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as z:
                z.extractall(runtime)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        threads = min(4, self._cpu_threads) if gpu else self._cpu_threads
        accelerator = ["--device", "Vulkan0", "--n-gpu-layers", "99"] if gpu else ["--n-gpu-layers", "0"]
        self._process = subprocess.Popen(
            [str(binary), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
             "-t", str(threads), "-c", str(context_size), "--parallel", "1",
             "--no-webui", "--temp", "0", *accelerator],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        self._port = port
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise RuntimeError("cleanup server exited during startup")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                    if response.status == 200:
                        self._context_size = context_size
                        self.backend = "Vulkan" if gpu else "CPU"
                        print(f"[yapper] S1-mini backend={self.backend}, threads={threads}, context={context_size}", flush=True)
                        return
            except Exception:
                time.sleep(0.2)
        self.close()
        raise TimeoutError("cleanup server did not become ready")

    def apply(self, text: str, tone: str = "semi-formal", *,
              structure: str = "lists", context: str = "general") -> str:
        with self._request_lock:
            return self._apply(text, tone, structure=structure, context=context)

    def normalize(self, text: str, tone: str = "semi-formal", *,
                  structure: str = "lists", context: str = "general") -> str:
        if already_clean(text, tone, structure=structure, context=context):
            return text.strip()
        return self.apply(text, tone, structure=structure, context=context)

    def _apply(self, text: str, tone: str, *, structure: str, context: str) -> str:
        if not text.strip():
            return ""
        if tone not in STYLINGS or structure not in STRUCTURES or context not in CONTEXTS:
            raise ValueError("Invalid S1-mini formatting controls")
        # A full transcript gives the model context for lists and email layout.
        if len(text) > 12000:
            return text
        user = f"[Styling: {tone}] [Structure: {structure}] [Context: {context}]\n{text.strip()}"
        prompt = (f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
                  f"<|im_start|>user\n{user}<|im_end|>\n"
                  "<|im_start|>assistant\n<think>\n\n</think>\n\n")
        max_output = min(4096, max(128, len(text.split()) * 5))
        # UTF-8 byte length is a conservative upper bound for ordinary text tokens.
        context = LONG_CONTEXT if len(prompt.encode("utf-8")) + max_output + 64 > DEFAULT_CONTEXT else DEFAULT_CONTEXT
        self.prepare(context)
        body = json.dumps({"prompt": prompt, "temperature": 0,
                           "n_predict": max_output,
                           "stop": ["<|im_end|>"], "cache_prompt": True}).encode("utf-8")
        request = urllib.request.Request(f"http://127.0.0.1:{self._port}/completion", body,
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
        if result.get("truncated") or result.get("stopped_limit"):
            return text
        # An empty reply is valid for filler-only speech.
        proposed = result["content"].strip()
        from .asr import latin_transcript
        if latin_transcript(proposed) != proposed:
            # A script switch during cleanup is a regression: retain the source.
            proposed = text
        if structure == "lists":
            return validate_and_number(text, proposed)
        return preserve_prose(text, proposed)

    def close(self) -> None:
        with self._lock:
            if self._process is not None:
                self._process.terminate()
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                self._process = None
                self._port = None


_REPAIR = re.compile(r"\b(?:sorry|actually|rather|instead|wait|correction|I mean|make that|scratch that|I meant|"
                     r"(?:change|replace) (?:that|it|the previous)|cancel that|forget that|I was wrong|no,?)\b", re.I)
_CONTINUATION = re.compile(
    r"(?:\d+[.)]?\s|(?:(?:I|we|you|he|she|they|it)\s+(?:also|then|still)\b)|"
    r"(?:and|or|but|also|then|plus|including|first|second|third|fourth|fifth|"
    r"next|finally|another|lastly|additionally|one more)\b)", re.I
)
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _stable_prefix(text: str) -> int:
    """Find a completed block, leaving at least two sentences of lookahead."""
    boundaries = list(_SENTENCE_BREAK.finditer(text))
    for boundary in reversed(boundaries[:-1]):
        head, tail = text[:boundary.start()], text[boundary.end():]
        if len(head.split()) < 25 or len(tail.split()) < 15:
            continue
        # Avoid abbreviations, initials, list continuations and quoted fragments.
        if re.search(r"\b(?:[A-Za-z]{1,2}|Mr|Mrs|Dr|Prof|etc|vs)\.$", head, re.I):
            continue
        if _CONTINUATION.match(tail) or _REPAIR.search(tail):
            continue
        if head.count('"') % 2 or head.count('“') != head.count('”'):
            continue
        return boundary.start()
    return 0


class StreamingCleanup:
    """Prepare provisional text while ASR continues; publish only the final result."""

    def __init__(self, cleanup: Cleanup, tone: str, structure: str, context: str):
        self.cleanup = cleanup
        self.settings = dict(tone=tone, structure=structure, context=context)
        self._condition = threading.Condition()
        self._pending = None
        self._final = False
        self._cancelled = False
        self._done = threading.Event()
        self._result = ""
        self.seconds = 0.0
        self.bypassed = False
        self.reused_words = 0
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, text: str) -> None:
        with self._condition:
            if not self._final and not self._cancelled:
                self._pending = text
                self._condition.notify()

    def finish(self, text: str) -> str:
        if already_clean(text, **self.settings):
            self.bypassed = True
            self.cancel()
            return text.strip()
        with self._condition:
            self._pending = text
            self._final = True
            self._condition.notify()
        self._done.wait()
        return text if self._cancelled else self._result

    def cancel(self) -> None:
        with self._condition:
            self._cancelled = True
            self._condition.notify()

    def _run(self) -> None:
        previous_raw, previous_clean = "", ""
        committed_raw = ""
        committed_clean = []
        previous_tail, previous_tail_clean = "", ""
        full_context = self.settings['context'] != 'general'
        try:
            while True:
                with self._condition:
                    self._condition.wait_for(lambda: self._pending is not None or self._cancelled)
                    if self._cancelled:
                        return
                    raw, self._pending = self._pending, None
                    final = self._final
                if raw == previous_raw:
                    cleaned = previous_clean
                else:
                    started = time.perf_counter()
                    try:
                        # ASR can revise a trailing segment. A later correction may
                        # also refer to words already in a cleaned block.
                        if committed_raw and (not raw.startswith(committed_raw + " ") or
                                              _REPAIR.search(raw[len(committed_raw):])):
                            committed_raw = ""
                            committed_clean.clear()
                            previous_tail = previous_tail_clean = ""
                            full_context = True
                        tail = raw[len(committed_raw):].strip()
                        self.reused_words = len(committed_raw.split())
                        cut = _stable_prefix(tail) if not full_context and not final else 0
                        if cut:
                            block = tail[:cut].strip()
                            block_clean = (previous_tail_clean if block == previous_tail else
                                           self.cleanup.normalize(block, **self.settings))
                            committed_raw = " ".join(filter(None, (committed_raw, block)))
                            committed_clean.append(block_clean)
                            tail = tail[cut:].strip()
                            previous_tail = previous_tail_clean = ""
                            # If ASR supplied newer text while this block was running,
                            # skip speculative cleanup of the obsolete tail.
                            with self._condition:
                                if self._pending is not None and not final:
                                    continue
                        tail_clean = (previous_tail_clean if tail == previous_tail else
                                      self.cleanup.normalize(tail, **self.settings))
                        previous_tail, previous_tail_clean = tail, tail_clean
                        cleaned = "\n\n".join(filter(None, (*committed_clean, tail_clean)))
                    except Exception as error:
                        print(f"[yapper] cleanup failed; using raw transcript: {error}", flush=True)
                        cleaned = raw
                        committed_raw = previous_tail = previous_tail_clean = ""
                        committed_clean.clear()
                        self.reused_words = 0
                    finally:
                        self.seconds += time.perf_counter() - started
                    previous_raw, previous_clean = raw, cleaned
                if final:
                    self.reused_words = len(committed_raw.split())
                    self._result = cleaned
                    return
        finally:
            self._done.set()
