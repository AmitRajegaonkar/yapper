"""Choose inference devices once during desktop setup."""
from __future__ import annotations

import gc
import statistics
import time
from dataclasses import replace
from pathlib import Path

from . import asr
from .cleanup import Cleanup


def timed_sample(run):
    run()  # Warm up the runtime before measuring.
    times = []
    for _ in range(3):
        start = time.perf_counter()
        result = run()
        times.append(time.perf_counter() - start)
    return statistics.median(times), result


def choose_device(scores):
    if not scores:
        return "cpu"
    # Prefer CPU when the difference is within ordinary timing variation.
    if "cpu" in scores and scores["cpu"] <= scores.get("gpu", float("inf")) * 1.05:
        return "cpu"
    return min(scores, key=scores.get)


def configure(cfg, progress):
    from faster_whisper import decode_audio

    sample = Path(__file__).resolve().parent.parent / "assets" / "benchmark-voice.flac"
    audio = decode_audio(str(sample), sampling_rate=cfg.sample_rate)
    scores, transcripts = {}, {}
    for device in ("cpu", "gpu"):
        engine = None
        try:
            progress(f"Benchmarking speech recognition on {device.upper()}…")
            engine = asr.build(replace(cfg, device=device)).load()
            if device == "gpu" and engine.device.lower() == "cpu":
                continue
            seconds, transcript = timed_sample(lambda: engine.transcribe(audio))
            if transcript.strip():
                scores[device], transcripts[device] = seconds, transcript
        except Exception as exc:
            print(f"[yapper] speech benchmark {device}: {exc}", flush=True)
        finally:
            del engine
            gc.collect()
    cfg.device = choose_device(scores)
    if cfg.use_cleanup and transcripts:
        transcript = transcripts[cfg.device]
        scores = {}
        for device in ("cpu", "gpu"):
            cleaner = Cleanup(device, cfg.cpu_threads)
            try:
                progress(f"Benchmarking cleanup on {device.upper()}…")
                cleaner.prepare()
                if device == "gpu" and cleaner.backend.lower() == "cpu":
                    continue
                seconds, _ = timed_sample(lambda: cleaner.apply(transcript, cfg.cleanup_tone,
                    structure=cfg.cleanup_structure, context=cfg.cleanup_context))
                scores[device] = seconds
            except Exception as exc:
                print(f"[yapper] cleanup benchmark {device}: {exc}", flush=True)
            finally:
                cleaner.close()
        cfg.cleanup_device = choose_device(scores)
    cfg.benchmark_pending = False
    cfg.save("device", "cleanup_device", "benchmark_pending")
    print(f"[yapper] selected speech={cfg.device}, cleanup={cfg.cleanup_device}", flush=True)
