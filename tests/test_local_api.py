import io
import json
import socket
import threading
import unittest
import wave
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from yapper import local_api


class LocalApiTests(unittest.TestCase):
    def test_http_contract(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        cfg = SimpleNamespace(api_enabled=True, api_token="test-token-" * 4,
                              model="moonshine", sample_rate=16000, use_cleanup=True,
                              cleanup_tone="semi-formal", cleanup_structure="lists", cleanup_context="general")
        controller = SimpleNamespace(cfg=cfg, model_ready=True, asr=SimpleNamespace(device="cpu"),
                                     transcribe_audio=Mock(return_value="um hello"), cleanup=Mock())
        controller.cleanup.normalize.return_value = "Hello."
        state = ["idle"]
        api = local_api.LocalSpeechAPI(controller, lambda: state[0])
        with patch.object(local_api, "PORT", port):
            api.start()
            try:
                base = f"http://127.0.0.1:{port}"
                headers = {"Authorization": "Bearer " + cfg.api_token}
                with self.assertRaises(HTTPError) as denied:
                    urlopen(base + "/v1/health", timeout=3)
                self.assertEqual(denied.exception.code, 401)
                with urlopen(Request(base + "/v1/health", headers=headers), timeout=3) as response:
                    self.assertEqual(json.load(response), {"status": "ready", "model": "moonshine"})
                data = io.BytesIO()
                with wave.open(data, "wb") as recording:
                    recording.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                    recording.writeframes(b"\x01\x00" * 16000)
                request = Request(base + "/v1/transcribe?cleanup=true", data=data.getvalue(), headers=headers)
                with urlopen(request, timeout=3) as response:
                    result = json.load(response)
                self.assertEqual(result["raw_text"], "um hello")
                self.assertEqual(result["text"], "Hello.")
                self.assertEqual(result["duration_s"], 1.0)
                self.assertEqual(controller.transcribe_audio.call_args.args[0].shape, (16000,))
                raw_request = Request(base + "/v1/transcribe?cleanup=false", data=data.getvalue(), headers=headers)
                with urlopen(raw_request, timeout=3) as response:
                    result = json.load(response)
                self.assertEqual(result, {"raw_text": "um hello", "text": "um hello", "duration_s": 1.0, "model": "moonshine", "cleanup": False})
                self.assertEqual(controller.cleanup.normalize.call_count, 1)

                def assert_status(req, code):
                    with self.assertRaises(HTTPError) as failure:
                        urlopen(req, timeout=3)
                    self.assertEqual(failure.exception.code, code)

                assert_status(Request(base + "/v1/transcribe", data=b"not audio", headers=headers), 400)
                assert_status(Request(base + "/v1/transcribe", data=b"", headers=headers), 400)
                with patch.object(local_api, "MAX_BYTES", 10):
                    assert_status(raw_request, 413)
                with patch.object(local_api, "MAX_SECONDS", 0.5):
                    assert_status(raw_request, 413)
                state[0] = "listening"
                assert_status(request, 409)
                state[0] = "idle"
                controller.model_ready = False
                assert_status(raw_request, 503)
                assert_status(Request(base + "/v1/health", headers=headers), 503)
                controller.model_ready = True
                self.assertEqual(controller.transcribe_audio.call_count, 2)

                started, release = threading.Event(), threading.Event()
                def slow_transcribe(*args, **kwargs):
                    started.set()
                    release.wait(3)
                    return "um hello"
                controller.transcribe_audio.side_effect = slow_transcribe
                completed = []
                def request_slow():
                    with urlopen(raw_request, timeout=5) as response:
                        completed.append(json.load(response))
                worker = threading.Thread(target=request_slow)
                worker.start()
                try:
                    self.assertTrue(started.wait(3))
                    assert_status(raw_request, 409)
                    assert_status(Request(base + "/v1/health", headers=headers), 409)
                finally:
                    release.set()
                    worker.join(5)
                self.assertEqual(len(completed), 1)
            finally:
                api.server.shutdown()
                api.server.server_close()


if __name__ == "__main__":
    unittest.main()
