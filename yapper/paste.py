"""Paste into the focused window using the Ctrl key opposite the push-to-talk key."""
from __future__ import annotations

import time
import sys
import ctypes
from ctypes import wintypes

from pynput.keyboard import Controller, Key

_kb = Controller()


def foreground_window() -> int | None:
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return user32.GetForegroundWindow() or None


def focused_control() -> int | None:
    if sys.platform != "win32":
        return None

    class GUIThreadInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND),
                    ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                    ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND),
                    ("rcCaret", wintypes.RECT)]

    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(GUIThreadInfo)]
    window = foreground_window()
    if not window:
        return None
    info = GUIThreadInfo()
    info.cbSize = ctypes.sizeof(info)
    thread = user32.GetWindowThreadProcessId(window, None)
    return (info.hwndFocus or None) if thread and user32.GetGUIThreadInfo(thread, ctypes.byref(info)) else None


def editable_at_point(x: int, y: int) -> bool:
    """Check the focused editable field under the mouse using Windows accessibility."""
    if sys.platform != "win32":
        return False
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:
            ui = comtypes.client.GetModule("UIAutomationCore.dll")
            automation = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
            focused = automation.GetFocusedElement()
            if not focused or not focused.CurrentIsEnabled:
                return False
            # Browser pages can expose an entire document as editable. Treating
            # that document as a text field can send Enter on links or videos.
            if focused.CurrentControlType != 50004:  # Edit
                return False
            try:
                value = focused.GetCurrentPattern(10002).QueryInterface(ui.IUIAutomationValuePattern)
                if value.CurrentIsReadOnly:
                    return False
            except Exception:
                # Some native and browser edit controls have no Value pattern.
                if focused.CurrentControlType != 50004:
                    return False
            hovered = automation.ElementFromPoint(ui.tagPOINT(x, y))
            return bool(hovered and automation.CompareElements(focused, hovered))
        finally:
            comtypes.CoUninitialize()
    except Exception:
        # If accessibility is unavailable, leave the original mouse action alone.
        return False
    return False


def send_ctrl_v(expected_window: int | None = None, hotkey: str = "ctrl_r", focus_check=None) -> bool:
    # small settle so the target app has focus and the clipboard is ready
    time.sleep(0.03)
    if expected_window is not None and foreground_window() != expected_window:
        return False
    if focus_check is not None and not focus_check():
        return False
    paste_ctrl = Key.ctrl_r if hotkey == "ctrl_l" else Key.ctrl_l
    _kb.press(paste_ctrl)
    _kb.press("v")
    _kb.release("v")
    _kb.release(paste_ctrl)
    return True


def send_enter(expected_window: int, focus_check) -> bool:
    if not expected_window or foreground_window() != expected_window or not focus_check():
        return False
    _kb.press(Key.enter)
    _kb.release(Key.enter)
    return True


def selected_text() -> str | None:
    """Read a nonempty selection through Windows accessibility without sending Copy."""
    if sys.platform != "win32":
        return None
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:
            ui = comtypes.client.GetModule("UIAutomationCore.dll")
            automation = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
            focused = automation.GetFocusedElement()
            if not focused or not focused.CurrentIsEnabled or focused.CurrentIsPassword:
                return None
            pattern = focused.GetCurrentPattern(10014).QueryInterface(ui.IUIAutomationTextPattern)
            ranges = pattern.GetSelection()
            if ranges.Length != 1:
                return None
            text = ranges.GetElement(0).GetText(-1)
            return text if text and text.strip() else None
        finally:
            comtypes.CoUninitialize()
    except Exception:
        return None


def send_format_key(key: str, expected_window: int, focus_check) -> bool:
    if key not in ("b", "i", "u") or foreground_window() != expected_window or not focus_check():
        return False
    with _kb.pressed(Key.ctrl):
        _kb.press(key)
        _kb.release(key)
    return True
