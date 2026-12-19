"""Report download progress without depending on the desktop interface."""
from __future__ import annotations

import time
from pathlib import Path
from urllib.request import urlopen

_report = lambda **fields: None


def set_progress_reporter(reporter):
    global _report
    _report = reporter


def download(url: str, path: Path, minimum_size: int, name: str, expected_size: int | None = None) -> None:
    if path.is_file() and path.stat().st_size >= minimum_size:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".download")
    received = 0
    total = expected_size
    started = time.monotonic()

    def report(state):
        elapsed = time.monotonic() - started
        speed = received / elapsed if received and elapsed > 0 else 0
        _report(name=name, received=received, total=total, speed=speed, state=state)

    print(f"[yapper] downloading {name} ...", flush=True)
    report("downloading")
    try:
        with urlopen(url, timeout=60) as source, temp.open("wb") as output:
            length = source.headers.get("Content-Length")
            if length and length.isdigit() and int(length) > 0:
                total = int(length)
            started = time.monotonic()
            last_report = started
            report("downloading")
            while block := source.read(1024 * 1024):
                output.write(block)
                received += len(block)
                now = time.monotonic()
                if now - last_report >= 0.25:
                    report("downloading")
                    last_report = now
        if received < minimum_size or (total is not None and received != total) or (expected_size is not None and received != expected_size):
            raise OSError(f"incomplete or invalid download: {name}")
        temp.replace(path)
        total = received
        report("complete")
    except Exception:
        report("failed")
        raise
    finally:
        temp.unlink(missing_ok=True)
