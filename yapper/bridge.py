"""Line-delimited JSON bridge for the Electron desktop interface.

Only lines prefixed with YAPPER_EVENT: are protocol messages; native runtimes may
write ordinary diagnostics to stdout/stderr. Commands arrive on stdin.
"""
from __future__ import annotations

import json
import sys
import threading

from PySide6.QtCore import QObject, Signal, Qt, QTimer
from PySide6.QtWidgets import QApplication

from . import asr
from .config import Config, validate_local_model
from .cleanup import STYLINGS, STRUCTURES, CONTEXTS
from .controller import Controller
from .developer import DEFAULT_TERMS, normalize_pack
from .local_api import LocalSpeechAPI, HOST as API_HOST, PORT as API_PORT
from .hotkey import HotkeyListener, resolve_key, shortcuts_from_config, validate_shortcuts

_EMIT_LOCK = threading.Lock()


def emit(kind: str, **fields) -> None:
    with _EMIT_LOCK:
        print("YAPPER_EVENT:" + json.dumps({"type": kind, **fields}, ensure_ascii=False), flush=True)


class Commands(QObject):
    received = Signal(dict)


def main() -> None:
    from .download import set_progress_reporter
    set_progress_reporter(lambda **fields: emit("download_progress", **fields))
    cfg = Config.load()
    if cfg.benchmark_pending:
        from .benchmark import configure
        try:
            configure(cfg, lambda message: emit("benchmark_progress", message=message))
        except Exception as exc:
            print(f"[yapper] benchmark unavailable: {exc}", flush=True)
            cfg.benchmark_pending = False
            cfg.save("benchmark_pending")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    controller = Controller(cfg, asr.build(cfg))
    hotkey = HotkeyListener(cfg.hotkey, controller.on_hotkey_start, controller.on_hotkey_stop,
                            controller.cancel_recording, bindings=shortcuts_from_config(cfg))
    commands = Commands()
    state = "loading"
    local_api = LocalSpeechAPI(controller, lambda: state)

    def report_api(error=""):
        emit("local_api", enabled=cfg.api_enabled, running=local_api.server is not None,
             url=f"http://{API_HOST}:{API_PORT}", token=cfg.api_token if cfg.api_enabled else "", error=error)

    def shutdown() -> None:
        local_api.stop()
        hotkey.stop()
        controller.recorder.close()
        controller.cleanup.close()
        app.quit()

    def on_ready(ok: bool) -> None:
        nonlocal state
        state = "idle" if ok else "error"
        if ok:
            hotkey.start()
        emit("ready", ok=ok, model=cfg.model, model_path=cfg.local_model_path, device=controller.asr.device if ok else None,
             device_setting=cfg.device, hotkey=cfg.hotkey, handsfree_hotkey=cfg.handsfree_hotkey, shortcuts=shortcuts_from_config(cfg), postroll=cfg.postroll_s,
             cleanup=cfg.use_cleanup, cleanup_available=cfg.cleanup_available, cleanup_device=cfg.cleanup_device, tone=cfg.cleanup_tone,
             structure=cfg.cleanup_structure, context=cfg.cleanup_context,
             vocabulary=cfg.vocabulary, corrections=cfg.corrections, spelling=cfg.spelling,
             developer_mode=cfg.developer_mode, developer_workspace=cfg.developer_workspace,
             developer_terms=DEFAULT_TERMS if cfg.developer_terms is None else cfg.developer_terms,
             voice_send_enabled=cfg.voice_send_enabled,
             error=controller.last_error if not ok else "")
        report_api()

    def update_meter() -> None:
        levels = controller.recorder.meter_levels()
        if levels is not None:
            emit("meter", levels=levels)

    meter = QTimer(app)
    meter.timeout.connect(update_meter)

    def on_state(new_state: str) -> None:
        nonlocal state
        state = new_state
        if new_state == "listening":
            meter.start(50)
        else:
            meter.stop()
        emit("state", state=new_state, error=controller.last_error if new_state == "error" else "")

    controller.sig_ready.connect(on_ready)
    controller.sig_cleanup_ready.connect(lambda ok, message: emit("cleanup_status", ok=ok, error=message, backend=controller.cleanup.backend if ok else ""))
    controller.sig_timing.connect(lambda metrics: emit("timing", **metrics))
    controller.sig_transcript.connect(lambda text, pasted, reason, seconds: emit(
        "transcript", text=text, pasted=pasted, reason=reason, seconds=seconds))
    controller.sig_state.connect(on_state)

    def handle(command: dict) -> None:
        name = command.get("command")
        try:
            if name == "microphones":
                emit("microphones", devices=controller.recorder.input_devices(), selected=cfg.input_device)
            elif name == "paste_last":
                from .paste import send_ctrl_v
                QTimer.singleShot(80, lambda: send_ctrl_v(hotkey=cfg.hotkey))
            elif name == "microphone":
                selection = command.get("device")
                if selection is not None and not isinstance(selection, dict):
                    raise ValueError("invalid microphone")
                if not controller.switch_microphone(selection):
                    raise RuntimeError("microphone could not be opened")
                cfg.input_device = selection
                cfg.save("input_device")
                emit("microphone", selected=selection)
            elif name == "cleanup":
                if not cfg.cleanup_available:
                    raise ValueError("Cleanup is available for English dictation only")
                enabled = command.get("enabled")
                if not isinstance(enabled, bool):
                    raise ValueError("enabled must be true or false")
                cfg.cleanup_enabled = enabled
                cfg.save("cleanup_enabled")
                if enabled:
                    emit("cleanup_status", ok=None, error="")
                    controller.prewarm_cleanup()
                else:
                    threading.Thread(target=controller.cleanup.close, daemon=True).start()
                    emit("cleanup_status", ok=False, error="")
                emit("cleanup", enabled=enabled)
            elif name == "tone":
                tone = command.get("tone")
                structure = command.get("structure", cfg.cleanup_structure)
                context = "general"
                if tone not in STYLINGS or structure not in STRUCTURES or context not in CONTEXTS:
                    raise ValueError("Invalid writing style settings")
                cfg.cleanup_tone = tone
                cfg.cleanup_structure = structure
                cfg.cleanup_context = context
                cfg.save("cleanup_tone", "cleanup_structure", "cleanup_context")
                emit("tone", tone=tone, structure=structure, context=context)
            elif name == "cleanup_device":
                requested = command.get("mode")
                if requested not in ("cpu", "gpu"):
                    raise ValueError("cleanup device must be CPU or GPU")
                if state not in ("idle", "done", "copied", "error") or controller.recorder.recording:
                    raise RuntimeError("finish the current dictation before switching devices")
                if cfg.cleanup_device != requested:
                    cfg.cleanup_device = requested
                    cfg.save("cleanup_device")
                    emit("cleanup_device_changing", mode=requested)
                    shutdown()
            elif name == "device":
                requested = command.get("mode")
                if requested not in ("cpu", "gpu"):
                    raise ValueError("device must be CPU or GPU")
                if state not in ("idle", "done", "copied", "error") or controller.recorder.recording:
                    raise RuntimeError("finish the current dictation before switching devices")
                if cfg.device == requested:
                    emit("device_setting", mode=requested)
                    return
                cfg.device = requested
                cfg.save("device")
                emit("device_changing", mode=requested)
                shutdown()
            elif name == "model":
                chosen = command.get("model")
                model_path = validate_local_model(chosen, command.get("path"))
                if state not in ("idle", "done", "copied", "error") or controller.recorder.recording:
                    raise RuntimeError("finish the current dictation before switching models")
                if cfg.model == chosen and cfg.local_model_path == model_path:
                    emit("model", model=chosen, model_path=model_path)
                    return
                cfg.model = chosen
                cfg.local_model_path = model_path
                cfg.save("model", "local_model_path")
                emit("model_changing", model=chosen, model_path=model_path)
                shutdown()
            elif name == "language":
                language = command.get("language")
                if language not in ("english", "hinglish"):
                    raise ValueError("choose English or Hinglish")
                if state not in ("idle", "done", "copied", "error") or controller.recorder.recording:
                    raise RuntimeError("finish the current dictation before changing language")
                chosen = "cohere-nano" if language == "english" else "tiny"
                if cfg.model == chosen and cfg.precision == "int8":
                    emit("language", language=language)
                    return
                cfg.model = chosen
                cfg.precision = "int8"
                cfg.local_model_path = None
                cfg.save("model", "precision", "local_model_path")
                emit("language_changing", language=language, model=chosen)
                shutdown()
            elif name == "postroll":
                seconds = command.get("seconds")
                if seconds not in (0, 0.2, 0.4):
                    raise ValueError("invalid release tail")
                cfg.postroll_s = float(seconds)
                cfg.save("postroll_s")
                emit("postroll", seconds=cfg.postroll_s)
            elif name == "cleanup_preview":
                if not cfg.cleanup_available:
                    raise ValueError("Cleanup is available for English dictation only")
                sample = command.get("text")
                chosen_tone = command.get("tone", cfg.cleanup_tone)
                structure = command.get("structure", cfg.cleanup_structure)
                context = "general"
                if not isinstance(sample, str) or not sample.strip() or len(sample) > 400:
                    raise ValueError("preview text must be 1 to 400 characters")
                if chosen_tone not in STYLINGS or structure not in STRUCTURES or context not in CONTEXTS:
                    raise ValueError("Invalid preview settings")
                if state in ("listening", "processing"):
                    raise RuntimeError("finish the current dictation before previewing cleanup")
                def preview():
                    try:
                        result = controller.cleanup.apply(sample, chosen_tone, structure=structure, context=context)
                        emit("cleanup_preview", text=result, tone=chosen_tone, structure=structure, context=context)
                    except Exception as exc:
                        emit("command_error", command="cleanup_preview", message=str(exc))
                    finally:
                        if not cfg.use_cleanup:
                            controller.cleanup.close()
                threading.Thread(target=preview, daemon=True).start()
            elif name == "local_api":
                enabled = command.get("enabled")
                if not isinstance(enabled, bool):
                    raise ValueError("Choose whether the local API is enabled")
                cfg.api_enabled = enabled
                try:
                    if enabled:
                        local_api.start()
                    else:
                        local_api.stop()
                    cfg.save("api_enabled")
                    report_api()
                except OSError as exc:
                    cfg.api_enabled = False
                    cfg.save("api_enabled")
                    report_api(f"Could not start local API: {exc}")
            elif name == "voice_send":
                enabled = command.get("enabled")
                if not isinstance(enabled, bool):
                    raise ValueError("Choose whether spoken Send is enabled")
                cfg.voice_send_enabled = enabled
                cfg.save("voice_send_enabled")
                emit("voice_send", enabled=enabled)
            elif name == "developer":
                from pathlib import Path
                enabled = command.get("enabled")
                workspace = command.get("workspace")
                terms = normalize_pack(command.get("terms"))
                if not isinstance(enabled, bool) or (workspace is not None and (not isinstance(workspace, str) or (workspace != cfg.developer_workspace and not Path(workspace).is_dir()))):
                    raise ValueError("Choose an existing workspace folder")
                cfg.developer_mode = enabled
                cfg.developer_workspace = str(Path(workspace).resolve()) if workspace else None
                cfg.developer_terms = terms
                cfg.save("developer_mode", "developer_workspace", "developer_terms")
                emit("developer", enabled=enabled, workspace=cfg.developer_workspace, terms=terms)
            elif name == "vocabulary":
                terms = command.get("terms")
                if not isinstance(terms, list) or len(terms) > 20 or any(
                    not isinstance(term, str) or len(term) > 60 for term in terms
                ):
                    raise ValueError("enter up to 20 terms, each at most 60 characters")
                cfg.vocabulary = list(dict.fromkeys(term.strip() for term in terms if term.strip()))
                cfg.save("vocabulary")
                emit("vocabulary", terms=cfg.vocabulary)
            elif name == "learn_spelling":
                old, new = command.get("from"), command.get("to")
                if not all(isinstance(value, str) and 0 < len(value.strip()) <= 60 for value in (old, new)):
                    raise ValueError("Invalid spelling correction")
                old, new = old.strip().lower(), new.strip()
                if old in cfg.spelling and cfg.spelling[old] != new:
                    raise ValueError("This phrase already has a dictionary correction. Edit it in Dictionary.")
                if old not in cfg.spelling and len(cfg.spelling) >= 100:
                    raise ValueError("Dictionary correction limit reached")
                cfg.spelling = {**cfg.spelling, old: new}
                cfg.save("spelling")
                emit("spelling", rules=cfg.spelling)
            elif name == "spelling":
                rules = command.get("rules")
                if not isinstance(rules, dict) or len(rules) > 100 or any(
                    not isinstance(key, str) or not isinstance(value, str) or
                    not key.strip() or not value.strip() or len(key) > 60 or len(value) > 60
                    for key, value in rules.items()
                ):
                    raise ValueError("invalid spelling rules")
                cfg.spelling = {key.strip().lower(): value.strip() for key, value in rules.items()}
                cfg.save("spelling")
                emit("spelling", rules=cfg.spelling)
            elif name == "corrections":
                rules = command.get("rules")
                if not isinstance(rules, dict) or len(rules) > 100 or any(
                    not isinstance(key, str) or not isinstance(value, str) or
                    not key.strip() or not value.strip() or len(key) > 80 or len(value) > 4000
                    for key, value in rules.items()
                ):
                    raise ValueError("invalid dictionary rules")
                cfg.corrections = {key.strip().lower(): value.strip() for key, value in rules.items()}
                cfg.save("corrections")
                emit("corrections", rules=cfg.corrections)
            elif name == "shortcuts":
                if controller.recorder.recording:
                    raise RuntimeError("Finish your dictation before changing shortcuts")
                bindings = validate_shortcuts(command.get("bindings"))
                hotkey.change_bindings(bindings)
                cfg.shortcuts = bindings
                # Keep the legacy label and paste helper compatible with older entry points.
                cfg.hotkey = bindings["hold"][0] if bindings["hold"] else "ctrl_l"
                cfg.handsfree_hotkey = bindings["toggle"][0] if bindings["toggle"] else "none"
                cfg.save("shortcuts", "hotkey", "handsfree_hotkey")
                emit("shortcuts", bindings=bindings, key=cfg.hotkey)
            elif name == "shortcut_capture":
                paused = bool(command.get("active"))
                if paused and controller.recorder.recording:
                    raise RuntimeError("Finish dictation before editing shortcuts")
                hotkey.set_paused(paused)
                emit("shortcut_capture", active=paused)
            elif name == "hotkey":
                if controller.recorder.recording:
                    raise RuntimeError("Finish your dictation before changing shortcuts")
                key = command.get("key")
                if not isinstance(key, str):
                    raise ValueError("invalid shortcut")
                resolve_key(key)
                hotkey.change_key(key)
                cfg.hotkey = key
                cfg.save("hotkey")
                emit("hotkey", key=key)
            elif name == "handsfree_hotkey":
                if controller.recorder.recording:
                    raise RuntimeError("Finish your dictation before changing shortcuts")
                key = command.get("key")
                if key not in ("none", "mouse_middle", "f8", "f9", "pause", "scroll_lock"):
                    raise ValueError("Choose a supported hands-free shortcut")
                hotkey.change_handsfree(key)
                cfg.handsfree_hotkey = key
                cfg.save("handsfree_hotkey")
                emit("handsfree_hotkey", key=key)
            elif name == "quit":
                shutdown()
            else:
                raise ValueError(f"unknown command: {name}")
        except Exception as exc:
            emit("command_error", command=name, message=str(exc))

    commands.received.connect(handle, Qt.QueuedConnection)

    def read_commands() -> None:
        for line in sys.stdin:
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    commands.received.emit(value)
            except (ValueError, TypeError) as exc:
                emit("command_error", command=None, message=str(exc))
        commands.received.emit({"command": "quit"})

    threading.Thread(target=read_commands, daemon=True).start()
    emit("state", state="loading")
    if cfg.api_enabled:
        try:
            local_api.start()
        except OSError as exc:
            cfg.api_enabled = False
            cfg.save("api_enabled")
            report_api(f"Could not start local API: {exc}")
    controller.load_models()
    app.exec()


if __name__ == "__main__":
    main()
