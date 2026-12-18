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

from .paste import foreground_window, send_ctrl_v
from .cleanup import Cleanup, format_spoken_list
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
        self.cleanup = Cleanup()
        self.recorder = Recorder(config.sample_rate, input_device=config.input_device)
        self.ready = False
        self.model_ready = False
        self.last_error = ""
        self._session = 0
        self._clips = SimpleQueue()
        self._live_stream = None
        self._released_at = None
        self._target_window = None
        self._clipboard_generation = 0
        self._mic_lock = threading.RLock()
        self.sig_paste.connect(self._do_paste)
        threading.Thread(target=self._process, daemon=True).start()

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
            if self.cfg.cleanup_enabled:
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
                if self.cfg.model in ("moonshine", "local-moonshine"):
                    self._live_stream = self.asr.begin_stream(self.cleanup if self.cfg.cleanup_enabled else None)
                    self.recorder.on_block = self._live_stream.feed
                self.recorder.start()
            except Exception as e:
                self.last_error = str(e)
                if self._live_stream is not None:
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
                self._live_stream.finish()
                self._live_stream = None
        self.sig_state.emit("idle")

    def _finalize(self, session: int) -> None:
        with self._mic_lock:
            if session != self._session or not self.recorder.recording:
                return
            audio = self.recorder.stop()
            live_stream, self._live_stream = self._live_stream, None
            if live_stream is not None:
                live_stream.finish()
        too_short = audio.size < self.cfg.min_seconds * self.cfg.sample_rate
        silent = audio.size == 0 or float(np.abs(audio).max()) < self.cfg.silence_peak
        if too_short or silent:
            if session == self._session:
                self.sig_state.emit("idle")
            return
        self.sig_state.emit("processing")
        self._clips.put((audio, session, live_stream, self._released_at, self._target_window))

    def switch_microphone(self, selection: dict | None) -> bool:
        with self._mic_lock:
            if selection == self.recorder.input_device:
                return True
            previous = self.recorder.input_device
            was_ready = self.ready
            self._session += 1
            self.recorder.close()
            if self._live_stream is not None:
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
            try:
                used_live = False
                if live_stream is not None:
                    try:
                        text = live_stream.result()
                        used_live = True
                    except Exception as e:
                        print(f"[yapper] streaming failed; retrying completed clip: {e}", flush=True)
                        text = self.asr.transcribe(audio)
                else:
                    text = self.asr.transcribe(audio)
                if text and self.cfg.cleanup_enabled and not (used_live and live_stream.applied_cleanup):
                    try:
                        text = self.cleanup.apply(text, self.cfg.cleanup_tone)
                        from .asr import correct_words
                        text = correct_words(text, self.cfg.corrections)
                    except Exception as e:
                        print(f"[yapper] cleanup failed; using raw transcript: {e}", flush=True)
                if text:
                    text = format_spoken_list(text)
                    from .asr import correct_words
                    text = correct_words(text, self.cfg.spelling)
                    self.sig_paste.emit(text.rstrip() + " " if self.cfg.trailing_space else text,
                                        target_window, session, audio.size / self.cfg.sample_rate)
                if released_at is not None:
                    elapsed = time.perf_counter() - released_at
                    metrics = {"audio_s": round(audio.size / self.cfg.sample_rate, 2),
                               "after_release_s": round(elapsed, 2),
                               "asr_s": round(live_stream.asr_seconds, 2) if live_stream else None,
                               "cleanup_s": round(live_stream.cleanup_seconds, 2) if live_stream else None,
                               "segments": live_stream.segments if live_stream else None}
                    self.sig_timing.emit(metrics)
                    stream_info = (f", segments={live_stream.segments}, ASR={live_stream.asr_seconds:.2f}s, "
                                   f"cleanup={live_stream.cleanup_seconds:.2f}s, wait={live_stream.wait_seconds:.2f}s") \
                                  if live_stream is not None else ""
                    print(f"[yapper] dictation {audio.size / self.cfg.sample_rate:.1f}s audio, "
                          f"{elapsed:.2f}s after release{stream_info}", flush=True)
                if session == self._session and not text:
                    self.sig_state.emit("idle")
            except Exception as e:
                self.last_error = str(e)
                print(f"[yapper] transcription error: {e}")
                if session == self._session:
                    self.sig_state.emit("error")

    def prewarm_cleanup(self) -> None:
        def _run():
            try:
                self.cleanup.prepare()
                print("[yapper] cleanup model ready", flush=True)
                self.sig_cleanup_ready.emit(True, "")
            except Exception as e:
                print(f"[yapper] cleanup unavailable: {e}", flush=True)
                self.sig_cleanup_ready.emit(False, str(e))
        threading.Thread(target=_run, daemon=True).start()

    def _do_paste(self, text: str, target_window: int | None, session: int, seconds: float) -> None:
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
        elif foreground_window() != target_window:
            reason = "Focus changed while Yapper was processing"
        else:
            try:
                pasted = send_ctrl_v(target_window, hotkey=self.cfg.hotkey)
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
