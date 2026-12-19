"""Global hold and toggle shortcuts, with independent Enter bindings."""
from __future__ import annotations

import threading
import sys
import ctypes
import time
from pynput import keyboard, mouse

_MODIFIERS = {"ctrl_l", "ctrl_r", "alt_l", "alt_r", "shift_l", "shift_r", "cmd", "cmd_r"}
_MOUSE = {"mouse_middle", "mouse_x1", "mouse_x2"}
_GROUPS = ("hold", "toggle", "enter")
_DOUBLE_CTRL = "double_ctrl_l"
_TAP_SECONDS = 0.28
_DOUBLE_SECONDS = 0.50
_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789") | _MODIFIERS | {"space", "tab", "pause", "scroll_lock", "insert", "delete", "home", "end", "page_up", "page_down", "up", "down", "left", "right"} | {f"f{i}" for i in range(1, 25)}
_MODIFIER_VKS = {"ctrl_l":0xA2,"ctrl_r":0xA3,"alt_l":0xA4,"alt_r":0xA5,"shift_l":0xA0,"shift_r":0xA1,"cmd":0x5B,"cmd_r":0x5C}


def resolve_key(spec):
    if spec in _KEYS:
        if len(spec) == 1:
            return keyboard.KeyCode.from_char(spec)
        name = spec
        if hasattr(keyboard.Key, name):
            return getattr(keyboard.Key, name)
    raise ValueError(f"Unsupported key: {spec}")


def validate_shortcuts(value):
    if not isinstance(value, dict) or set(value) != set(_GROUPS):
        raise ValueError("Invalid shortcut groups")
    result, seen = {}, set()
    for group in _GROUPS:
        bindings = value[group]
        if not isinstance(bindings, list) or len(bindings) > 12:
            raise ValueError("Use up to 12 shortcuts per action")
        result[group] = []
        for spec in bindings:
            if not isinstance(spec, str):
                raise ValueError("Invalid shortcut")
            if group == "enter" and spec == "mouse_middle":
                raise ValueError("Middle Click is reserved for its normal mouse action. Choose another Enter shortcut.")
            if spec == _DOUBLE_CTRL and group == "toggle":
                if spec in result[group]:
                    raise ValueError("This shortcut is already assigned")
                result[group].append(spec)
                continue
            keys = spec.split("+")
            if len(keys) != len(set(keys)) or len(keys) > 4 or any(k not in _KEYS | _MOUSE for k in keys):
                raise ValueError("Unsupported shortcut")
            if any(k in _MOUSE for k in keys) and len(keys) != 1:
                raise ValueError("Mouse shortcuts must use one button")
            if all(k in _MODIFIERS for k in keys) and group != "hold":
                raise ValueError("Use a non-modifier key for toggle or Enter")
            identity = frozenset(keys)
            if identity in seen:
                raise ValueError("This shortcut is already assigned")
            seen.add(identity)
            result[group].append("+".join(keys))
    return result


def shortcuts_from_config(cfg):
    try:
        bindings = cfg.shortcuts if cfg.shortcuts is not None else {
            "hold": [cfg.hotkey], "toggle": [] if cfg.handsfree_hotkey == "none" else [cfg.handsfree_hotkey], "enter": []}
        bindings = {group: list(bindings[group]) for group in _GROUPS}
        bindings['enter'] = [spec for spec in bindings['enter'] if spec != 'mouse_middle']
        bindings['toggle'] = list(dict.fromkeys(
            _DOUBLE_CTRL if spec == 'double_ctrl_win' or frozenset(spec.split('+')) == {'ctrl_l', 'cmd'} else spec
            for spec in bindings['toggle']))
        return validate_shortcuts(bindings)
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"hold": ["ctrl_l"], "toggle": [_DOUBLE_CTRL], "enter": []}


def key_name(key):
    if isinstance(key, keyboard.Key):
        aliases = {"ctrl": "ctrl_l", "alt": "alt_l", "shift": "shift_l", "cmd_l": "cmd", "alt_gr": "alt_r"}
        return aliases.get(key.name, key.name)
    vk = getattr(key, "vk", None)
    if vk is not None and (65 <= vk <= 90 or 48 <= vk <= 57):
        return chr(vk).lower()
    return (getattr(key, "char", None) or "").lower()


