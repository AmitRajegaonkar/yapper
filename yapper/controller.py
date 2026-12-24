"""Push-to-talk pipeline: hotkey -> record -> transcribe (worker) -> paste.

Decode completed clips in order while allowing the next recording to start.
"""
from __future__ import annotations

import threading
import time
import sys
import re
from queue import SimpleQueue

import numpy as np
from PySide6.QtCore import QObject, QMimeData, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from .paste import foreground_window, focused_control, send_ctrl_v, send_enter, selected_text, send_format_key
from .cleanup import Cleanup, StreamingCleanup
from .recorder import Recorder


class Controller(QObject):
    sig_state = Signal(str)     # loading/idle/listening/processing/done/error
    sig_paste = Signal(str, object, int, float, bool)
    sig_edit = Signal(str, object, int)
    sig_edit_result = Signal(str, str, object, int, str)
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
        self._offline_inference_lock = threading.Lock()
        self.sig_paste.connect(self._do_paste)
        self.sig_edit.connect(self._edit_selection)
        self.sig_edit_result.connect(self._replace_selection)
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
                if self.cfg.model == "cohere-nano":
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

    def _finalize(self, session: int, extended: bool = False) -> None:
        with self._mic_lock:
            if session != self._session or not self.recorder.recording:
                return
            if not extended and self.cfg.postroll_s > 0 and self.recorder.tail_active():
                threading.Timer(0.2, self._finalize, args=(session, True)).start()
                return
            audio = self.recorder.stop()
            live_stream, self._live_stream = self._live_stream, None
            target = (self._target_window, self._target_control, self._target_click_time)
            released_at = self._released_at
            if live_stream is not None:
                live_stream.finish()
        too_short = audio.size < self.cfg.min_seconds * self.cfg.sample_rate
        threshold = min(self.cfg.silence_peak, 0.0005) if live_stream is not None else self.cfg.silence_peak
        silent = audio.size == 0 or float(np.abs(audio).max()) < threshold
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

    def transcribe_audio(self, audio, *, wait: bool = True) -> str:
        """Reuse the loaded engine and serialize completed-recording inference."""
        if not self._offline_inference_lock.acquire(blocking=wait):
            raise BlockingIOError("Transcription engine is busy")
        try:
            return self.asr.transcribe(audio)
        finally:
            self._offline_inference_lock.release()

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
                        text = self.transcribe_audio(audio)
                else:
                    text = self.transcribe_audio(audio)
                send_requested = False
                if self.cfg.voice_send_enabled:
                    from .voice_commands import split_send_command, selected_command
                    edit = selected_command(text)
                    if edit:
                        if normalizer is not None:
                            normalizer.cancel()
                        self.sig_edit.emit(edit, target_window, session)
                        continue
                    text, send_requested = split_send_command(text)
                    if send_requested:
                        if normalizer is not None:
                            normalizer.cancel()
                        self.sig_paste.emit("", target_window, session, 0.0, True)
                        continue
                from .asr import correct_words, correct_spelling, latin_transcript
                text = correct_spelling(text, self.cfg.spelling)
                raw_text = text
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
                # Personal vocabulary is authoritative. If cleanup loses an
                # explicitly saved term, preserve the recognized transcript.
                for term in {*self.cfg.vocabulary, *self.cfg.spelling.values()}:
                    if not term.strip():
                        continue
                    pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
                    if len(re.findall(pattern, raw_text, re.I)) > len(re.findall(pattern, text, re.I)):
                        text = raw_text
                        break
                if self.cfg.developer_mode:
                    from .developer import DEFAULT_TERMS, finalize
                    pack = DEFAULT_TERMS if self.cfg.developer_terms is None else self.cfg.developer_terms
                    text = finalize(raw_text, text, pack, self.cfg.developer_workspace)
                if text:
                    text = correct_spelling(text, self.cfg.spelling)
                    text = correct_words(text, self.cfg.corrections)
                    text = latin_transcript(text)
                if text:
                    self.sig_paste.emit(text.rstrip() + " " if self.cfg.trailing_space else text,
                                        target_window, session, audio.size / self.cfg.sample_rate, False)
                if released_at is not None:
                    elapsed = time.perf_counter() - released_at
                    metrics = {"audio_s": round(audio.size / self.cfg.sample_rate, 2),
                               "after_release_s": round(elapsed, 2),
                               "asr_s": round(live_stream.asr_seconds, 2) if live_stream else None,
                               "asr_audio_s": round(live_stream.decoded_audio_seconds, 2) if live_stream else None,
                               "vad_silence_s": round(live_stream.vad_silence_seconds, 2) if live_stream and live_stream.vad_silence_seconds is not None else None,
                               "vad_removed_s": round(live_stream.vad_removed_seconds, 2) if live_stream and live_stream.vad_removed_seconds is not None else None,
                               "cleanup_s": round(cleanup_seconds, 2),
                               "cleanup_wait_s": round(cleanup_wait, 2),
                               "cleanup_reused_words": normalizer.reused_words if normalizer is not None else 0,
                               "segments": live_stream.segments if live_stream else None}
                    self.sig_timing.emit(metrics)
                    stream_info = (f", segments={live_stream.segments}, ASR audio={live_stream.decoded_audio_seconds:.2f}s, ASR={live_stream.asr_seconds:.2f}s, "
                                   f"cleanup={cleanup_seconds:.2f}s, cleanup wait={cleanup_wait:.2f}s, ASR wait={live_stream.wait_seconds:.2f}s"
                                   + (f", VAD silence={live_stream.vad_silence_seconds:.2f}s" if live_stream.vad_silence_seconds is not None else ", VAD silence=unavailable")
                                   + (", cleanup bypassed" if normalizer is not None and normalizer.bypassed else "")) \
                                  if live_stream is not None else ""
                    if normalizer is not None and normalizer.reused_words:
                        stream_info += f", cleanup reused={normalizer.reused_words} words"
                    if live_stream is not None and live_stream.vad_removed_seconds is not None:
                        stream_info += f", VAD removed={live_stream.vad_removed_seconds:.2f}s"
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
                # Warm actual decoding as well as loading the server, so the
                # first real dictation does not pay all of the initialization cost.
                self.cleanup.apply("I am ready.", self.cfg.cleanup_tone,
                                   structure=self.cfg.cleanup_structure, context=self.cfg.cleanup_context)
                if self.cfg.cleanup_structure == "lists":
                    from .list_format import _english_parser
                    try:
                        _english_parser()
                    except (ImportError, OSError) as error:
                        print(f"[yapper] list parser unavailable: {error}", flush=True)
                print("[yapper] cleanup model ready", flush=True)
                self.sig_cleanup_ready.emit(True, "")
            except Exception as e:
                print(f"[yapper] cleanup unavailable: {e}", flush=True)
                self.sig_cleanup_ready.emit(False, str(e))
        threading.Thread(target=_run, daemon=True).start()

    def _selection_target_valid(self, target, session):
        window, control, click_time = target
        return (session == self._session and not self.recorder.recording and
                self.cfg.voice_send_enabled and self.cfg.auto_paste and bool(window and control) and
                foreground_window() == window and focused_control() == control and self._last_click <= click_time)

    def _edit_selection(self, command, target, session):
        if session != self._session:
            return
        if not self._selection_target_valid(target, session):
            self.last_error = "The selected text target changed"
            self.sig_state.emit("error")
            return
        original = selected_text()
        if not original:
            self.last_error = "Select text in an editor that exposes its selection, then try again"
            self.sig_state.emit("error")
            return
        native_keys = {"bold": "b", "italic": "i", "underline": "u"}
        if command in native_keys:
            try:
                if send_format_key(native_keys[command], target[0], lambda: self._selection_target_valid(target, session) and selected_text() == original):
                    self.sig_state.emit("done")
                    return
            except Exception as exc:
                self.last_error = f"Formatting failed: {exc}"
            else:
                self.last_error = "Selection changed before formatting"
            self.sig_state.emit("error")
            return

        def transform():
            from .voice_commands import transform_selection
            try:
                if command in ("grammar", "bullets") and not self.cfg.use_cleanup:
                    raise ValueError("Enable English cleanup to use this command")
                result = transform_selection(command, original, self.cleanup)
                self.sig_edit_result.emit(original, result, target, session, "")
            except Exception as exc:
                self.sig_edit_result.emit(original, "", target, session, str(exc))

        threading.Thread(target=transform, daemon=True).start()

    def _replace_selection(self, original, result, target, session, error):
        if session != self._session:
            return
        def same_selection():
            return self._selection_target_valid(target, session) and selected_text() == original

        if error or not same_selection():
            self.last_error = error or "Selection changed while Yapper was editing"
            self.sig_state.emit("error")
            return
        if not result or result == original:
            self.sig_state.emit("done")
            return
        clip = QGuiApplication.clipboard()
        previous = QMimeData()
        current = clip.mimeData()
        if current is not None:
            for fmt in current.formats():
                previous.setData(fmt, current.data(fmt))
        self._clipboard_generation += 1
        generation = self._clipboard_generation
        clip.setText(result)
        try:
            pasted = send_ctrl_v(target[0], hotkey=self.cfg.hotkey, focus_check=same_selection)
        except Exception as exc:
            self.last_error = f"Edit failed: {exc}"
            pasted = False
        def restore():
            if self._clipboard_generation == generation and clip.text() == result:
                clip.setMimeData(previous)
        if pasted:
            QTimer.singleShot(600, restore)
            self.sig_state.emit("done")
        else:
            restore()
            self.last_error = "Selection changed before replacement"
            self.sig_state.emit("error")

    def _do_paste(self, text: str, target, session: int, seconds: float, send_requested: bool = False) -> None:
        target_window, target_control, click_time = target

        def focus_unchanged():
            current = focused_control()
            return self._last_click <= click_time and (not target_control or not current or current == target_control)

        def send_command():
            if session != self._session:
                return
            try:
                if self.cfg.voice_send_enabled and self.cfg.auto_paste and target_control and focused_control() == target_control and send_enter(target_window, focus_unchanged):
                    self.sig_state.emit("done")
                    return
                self.last_error = "Send skipped because the target changed or could not be verified"
            except Exception as exc:
                self.last_error = f"Send failed: {exc}"
            self.sig_state.emit("error")

        if send_requested:
            send_command()
            return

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
