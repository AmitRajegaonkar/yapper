"""Push-to-talk pipeline: hotkey -> record -> transcribe (worker) -> paste.

Decode completed clips in order while allowing the next recording to start.
"""
from __future__ import annotations

import threading
import time
import sys
from queue import SimpleQueue

import numpy as np
from PySide6.QtCore import QObject, QMimeData, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .paste import foreground_window, focused_control, send_ctrl_v
from .cleanup import Cleanup, StreamingCleanup
from .recorder import Recorder


class Controller(QObject):
    sig_state = Signal(str)     # loading/idle/listening/processing/done/error
    sig_paste = Signal(str, object, int, float)
    sig_transcript = Signal(str, bool, str, float)
    sig_ready = Signal(bool)
    sig_cleanup_ready = Signal(bool, str)
    sig_timing = Signal(dict)

    def __init__(self, config, asr):
        super().__init__()
        self.cfg = config
        self.asr = asr
        self.cleanup = Cleanup(config.cleanup_device, config.cpu_threads)
        self.recorder = Recorder(config.sample_rate, input_device=config.input_device)
        self.ready = False
        self.model_ready = False
        self.last_error = ""
        self._session = 0
        self._clips = SimpleQueue()
        self._live_stream = None
        self._released_at = None
        self._target_window = None
        self._target_control = None
        self._last_click = 0.0
        self._mouse_listener = None
        if sys.platform == "win32":
            from pynput import mouse
            self._mouse_listener = mouse.Listener(on_click=self._on_mouse_click)
            self._mouse_listener.start()
        self._clipboard_generation = 0
        self._mic_lock = threading.RLock()
        self.sig_paste.connect(self._do_paste)
        threading.Thread(target=self._process, daemon=True).start()

    def _on_mouse_click(self, x, y, button, pressed):
        if pressed:
            self._last_click = time.monotonic()

    def load_models(self) -> None:
        def _run():
            try:
                self.asr.load()
                self.model_ready = True
            except Exception as e:
                self.last_error = str(e)
                print(f"[yapper] model load failed: {e}")
                self.sig_ready.emit(False)
                return
            try:
                self.recorder.ensure_open()
            except Exception as e:
                self.last_error = str(e)
                print(f"[yapper] microphone failed: {e}")
                self.sig_ready.emit(False)
                return
            self.ready = True
            self.last_error = ""
            self.sig_ready.emit(True)
            if self.cfg.use_cleanup:
                self.prewarm_cleanup()
        threading.Thread(target=_run, daemon=True).start()

    def on_hotkey_start(self) -> None:
        with self._mic_lock:
            if not self.ready:
                return
            self._session += 1
            self._released_at = None
            if self.recorder.recording:
                # Re-pressed during post-roll. Invalidate the pending stop and keep the audio.
                return
            try:
                self._target_window = foreground_window()
                self._target_control = focused_control()
                self._target_click_time = time.monotonic()
                if self.cfg.model in ("moonshine", "local-moonshine"):
                    normalizer = None
                    if self.cfg.use_cleanup:
                        normalizer = StreamingCleanup(self.cleanup, self.cfg.cleanup_tone,
                                                      self.cfg.cleanup_structure, self.cfg.cleanup_context)
                    try:
                        self._live_stream = self.asr.begin_stream(normalizer)
                    except Exception:
                        if normalizer is not None:
                            normalizer.cancel()
                        raise
                    self.recorder.on_block = self._live_stream.feed
                self.recorder.start()
            except Exception as e:
                self.last_error = str(e)
                if self._live_stream is not None:
                    if self._live_stream.normalizer is not None:
                        self._live_stream.normalizer.cancel()
                    self._live_stream.finish()
                    self._live_stream = None
                self.recorder.on_block = None
                print(f"[yapper] microphone failed: {e}", flush=True)
                self.ready = False
                self.sig_state.emit("error")
                return
        self.sig_state.emit("listening")

    def on_hotkey_stop(self) -> None:
        if not self.recorder.recording:
            return
        self._released_at = time.perf_counter()
        # keep capturing a short tail: users often release the key before they
        # finish the last word. The stream is always live, so just delay stop().
        threading.Timer(self.cfg.postroll_s, self._finalize, args=(self._session,)).start()

    def cancel_recording(self) -> None:
        with self._mic_lock:
            self._session += 1
            self._released_at = None
            self._target_window = None
            if self.recorder.recording:
                self.recorder.stop()
            if self._live_stream is not None:
                if self._live_stream.normalizer is not None:
                    self._live_stream.normalizer.cancel()
                self._live_stream.finish()
                self._live_stream = None
        self.sig_state.emit("idle")

    def _finalize(self, session: int) -> None:
        with self._mic_lock:
            if session != self._session or not self.recorder.recording:
                return
            audio = self.recorder.stop()
            live_stream, self._live_stream = self._live_stream, None
            target = (self._target_window, self._target_control, self._target_click_time)
            released_at = self._released_at
            if live_stream is not None:
                live_stream.finish()
        too_short = audio.size < self.cfg.min_seconds * self.cfg.sample_rate
        silent = audio.size == 0 or float(np.abs(audio).max()) < self.cfg.silence_peak
        if too_short or silent:
            if live_stream is not None and live_stream.normalizer is not None:
                live_stream.normalizer.cancel()
            if session == self._session:
                self.sig_state.emit("idle")
            return
        self.sig_state.emit("processing")
        self._clips.put((audio, session, live_stream, released_at, target))

    def switch_microphone(self, selection: dict | None) -> bool:
        with self._mic_lock:
            if selection == self.recorder.input_device:
                return True
            previous = self.recorder.input_device
            was_ready = self.ready
            self._session += 1
            self.recorder.close()
            if self._live_stream is not None:
                if self._live_stream.normalizer is not None:
                    self._live_stream.normalizer.cancel()
                self._live_stream.finish()
                self._live_stream = None
            self.recorder.input_device = selection
            try:
                self.recorder.ensure_open()
            except Exception as e:
                self.last_error = str(e)
                print(f"[yapper] microphone switch failed: {e}", flush=True)
                self.recorder.input_device = previous
                try:
                    self.recorder.ensure_open()
                except Exception as restore_error:
                    print(f"[yapper] previous microphone could not be reopened: {restore_error}", flush=True)
                    self.ready = False
                    self.sig_state.emit("error")
                else:
                    self.sig_state.emit("idle")
                return False
            self.ready = self.model_ready
            self.last_error = ""
            self.sig_state.emit("idle")
            if self.ready and not was_ready:
                self.sig_ready.emit(True)
            return True

    def _process(self) -> None:
        while True:
            audio, session, live_stream, released_at, target_window = self._clips.get()
            normalizer = live_stream.normalizer if live_stream is not None else None
            try:
                if live_stream is not None:
                    try:
                        text = live_stream.result()
                    except Exception as e:
                        print(f"[yapper] streaming failed; retrying completed clip: {e}", flush=True)
                        text = self.asr.transcribe(audio)
                else:
                    text = self.asr.transcribe(audio)
                from .asr import correct_words, correct_spelling
                text = correct_spelling(text, self.cfg.spelling)
                cleanup_seconds = 0.0
                cleanup_wait = 0.0
                if normalizer is not None:
                    if self.cfg.use_cleanup:
                        started = time.perf_counter()
                        text = normalizer.finish(text)
                        cleanup_wait = time.perf_counter() - started
                        cleanup_seconds = normalizer.seconds
                    else:
                        normalizer.cancel()
                elif text and self.cfg.use_cleanup:
                    started = time.perf_counter()
                    try:
                        text = self.cleanup.normalize(text, self.cfg.cleanup_tone,
                                                  structure=self.cfg.cleanup_structure, context=self.cfg.cleanup_context)
                    except Exception as e:
                        print(f"[yapper] cleanup failed; using raw transcript: {e}", flush=True)
                    cleanup_seconds = time.perf_counter() - started
                    cleanup_wait = cleanup_seconds
                if text:
                    text = correct_spelling(text, self.cfg.spelling)
                    text = correct_words(text, self.cfg.corrections)
                    self.sig_paste.emit(text.rstrip() + " " if self.cfg.trailing_space else text,
                                        target_window, session, audio.size / self.cfg.sample_rate)
                if released_at is not None:
                    elapsed = time.perf_counter() - released_at
                    metrics = {"audio_s": round(audio.size / self.cfg.sample_rate, 2),
                               "after_release_s": round(elapsed, 2),
                               "asr_s": round(live_stream.asr_seconds, 2) if live_stream else None,
                               "asr_audio_s": round(live_stream.decoded_audio_seconds, 2) if live_stream else None,
                               "vad_silence_s": round(live_stream.vad_silence_seconds, 2) if live_stream and live_stream.vad_silence_seconds is not None else None,
                               "cleanup_s": round(cleanup_seconds, 2),
                               "cleanup_wait_s": round(cleanup_wait, 2),
                               "segments": live_stream.segments if live_stream else None}
                    self.sig_timing.emit(metrics)
                    stream_info = (f", segments={live_stream.segments}, ASR audio={live_stream.decoded_audio_seconds:.2f}s, ASR={live_stream.asr_seconds:.2f}s, "
                                   f"cleanup={cleanup_seconds:.2f}s, cleanup wait={cleanup_wait:.2f}s, ASR wait={live_stream.wait_seconds:.2f}s"
                                   + (f", VAD silence={live_stream.vad_silence_seconds:.2f}s" if live_stream.vad_silence_seconds is not None else ", VAD silence=unavailable")
                                   + (", cleanup bypassed" if normalizer is not None and normalizer.bypassed else "")) \
                                  if live_stream is not None else ""
                    print(f"[yapper] dictation {audio.size / self.cfg.sample_rate:.1f}s audio, "
                          f"{elapsed:.2f}s after release{stream_info}", flush=True)
                if session == self._session and not text:
                    self.sig_state.emit("idle")
            except Exception as e:
                if normalizer is not None:
                    normalizer.cancel()
                self.last_error = str(e)
                print(f"[yapper] transcription error: {e}")
                if session == self._session:
                    self.sig_state.emit("error")

    def prewarm_cleanup(self) -> None:
        if not self.cfg.use_cleanup:
            return
        def _run():
            try:
                self.cleanup.prepare()
                print("[yapper] cleanup model ready", flush=True)
                self.sig_cleanup_ready.emit(True, "")
            except Exception as e:
                print(f"[yapper] cleanup unavailable: {e}", flush=True)
                self.sig_cleanup_ready.emit(False, str(e))
        threading.Thread(target=_run, daemon=True).start()

    def _do_paste(self, text: str, target, session: int, seconds: float) -> None:
        target_window, target_control, click_time = target

        def focus_unchanged():
            current = focused_control()
            return self._last_click <= click_time and (not target_control or not current or current == target_control)

        clip = QGuiApplication.clipboard()
        self._clipboard_generation += 1
        clipboard_generation = self._clipboard_generation
        previous = QMimeData()
        current = clip.mimeData()
        if current is not None:
            for fmt in current.formats():
                previous.setData(fmt, current.data(fmt))
        clip.setText(text)
        pasted = False
        reason = ""
        if not self.cfg.auto_paste:
            reason = "Auto paste is disabled"
        elif target_window is None and sys.platform != "win32":
            # Non-Windows platforms have no HWND check; keep their existing paste behavior.
            pasted = send_ctrl_v(hotkey=self.cfg.hotkey)
        elif target_window is None:
            reason = "No target window was selected"
        elif foreground_window() != target_window or not focus_unchanged():
            reason = "Focus changed while Yapper was processing"
        else:
            try:
                pasted = send_ctrl_v(target_window, hotkey=self.cfg.hotkey, focus_check=focus_unchanged)
                if not pasted:
                    reason = "Focus changed before insertion"
            except Exception as exc:
                reason = f"Paste failed: {exc}"
        self.sig_transcript.emit(text.strip(), pasted, reason, seconds)
        if pasted:
            # Ctrl+V needs our text on the clipboard briefly. Restore the user's
            # previous clipboard after the target has consumed the paste event.
            def restore_clipboard():
                if self._clipboard_generation == clipboard_generation and clip.text() == text:
                    clip.setMimeData(previous)
            QTimer.singleShot(600, restore_clipboard)
        if session == self._session:
            self.sig_state.emit("done" if pasted else "copied")
