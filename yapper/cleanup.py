"""Optional local dictation cleanup with Spokenly Cleanup 1 and llama.cpp."""
from __future__ import annotations

import json
import os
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
