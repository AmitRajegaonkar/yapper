"""Authenticated, loopback-only speech API using the desktop's loaded engines."""
from __future__ import annotations

import hmac
import io
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HOST = "127.0.0.1"
PORT = 8765
MAX_BYTES = 32 * 1024 * 1024
MAX_SECONDS = 300


class RecordingTooLarge(ValueError):
    pass


def decode_recording(data: bytes, rate: int):
    import av
    import numpy as np

    chunks = []
    samples = 0
    resampler = av.AudioResampler(format="flt", layout="mono", rate=rate)
    with av.open(io.BytesIO(data), mode="r") as source:
        if not source.streams.audio:
            raise ValueError("The recording contains no audio")
        for frame in source.decode(audio=0):
            for output in resampler.resample(frame):
                block = output.to_ndarray().reshape(-1)
                samples += block.size
                if samples > MAX_SECONDS * rate:
                    raise RecordingTooLarge("Audio exceeds the five-minute limit")
                chunks.append(block)
        for output in resampler.resample(None):
            block = output.to_ndarray().reshape(-1)
            samples += block.size
            if samples > MAX_SECONDS * rate:
                raise RecordingTooLarge("Audio exceeds the five-minute limit")
            chunks.append(block)
    if not chunks or not samples:
        raise ValueError("The recording is empty")
    return np.concatenate(chunks).astype(np.float32, copy=False)


class LocalSpeechAPI:
    def __init__(self, controller, state):
        self.controller = controller
        self.state = state
        self.server = None
        self._request_lock = threading.Lock()

    def start(self):
        if self.server is not None:
            return
        cfg = self.controller.cfg
        if not cfg.api_token:
            cfg.api_token = secrets.token_urlsafe(32)
            cfg.save("api_token")
        api = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(15)

            def log_message(self, *args):
                # Never log request headers, audio, or transcripts.
                pass

            def reply(self, code, payload):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def authorized(self):
                if self.headers.get("Host") not in (f"{HOST}:{PORT}", f"localhost:{PORT}"):
                    self.reply(403, {"error": "Use the local API address"})
                    return False
                supplied = self.headers.get("Authorization", "").encode("utf-8")
                expected = ("Bearer " + cfg.api_token).encode("utf-8")
                if not cfg.api_enabled or not hmac.compare_digest(supplied, expected):
                    self.reply(401, {"error": "API key required"})
                    return False
                return True

            def do_GET(self):
                if not self.authorized():
                    return
                if urlsplit(self.path).path != "/v1/health":
                    self.reply(404, {"error": "Unknown endpoint"})
                    return
                if not api.controller.model_ready:
                    status, code = ("unavailable" if api.state() == "error" else "loading"), 503
                elif api.state() in ("listening", "processing") or api._request_lock.locked():
                    status, code = "busy", 409
                else:
                    status, code = "ready", 200
                self.reply(code, {"status": status, "model": cfg.model})

            def do_POST(self):
                if not self.authorized():
                    return
                path = urlsplit(self.path)
                if path.path != "/v1/transcribe":
                    self.reply(404, {"error": "Unknown endpoint"})
                    return
                if not api._request_lock.acquire(blocking=False):
                    self.reply(409, {"error": "Transcription engine is busy"})
                    return
                try:
                    self.transcribe(path)
                finally:
                    api._request_lock.release()

            def transcribe(self, path):
                if not api.controller.model_ready:
                    self.reply(503, {"error": "Speech model is loading or unavailable"})
                    return
                if api.state() in ("listening", "processing"):
                    self.reply(409, {"error": "Yapper is dictating; retry shortly"})
                    return
                cleanup = parse_qs(path.query).get("cleanup", ["false"])[0].lower()
                if cleanup not in ("true", "false"):
                    self.reply(400, {"error": "cleanup must be true or false"})
                    return
                if cleanup == "true" and not cfg.use_cleanup:
                    self.reply(503, {"error": "Enable English cleanup in Yapper first"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = 0
                if length > MAX_BYTES:
                    self.reply(413, {"error": "Provide an audio body of at most 32 MiB"})
                    return
                if length <= 0:
                    self.reply(400, {"error": "Provide a nonempty audio recording"})
                    return
                try:
                    body = self.rfile.read(length)
                    if len(body) != length:
                        raise ValueError("Incomplete recording")
                    audio = decode_recording(body, cfg.sample_rate)
                except RecordingTooLarge:
                    self.reply(413, {"error": "Audio exceeds the five-minute limit"})
                    return
                except Exception:
                    self.reply(400, {"error": "Invalid or incomplete audio recording"})
                    return
                if not cfg.api_enabled or api.state() in ("listening", "processing"):
                    self.reply(409, {"error": "Yapper is busy or the API was disabled"})
                    return
                try:
                    raw = api.controller.transcribe_audio(audio, wait=False)
                    text = raw
                    if cleanup == "true" and raw.strip():
                        text = api.controller.cleanup.normalize(raw, cfg.cleanup_tone,
                                                                structure=cfg.cleanup_structure, context=cfg.cleanup_context)
                    payload = {"raw_text": raw, "text": text, "duration_s": round(audio.size / cfg.sample_rate, 3),
                               "model": cfg.model, "cleanup": cleanup == "true"}
                except BlockingIOError:
                    self.reply(409, {"error": "Transcription engine is busy"})
                    return
                except Exception:
                    self.reply(503, {"error": "Transcription or cleanup engine unavailable"})
                    return
                self.reply(200, payload)

        self.server = ThreadingHTTPServer((HOST, PORT), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        server, self.server = self.server, None
        if server is not None:
            def close():
                server.shutdown()
                server.server_close()
            threading.Thread(target=close, daemon=True).start()
