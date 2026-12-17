"""Global push-to-talk hotkey (pynput): on_start on key-down, on_stop on release."""
from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable

from pynput import keyboard

# config string -> pynput Key
_KEYMAP = {
    "ctrl_r": keyboard.Key.ctrl_r,
    "ctrl_l": keyboard.Key.ctrl_l,
    "alt_r": keyboard.Key.alt_r,
    "alt_l": keyboard.Key.alt_l,
    "cmd_r": keyboard.Key.cmd_r,
    "cmd": keyboard.Key.cmd,
    "f9": keyboard.Key.f9,
    "f8": keyboard.Key.f8,
    "pause": keyboard.Key.pause,
    "scroll_lock": keyboard.Key.scroll_lock,
}
_MODIFIER_KEYS = {getattr(keyboard.Key, name) for name in (
    "ctrl", "ctrl_l", "ctrl_r", "alt", "alt_l", "alt_r", "alt_gr",
    "cmd", "cmd_l", "cmd_r", "shift", "shift_l", "shift_r",
) if hasattr(keyboard.Key, name)}
_WINDOWS_MODIFIERS = {
    "ctrl_l": 0xA2, "ctrl_r": 0xA3,
    "alt_l": 0xA4, "alt_r": 0xA5,
    "cmd": 0x5B, "cmd_r": 0x5C,
    "shift_l": 0xA0, "shift_r": 0xA1,
}


def resolve_key(spec: str):
    if spec in _KEYMAP:
        return _KEYMAP[spec]
    if len(spec) == 1:                       # a single character key, e.g. "`"
        return keyboard.KeyCode.from_char(spec)
    raise ValueError(f"unknown hotkey {spec!r}; options: {', '.join(_KEYMAP)} or a single char")


class HotkeyListener:
    def __init__(self, key_spec: str, on_start: Callable[[], None], on_stop: Callable[[], None],
                 on_cancel: Callable[[], None] | None = None):
        self._spec = key_spec
        self._key = resolve_key(key_spec)
        self._on_start = on_start
        self._on_stop = on_stop
        self._on_cancel = on_cancel or on_stop
        self._down = False
        self._active = False
        self._pressed = set()
        self._generation = 0
        self._lock = threading.RLock()
        self._listener: keyboard.Listener | None = None

    def _match(self, key) -> bool:
        return key == self._key

    def _only_selected_key(self) -> bool:
        if any(key != self._key for key in self._pressed):
            return False
        if sys.platform == "win32":
            for name, vk in _WINDOWS_MODIFIERS.items():
                if name != self._spec and ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000:
                    return False
        return True

    def _press(self, key):
        with self._lock:
            self._pressed.add(key)
            if self._active and not self._match(key):
                self._active = False
                self._on_cancel()
                return
            if not self._match(key) or self._down:
                return
            self._down = True
            self._generation += 1
            generation = self._generation
            if self._key in _MODIFIER_KEYS:
                # Windows sends a synthetic Left Ctrl before Right Alt (AltGr).
                # Wait briefly so the complete modifier chord is visible.
                timer = threading.Timer(0.05, self._start_modifier, args=(generation,))
                timer.daemon = True
                timer.start()
                return
            if not self._only_selected_key():
                return
            self._active = True
            self._on_start()

    def _start_modifier(self, generation: int) -> None:
        with self._lock:
            if generation != self._generation or not self._down or self._active:
                return
            if not self._only_selected_key():
                return
            self._active = True
            self._on_start()

    def _release(self, key):
        with self._lock:
            self._pressed.discard(key)
            if not self._match(key) or not self._down:
                return
            self._down = False
            self._generation += 1
            active = self._active
            self._active = False
            if active:
                self._on_stop()

    def start(self) -> None:
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release)
        self._listener.start()

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            self._down = False
            self._active = False
            self._pressed.clear()
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def change_key(self, spec: str) -> None:
        key = resolve_key(spec)
        active = self._listener is not None
        if active:
            self.stop()
        self._spec = spec
        self._key = key
        if active:
            self.start()