class HotkeyListener:
    def __init__(self, key_spec, on_start, on_stop, on_cancel=None, handsfree="none", bindings=None):
        self._on_start, self._on_stop = on_start, on_stop
        self._on_cancel = on_cancel or on_stop
        self._bindings = validate_shortcuts(bindings if bindings is not None else {"hold": [key_spec], "toggle": [] if handsfree == "none" else [handsfree], "enter": []})
        self._pressed = set()
        self._active_hold = None
        self._toggled = False
        self._pending_enter = False
        self._mouse_down = set()
        self._suppressed_enter = set()
        self._generation = 0
        self._paused = False
        self._lock = threading.RLock()
        self._listener = None
        self._mouse_listener = None
        self._ctrl_down_at = None
        self._ctrl_tap_at = None

    def _action(self, action, chord):
        if action == "hold":
            if not self._toggled and self._active_hold is None:
                self._active_hold = chord
                self._on_start()
        elif action == "toggle":
            if self._active_hold is None:
                self._toggled = not self._toggled
                (self._on_start if self._toggled else self._on_stop)()
        elif action == "enter" and not self._toggled and self._active_hold is None:
            self._pending_enter = True

    def _match(self, chord):
        for action, bindings in self._bindings.items():
            if any(chord == frozenset(spec.split("+")) for spec in bindings):
                return action
        return None

    def _press(self, key, injected=False):
        if injected:
            return
        name = key_name(key)
        with self._lock:
            if self._paused or name in self._pressed:
                return
            self._pressed.add(name)
            self._generation += 1
            chord = frozenset(self._pressed)
            double_ctrl = _DOUBLE_CTRL in self._bindings['toggle'] and chord == {'ctrl_l'}
            if double_ctrl:
                self._ctrl_down_at = time.monotonic()
                if self._ctrl_tap_at is not None and self._ctrl_down_at - self._ctrl_tap_at > _DOUBLE_SECONDS:
                    self._ctrl_tap_at = None
            else:
                self._ctrl_down_at = self._ctrl_tap_at = None
            if self._active_hold and chord != self._active_hold:
                self._active_hold = None
                self._on_cancel()
            action = self._match(chord)
            if not action:
                return
            # Modifier-only bindings must wait for the entire chord, including AltGr's synthetic Ctrl.
            if chord <= _MODIFIERS:
                delay = _TAP_SECONDS if double_ctrl else .05
                timer = threading.Timer(delay, self._start_modifier, args=(self._generation, chord, action))
                timer.daemon = True
                timer.start()
            else:
                self._action(action, chord)

    def _start_modifier(self, generation, chord, action):
        with self._lock:
            if not self._paused and generation == self._generation and frozenset(self._pressed) == chord:
                if sys.platform == "win32":
                    if any(name not in chord and ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for name,vk in _MODIFIER_VKS.items()):
                        return
                self._action(action, chord)

    def _release(self, key, injected=False):
        if injected:
            return
        with self._lock:
            name = key_name(key)
            if name == 'ctrl_l' and self._ctrl_down_at is not None and self._pressed == {'ctrl_l'}:
                now = time.monotonic()
                short_tap = now - self._ctrl_down_at < _TAP_SECONDS and self._active_hold is None
                self._ctrl_down_at = None
                if short_tap:
                    if self._ctrl_tap_at is not None:
                        self._ctrl_tap_at = None
                        self._action('toggle', frozenset({'ctrl_l'}))
                    else:
                        self._ctrl_tap_at = now
                else:
                    self._ctrl_tap_at = None
            self._pressed.discard(name)
            self._generation += 1
            if self._active_hold and name in self._active_hold:
                self._active_hold = None
                self._on_stop()
            if self._pending_enter and not self._pressed:
                self._pending_enter = False
                self._send_enter()

    @staticmethod
    def _send_enter():
        def send():
            controller = keyboard.Controller()
            controller.press(keyboard.Key.enter)
            controller.release(keyboard.Key.enter)
        timer = threading.Timer(.03, send)
        timer.daemon = True
        timer.start()

    @staticmethod
    def _send_mouse_enter_if_editing(x, y):
        """Preserve middle-click navigation unless the pointer is in an editable field."""
        from .paste import foreground_window
        target = foreground_window()

        def send():
            from .paste import editable_at_point
            if target and foreground_window() == target and editable_at_point(x, y):
                if foreground_window() == target:
                    controller = keyboard.Controller()
                    controller.press(keyboard.Key.enter)
                    controller.release(keyboard.Key.enter)

        timer = threading.Timer(.03, send)
        timer.daemon = True
        timer.start()

    def _mouse_binding(self, name, pressed, point=None):
        with self._lock:
            if pressed:
                self._ctrl_down_at = self._ctrl_tap_at = None
            action = self._match(frozenset({name}))
            if self._paused or not action:
                return False
            if pressed:
                self._mouse_down.add(name)
                if action == "hold":
                    self._action(action, frozenset({name}))
            elif not pressed:
                if name not in self._mouse_down:
                    return True
                self._mouse_down.discard(name)
                if self._active_hold == frozenset({name}):
                    self._active_hold = None
                    self._on_stop()
                elif action == "toggle":
                    self._action(action, frozenset({name}))
                elif action == "enter" and not self._toggled and self._active_hold is None:
                    if sys.platform == "win32" and point is not None:
                        self._send_mouse_enter_if_editing(*point)
                    elif sys.platform != "win32":
                        self._send_enter()
            return True

    def _mouse_click(self, x, y, button, pressed):
        self._mouse_binding("mouse_" + button.name, pressed)

    def _mouse_filter(self, msg, data):
        if data.flags & 0x01:
            return True
        if msg in (0x0207, 0x0208):
            name, pressed = "mouse_middle", msg == 0x0207
            if self._match(frozenset({name})) == 'enter':
                return True
        elif msg in (0x020B, 0x020C):
            name = "mouse_x1" if (data.mouseData >> 16) == 1 else "mouse_x2"
            pressed = msg == 0x020B
        else:
            return True
        action = self._match(frozenset({name}))
        if self._mouse_binding(name, pressed, (data.pt.x, data.pt.y)) and action != 'enter':
            self._mouse_listener.suppress_event()
        return True

    def _keyboard_filter(self, msg, data):
        # Consume the final key of an assigned Enter chord on Windows so, for
        # example, a letter binding inserts Enter without also typing the letter.
        if data.flags & 0x10 or self._paused:
            return True
        vk = data.vkCode
        key = next((k for k in keyboard.Key if getattr(k.value, 'vk', None) == vk), None)
        name = key_name(key or keyboard.KeyCode.from_vk(vk))
        with self._lock:
            if msg in (0x0101, 0x0105) and name in self._suppressed_enter:
                self._suppressed_enter.discard(name)
                if not self._toggled and self._active_hold is None:
                    if any(ctypes.windll.user32.GetAsyncKeyState(v) & 0x8000 for v in _MODIFIER_VKS.values()):
                        self._pending_enter = True
                    else:
                        self._send_enter()
                self._listener.suppress_event()
            if msg in (0x0100, 0x0104) and name not in _MODIFIERS:
                chord = (self._pressed - _MODIFIERS) | {name} | {k for k,v in _MODIFIER_VKS.items() if ctypes.windll.user32.GetAsyncKeyState(v) & 0x8000}
                if name in self._suppressed_enter or (not self._toggled and self._active_hold is None and self._match(frozenset(chord)) == "enter"):
                    self._suppressed_enter.add(name)
                    self._listener.suppress_event()
        return True

    def set_paused(self, paused):
        with self._lock:
            self._paused = paused
            self._generation += 1
            self._pressed.clear()
            self._mouse_down.clear()
            self._pending_enter = False
            self._ctrl_down_at = self._ctrl_tap_at = None

    def start(self):
        if self._listener is not None:
            return
        options = {"win32_event_filter": self._keyboard_filter} if sys.platform == "win32" and self._bindings["enter"] else {}
        self._listener = keyboard.Listener(on_press=self._press, on_release=self._release, **options)
        self._listener.start()
        if any(spec in _MOUSE for values in self._bindings.values() for spec in values):
            options = {"win32_event_filter": self._mouse_filter} if sys.platform == "win32" else {"on_click": self._mouse_click}
            self._mouse_listener = mouse.Listener(**options)
            self._mouse_listener.start()

    def stop(self):
        with self._lock:
            self._generation += 1
            self._pressed.clear()
            self._mouse_down.clear()
            self._active_hold = None
            self._toggled = False
            self._pending_enter = False
            self._suppressed_enter.clear()
            self._ctrl_down_at = self._ctrl_tap_at = None
        for listener in (self._listener, self._mouse_listener):
            if listener is not None:
                listener.stop()
        self._listener = self._mouse_listener = None

    def change_bindings(self, bindings):
        bindings = validate_shortcuts(bindings)
        active = self._listener is not None
        if active:
            self.stop()
        self._bindings = bindings
        if active:
            self.start()

    def change_key(self, spec):
        self.change_bindings({**self._bindings, "hold": [spec]})

    def change_handsfree(self, spec):
        self.change_bindings({**self._bindings, "toggle": [] if spec == "none" else [spec]})
