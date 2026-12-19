"""Yapper — hold the hotkey (default Left Ctrl), speak, release; the romanized
text is pasted into the focused field. Lives in the tray with an optional mascot."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QInputDialog, QMenu, QMessageBox, QSystemTrayIcon

from yapper import asr
from yapper.config import Config
from yapper.controller import Controller
from yapper.hotkey import HotkeyListener, shortcuts_from_config
from yapper.mascot import mascot_icon

_SEEN = Path.home() / ".yapper" / ".seen"


def _key_label(spec: str) -> str:
    for k in ("ctrl", "alt", "cmd"):
        if spec.startswith(k):
            return k.capitalize()
    return spec.upper()


def main() -> None:
    cfg = Config.load()
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    app.setWindowIcon(mascot_icon())
    app.setQuitOnLastWindowClosed(False)

    mascot = None
    if cfg.mascot:
        from yapper.mascot import MascotWidget

        def _save_pos(x, y):
            cfg.pos = [x, y]; cfg.save("pos")
        mascot = MascotWidget(size=cfg.size, pos=cfg.pos, on_move=_save_pos)
        mascot.set_state("loading")
        mascot.show()

    controller = Controller(cfg, asr.build(cfg))
    hotkey = HotkeyListener(cfg.hotkey, controller.on_hotkey_start, controller.on_hotkey_stop,
                            controller.cancel_recording, bindings=shortcuts_from_config(cfg))

    tray = QSystemTrayIcon(mascot_icon(64))
    tray.setToolTip("Yapper — loading…")
    menu = QMenu()
    mic_menu = QMenu("Microphone", menu)
    mic_menu.setEnabled(False)
    act_mascot = QAction("Show mascot", checkable=True); act_mascot.setChecked(cfg.mascot)
    act_quit = QAction("Quit Yapper")
    menu.addMenu(mic_menu)
    dictionary = menu.addAction("Personal dictionary…")
    vocabulary = menu.addAction("Recognition vocabulary…")
    act_cleanup = QAction("Clean up dictation", checkable=True)
    act_cleanup.setChecked(cfg.use_cleanup)
    act_cleanup.setVisible(cfg.cleanup_available)
    menu.addAction(act_cleanup)
    menu.addAction(act_mascot); menu.addSeparator(); menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.show()

    def edit_dictionary():
        lines = "\n".join(f"{key} = {value}" for key, value in cfg.corrections.items())
        while True:
            lines, accepted = QInputDialog.getMultiLineText(
                None, "Yapper — Personal dictionary",
                "Enter one correction per line (what Yapper types = what you want).\n"
                "For example, wisper flow = Wispr Flow\n"
                "Matches whole words and phrases, ignoring case.", lines)
            if not accepted:
                return
            rules = {}
            for number, line in enumerate(lines.splitlines(), 1):
                if not line.strip():
                    continue
                key, _, value = line.partition("=")
                key = key.strip().lower()
                if not key or not value.strip() or key in rules:
                    QMessageBox.warning(None, "Personal dictionary",
                                        f"Line {number} needs a unique phrase and a replacement separated by =.")
                    break
                rules[key] = value.strip()
            else:
                cfg.corrections = rules
                try:
                    cfg.save("corrections")
                except OSError as e:
                    QMessageBox.warning(None, "Yapper", f"Changes apply only until you quit. {e}")
                return

    dictionary.triggered.connect(edit_dictionary)

    def edit_vocabulary():
        lines = "\n".join(cfg.vocabulary)
        while True:
            lines, accepted = QInputDialog.getMultiLineText(
                None, "Yapper — Recognition vocabulary",
                "Enter names and technical terms you say, one per line.\n"
                "For example, C++ or GGUF. Whisper uses these during recognition.\n"
                "Keep the list short and focused.", lines)
            if not accepted:
                return
            terms = list(dict.fromkeys(line.strip() for line in lines.splitlines() if line.strip()))
            if len(terms) > 20:
                QMessageBox.warning(None, "Recognition vocabulary", "Use at most 20 terms.")
                continue
            cfg.vocabulary = terms
            try:
                cfg.save("vocabulary")
            except OSError as e:
                QMessageBox.warning(None, "Yapper", f"Changes apply only until you quit. {e}")
            return

    vocabulary.triggered.connect(edit_vocabulary)

    def toggle_cleanup(on: bool):
        cfg.cleanup_enabled = on
        cfg.save("cleanup_enabled")
        if on:
            controller.prewarm_cleanup()
        else:
            threading.Thread(target=controller.cleanup.close, daemon=True).start()

    act_cleanup.toggled.connect(toggle_cleanup)

    def populate_microphones():
        mic_menu.clear()

        def add_choice(label, choice):
            action = mic_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(choice == controller.recorder.input_device)
            action.triggered.connect(lambda checked=False, selected=choice: choose_microphone(selected))

        add_choice("System default", None)
        mic_menu.addSeparator()
        try:
            devices = controller.recorder.input_devices()
        except Exception as e:
            item = mic_menu.addAction(f"Could not list microphones: {e}")
            item.setEnabled(False)
            return
        if not devices:
            item = mic_menu.addAction("No input devices found")
            item.setEnabled(False)
        for device in devices:
            choice = {"name": device["name"], "hostapi": device["hostapi"]}
            add_choice(device.get("label", device["name"]), choice)

    def choose_microphone(choice):
        if controller.switch_microphone(choice):
            cfg.input_device = choice
            cfg.save("input_device")
            label = "System default" if choice is None else choice["name"]
            tray.showMessage("Yapper", f"Microphone: {label}", mascot_icon(64), 2000)
        else:
            tray.showMessage("Yapper", "Could not switch microphone. See console for details.",
                             mascot_icon(64), 3000)

    mic_menu.aboutToShow.connect(populate_microphones)

    def toggle_mascot(on: bool):
        nonlocal mascot
        cfg.mascot = on; cfg.save("mascot")
        if on:
            if mascot is None:
                from yapper.mascot import MascotWidget
                mascot = MascotWidget(size=cfg.size, pos=cfg.pos,
                                      on_move=lambda x, y: (setattr(cfg, "pos", [x, y]), cfg.save("pos")))
                mascot.set_state("idle" if controller.ready else "loading")
            mascot.show()
        elif mascot is not None:
            mascot.hide()
            tray.showMessage("Yapper", "Mascot hidden — still running in the tray.", mascot_icon(64), 1500)
    act_mascot.toggled.connect(toggle_mascot)

    def quit_app():
        hotkey.stop(); controller.recorder.close(); controller.cleanup.close(); tray.hide(); app.quit()
    act_quit.triggered.connect(quit_app)

    done_timer = QTimer(app)
    done_timer.setSingleShot(True)
    done_timer.timeout.connect(lambda: on_state("idle"))

    def on_state(state: str):
        done_timer.stop()
        if mascot is not None:
            mascot.set_state(state)
        if state in ("done", "copied"):
            done_timer.start(cfg.done_hold_ms)
    controller.sig_state.connect(on_state)

    def on_ready(ok: bool):
        mic_menu.setEnabled(controller.model_ready)
        if not ok:
            if mascot is not None:
                mascot.set_state("error")
            tray.setToolTip("Yapper — startup failed (see console).")
            print("[yapper] startup failed - see the message above.", flush=True)
            return
        controller.ready = True
        on_state("idle")
        tray.setToolTip(f"Yapper — {controller.asr.source} on {controller.asr.device}. Hold {cfg.hotkey} to talk.")
        hotkey.start()
        if mascot is not None and not _SEEN.exists():
            mascot.show_ready(f"Press {_key_label(cfg.hotkey)} to yap")
            try:
                _SEEN.parent.mkdir(parents=True, exist_ok=True); _SEEN.write_text("1", "utf-8")
            except Exception:
                pass
        print(f"[yapper] ready | model={controller.asr.source} | device={controller.asr.device} | hold {cfg.hotkey} to talk", flush=True)
    controller.sig_ready.connect(on_ready)

    controller.load_models()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
