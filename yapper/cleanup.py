"""Optional local dictation cleanup with Spokenly Cleanup 1 and llama.cpp."""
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

MODEL = CACHE / "cleanup-1-q8_0.gguf"
MODEL_URL = "https://huggingface.co/spokenly/cleanup-1-gguf/resolve/main/cleanup-1-q8_0.gguf"
RUNTIME = Path(__file__).resolve().parent.parent / ".venv" / "llama"
RUNTIME_URL = "https://github.com/ggml-org/llama.cpp/releases/download/b13418/llama-b13418-bin-win-cpu-x64.zip"

_LIST_NUMBERS = {word: value for value, word in enumerate(
    ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine"), 1)}
_LIST_NUMBERS.update({"first": 1, "second": 2, "third": 3, "fourth": 4,
                      "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9})
_LIST_MARKER = re.compile(
    r"(?P<boundary>^|(?<=[.!?;,])\s+)"
    r"(?P<number>[1-9]|one|two|three|four|five|six|seven|eight|nine|"
    r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)"
    r"(?:[.):,]|\s*[-–])?\s+(?=\w)", re.IGNORECASE)
_LOOSE_LIST_MARKER = re.compile(
    r"(?<!\S)(?P<number>[1-9]|one|two|three|four|five|six|seven|eight|nine|"
    r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)\s+(?=\w)", re.IGNORECASE)
def format_spoken_list(text: str) -> str:
    """Lay out clear numbered sequences or short, parallel list sentences."""
    text = text.strip()
    if not text:
        return text
    items = []
    for matches, minimum in ((list(_LIST_MARKER.finditer(text)), 2),
                             (list(_LOOSE_LIST_MARKER.finditer(text)), 3)):
        if items or len(matches) < minimum or matches[0].start() != 0:
            continue
        numbers = [int(m.group("number")) if m.group("number").isdigit()
                   else _LIST_NUMBERS[m.group("number").lower()] for m in matches]
        if numbers == list(range(1, len(numbers) + 1)):
            items = [text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
                     for i, m in enumerate(matches)]
            if any(not item or len(item.split()) < 2 for item in items):
                items = []
    if not items:
        # Streaming ASR and cleanup often produce commas, or no punctuation at all.
        # Repeated opening phrases are a strong list signal in either case.
        opening = re.findall(r"\b[\w']+\b", text[:80])[:3]
        for width in (3, 2):
            if len(opening) < width:
                continue
            phrase = r"\b" + r"\s+".join(map(re.escape, opening[:width])) + r"\b"
            starts = list(re.finditer(phrase, text, re.IGNORECASE))
            if 3 <= len(starts) <= 9 and starts[0].start() == 0:
                possible = [text[match.start():starts[i + 1].start() if i + 1 < len(starts) else len(text)]
                            for i, match in enumerate(starts)]
                if all(width + 1 <= len(re.findall(r"\b[\w']+\b", item)) <= 20 for item in possible):
                    items = [re.sub(r"(?:[,;]?\s+)(?:and|also|then)\b\s*$", "", item.strip(), flags=re.IGNORECASE)
                             .rstrip(" ,;") for item in possible]
                    items = [item if item.endswith((".", "!", "?")) else item + "." for item in items]
                    break
        if not items:
            sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
            words = [re.findall(r"\b[\w']+\b", sentence) for sentence in sentences]
            if (3 <= len(sentences) <= 9 and all(2 <= len(part) <= 12 for part in words)
                    and words[0][0].lower() not in {"i", "we", "you", "he", "she", "they", "it", "the", "a"}
                    and all(part[0].lower() == words[0][0].lower() for part in words[1:])):
                items = sentences
    if not items:
        return format_compact_list(text)
    return "\n".join(f"{i}. {item}" for i, item in enumerate(items, 1))


def format_compact_list(text: str) -> str:
    """Format a short comma-and list without depending on its topic or opening words."""
    body = text.rstrip(" .!?")
    if ("," not in body or re.search(r"[.!?;\n]", body) or
            not re.search(r"(?:,\s*|\s+)(?:and|or)\s+\S", body, re.IGNORECASE)):
        return text
    parts = [part.strip() for part in re.split(r",\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+",
                                               body, flags=re.IGNORECASE)]
    sizes = [len(part.split()) for part in parts]
    if not 3 <= len(parts) <= 9 or not 1 <= sizes[0] <= 20 or any(not 1 <= n <= 6 for n in sizes[1:]):
        return text
    intro = ""
    if len(parts) >= 4 and sizes[0] <= 2 and any(n > 1 for n in sizes[1:]):
        intro, parts = parts[0], parts[1:]
    elif len(set(sizes[1:])) == 1 and sizes[0] > sizes[1] + 1:
        tokens = list(re.finditer(r"\S+", parts[0]))
        split = tokens[-sizes[1]].start()
        candidate = parts[0][:split].rstrip()
        if candidate and candidate.split()[-1].lower() not in {"a", "an", "the", "some"}:
            intro, parts[0] = candidate, parts[0][split:]
    heading = intro.rstrip(":") + ":\n" if intro else ""
    return heading + "\n".join(f"{i}. {part}" for i, part in enumerate(parts, 1))


def _download(url: str, path: Path, minimum_size: int) -> None:
    if path.is_file() and path.stat().st_size >= minimum_size:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".download")
    print(f"[yapper] downloading {path.name} ...", flush=True)
    try:
        with urllib.request.urlopen(url, timeout=60) as source, temp.open("wb") as output:
            while block := source.read(1024 * 1024):
                output.write(block)
        if temp.stat().st_size < minimum_size:
            raise OSError(f"incomplete download: {path.name}")
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def format_tone(text: str, tone: str) -> str:
    """Make the documented tone's visible formatting reliable after cleanup."""
    if tone == "auto" or not text.strip():
        return text
    result = text.strip()
    if tone in ("casual", "very casual") and result.endswith(".") and not result.endswith("..."):
        result = result[:-1]
    if tone == "very casual":
        for index, char in enumerate(result):
            if char.isalpha():
                if index + 1 < len(result) and (result[index + 1].islower() or
                                                 (char == "I" and result[index + 1].isspace())):
                    result = result[:index] + char.lower() + result[index + 1:]
                break
    elif tone == "formal":
        for index, char in enumerate(result):
            if char.isalpha():
                result = result[:index] + char.upper() + result[index + 1:]
                break
        if len(result.split()) >= 3 and result[-1].isalnum():
            result += "."
    return result


class Cleanup:
    def __init__(self):
        self._lock = threading.RLock()
        self._process: subprocess.Popen | None = None
        self._port: int | None = None

    def prepare(self) -> None:
        with self._lock:
            if self._process is not None and self._process.poll() is None:
                return
            if sys.platform != "win32":
                raise RuntimeError("automatic cleanup runtime setup currently supports Windows")
            binary = RUNTIME / "llama-server.exe"
            if not binary.is_file():
                archive = RUNTIME.parent / "llama-win-cpu.zip"
                _download(RUNTIME_URL, archive, 20_000_000)
                RUNTIME.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(archive) as z:
                    z.extractall(RUNTIME)
            _download(MODEL_URL, MODEL, 639_000_000)
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self._process = subprocess.Popen(
                [str(binary), "-m", str(MODEL), "--host", "127.0.0.1", "--port", str(port),
                 "-t", "4", "-c", "2048", "--no-webui"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
            self._port = port
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if self._process.poll() is not None:
                    raise RuntimeError("cleanup server exited during startup")
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
                        if response.status == 200:
                            return
                except Exception:
                    time.sleep(0.2)
            self.close()
            raise TimeoutError("cleanup server did not become ready")

    def apply(self, text: str, tone: str = "auto", before: str = "") -> str:
        if not text.strip():
            return text
        self.prepare()
        tone_line = f"tone: {tone}\n" if tone in ("formal", "casual", "very casual") else ""
        before_line = f"before: {' '.join(before.split())[-160:]}\n" if before.strip() else ""
        body = json.dumps({"prompt": f"{tone_line}{before_line}text: {text.strip()}\nout:", "temperature": 0,
                           "n_predict": 256, "stop": ["[end of text]"]}).encode("utf-8")
        request = urllib.request.Request(f"http://127.0.0.1:{self._port}/completion", body,
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            cleaned = json.load(response)["content"].strip()
        return format_tone(cleaned or text, tone)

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
