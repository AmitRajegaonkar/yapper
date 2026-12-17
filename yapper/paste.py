"""Paste into the focused window using the Ctrl key opposite the push-to-talk key."""
from __future__ import annotations

import time
import sys
import ctypes

from pynput.keyboard import Controller, Key

_kb = Controller()


def foreground_window() -> int | None:
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return user32.GetForegroundWindow() or None


def send_ctrl_v(expected_window: int | None = None, hotkey: str = "ctrl_r") -> bool:
    # small settle so the target app has focus and the clipboard is ready
    time.sleep(0.03)
    if expected_window is not None and foreground_window() != expected_window:
        return False
    paste_ctrl = Key.ctrl_r if hotkey == "ctrl_l" else Key.ctrl_l
    _kb.press(paste_ctrl)
    _kb.press("v")
    _kb.release("v")
    _kb.release(paste_ctrl)
    return True
