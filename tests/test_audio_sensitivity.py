"""Soft input should reach streaming recognition and move the OSD meter."""
import unittest
import time
from types import SimpleNamespace

import numpy as np

from yapper.config import Config
from yapper.gguf_asr import GGUFASR, SegmentedStream
from yapper.recorder import Recorder


class FakeModel:
    def __init__(self):
        self.peaks = []

    def session(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def run(self, audio):
        self.peaks.append(float(np.abs(audio).max()))
        return SimpleNamespace(text="soft speech")


class AudioSensitivityTests(unittest.TestCase):
    def setUp(self):
        self.cfg = Config()
        samples = np.arange(self.cfg.sample_rate, dtype=np.float32)
        self.quiet = 0.005 * np.sin(2 * np.pi * 220 * samples / self.cfg.sample_rate)

    def test_quiet_audio_moves_meter(self):
        recorder = Recorder(self.cfg.sample_rate)
        recorder._meter_block = self.quiet
        self.assertGreater(max(recorder.meter_levels()), 0)

    def test_stereo_phase_cancellation_is_avoided(self):
        recorder = Recorder(self.cfg.sample_rate)
        recorder._channels = 2
        recorder._callback(np.column_stack((self.quiet, -self.quiet)), len(self.quiet), None, False)
        self.assertGreater(float(np.abs(recorder._preroll[-1]).max()), 0.004)

    def test_quiet_audio_reaches_streaming_model_with_gain(self):
        asr = GGUFASR(self.cfg)
        asr._model = FakeModel()
        stream = SegmentedStream(asr)
        stream.feed(self.quiet, self.cfg.sample_rate)
        stream.finish()
        self.assertEqual(stream.result(), "soft speech")
        self.assertGreater(asr._model.peaks[0], 0.02)

    def test_silence_does_not_reach_streaming_model(self):
        asr = GGUFASR(self.cfg)
        asr._model = FakeModel()
        stream = SegmentedStream(asr)
        stream.feed(np.zeros(self.cfg.sample_rate, np.float32), self.cfg.sample_rate)
        stream.finish()
        self.assertEqual(stream.result(), "")
        self.assertEqual(asr._model.peaks, [])

    def test_soft_speech_decodes_during_a_pause(self):
        asr = GGUFASR(self.cfg)
        asr._model = FakeModel()
        audio = np.concatenate((np.tile(self.quiet, 5),
                                np.zeros(round(0.4 * self.cfg.sample_rate), np.float32)))
        stream = SegmentedStream(asr)
        stream.feed(audio, self.cfg.sample_rate)
        deadline = time.monotonic() + 1
        while stream.segments == 0 and time.monotonic() < deadline:
            time.sleep(0.01)
        decoded_before_finish = stream.segments > 0
        stream.finish()
        self.assertEqual(stream.result(), "soft speech")
        self.assertTrue(decoded_before_finish)


if __name__ == "__main__":
    unittest.main()
