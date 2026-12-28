"""Bulletproof dual-engine Windows global hotkey manager for Orate.

Combines:
1. Native Win32 WH_KEYBOARD_LL hook (instant <1ms response + suppresses Windows Start Menu
   on Ctrl+Win, suppresses Caps Lock toggle, suppresses Esc/Space while dictating).
2. Hardware GetAsyncKeyState 20ms watchdog/fallback (immune to Windows LowLevelHooksTimeout,
   elevated/Admin windows, Alt+Tab/Win+L desyncs, or stuck keys — guarantees Ctrl+Win ALWAYS
   triggers and ALWAYS releases cleanly, and auto-recovers the LL hook if ever dropped).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import queue
import threading
import time
from typing import Callable, Optional

log = logging.getLogger("orate.hotkeys")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012
LLKHF_INJECTED = 0x00000010

VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_CAPITAL = 0x14
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_DUMMY = 0xE8  # Unassigned VK used to suppress Windows Start Menu cleanly

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wt.DWORD),
        ("scanCode", wt.DWORD),
        ("flags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("union", _INPUT_UNION)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.UnhookWindowsHookEx.restype = wt.BOOL
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD


VK_NAMES: dict[int, str] = {
    VK_LCONTROL: "Ctrl",
    VK_RCONTROL: "Right Ctrl",
    VK_LWIN: "Win",
    VK_RWIN: "Right Win",
    VK_LMENU: "Alt",
    VK_RMENU: "Right Alt",
    VK_LSHIFT: "Shift",
    VK_RSHIFT: "Right Shift",
    VK_SPACE: "Space",
    VK_CAPITAL: "Caps Lock",
    VK_ESCAPE: "Esc",
    0x09: "Tab",
    0xC0: "`",
    **{0x70 + i: f"F{i + 1}" for i in range(12)},
    **{ord(c): c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"},
}


def format_vks(vks: list[int]) -> str:
    order = {
        VK_LCONTROL: 0, VK_RCONTROL: 1,
        VK_LSHIFT: 2, VK_RSHIFT: 3,
        VK_LMENU: 4, VK_RMENU: 5,
        VK_LWIN: 6, VK_RWIN: 7,
    }
    ordered = sorted(dict.fromkeys(vks), key=lambda k: (order.get(k, 50), k))
    return " + ".join(VK_NAMES.get(k, f"Key({k})") for k in ordered)


def _inject_dummy_key() -> None:
    """Send an unassigned VK tap (off the hook thread!) to prevent Windows Start Menu on Win release."""
    arr = (_INPUT * 2)()
    arr[0].type = INPUT_KEYBOARD
    arr[0].union.ki = _KEYBDINPUT(wVk=VK_DUMMY, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    arr[1].type = INPUT_KEYBOARD
    arr[1].union.ki = _KEYBDINPUT(wVk=VK_DUMMY, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    user32.SendInput(2, arr, ctypes.sizeof(_INPUT))


def _is_vk_physically_down(vk: int, target_set: set[int]) -> bool:
    """Check real-time hardware key state via GetAsyncKeyState, accepting left/right variants cleanly."""
    if user32.GetAsyncKeyState(vk) & 0x8000:
        return True
    # Allow Right Ctrl / Right Win / Right Shift / Right Alt to match Left counterparts
    if vk == VK_LCONTROL and VK_RCONTROL not in target_set:
        return bool(user32.GetAsyncKeyState(VK_RCONTROL) & 0x8000)
    if vk == VK_LWIN and VK_RWIN not in target_set:
        return bool(user32.GetAsyncKeyState(VK_RWIN) & 0x8000)
    if vk == VK_LSHIFT and VK_RSHIFT not in target_set:
        return bool(user32.GetAsyncKeyState(VK_RSHIFT) & 0x8000)
    if vk == VK_LMENU and VK_RMENU not in target_set:
        return bool(user32.GetAsyncKeyState(VK_RMENU) & 0x8000)
    return False


def _normalize_vk(vk: int, target_set: set[int]) -> int:
    if vk == VK_RCONTROL and VK_LCONTROL in target_set and VK_RCONTROL not in target_set:
        return VK_LCONTROL
    if vk == VK_RWIN and VK_LWIN in target_set and VK_RWIN not in target_set:
        return VK_LWIN
    if vk == VK_RSHIFT and VK_LSHIFT in target_set and VK_RSHIFT not in target_set:
        return VK_LSHIFT
    if vk == VK_RMENU and VK_LMENU in target_set and VK_RMENU not in target_set:
        return VK_LMENU
    return vk


class GlobalHotkeyManager:
    """Dual-engine global hotkey manager (WH_KEYBOARD_LL + GetAsyncKeyState fallback/sync)."""

    def __init__(
        self,
        ptt_vks: list[int],
        hands_free_lock_vks: list[int],
        paste_last_vks: list[int],
        copy_last_vks: list[int],
        on_event: Callable[[str, object], None],
        tts_vks: Optional[list[int]] = None,
    ) -> None:
        self._on_event = on_event
        self._event_q: queue.Queue[tuple[str, object]] = queue.Queue()
        self._state_lock = threading.Lock()

        self._ptt_vks: set[int] = set(ptt_vks)
        self._lock_vks: set[int] = set(hands_free_lock_vks)
        self._paste_last_vks: set[int] = set(paste_last_vks)
        self._copy_last_vks: set[int] = set(copy_last_vks)
        self._tts_vks: set[int] = set(tts_vks) if tts_vks else set()

        self._pressed: set[int] = set()
        self._suppressed_vks: set[int] = set()
        self._ptt_active = False
        self._hands_free_active = False
        self._recording_state = "idle"  # synced by app: "idle" | "ptt" | "hands_free" | "transcribing"
        self._last_combo_fire = 0.0
        self._last_hook_activity = time.monotonic()

        # Hotkey capture mode for Settings
        self._capture_mode = False
        self._captured_vks: list[int] = []

        self._hook_handle = None
        self._hook_proc = None
        self._hook_tid: Optional[int] = None
        self._running = False
        self._hook_thread: Optional[threading.Thread] = None
        self._poll_thread: Optional[threading.Thread] = None
        self._dispatch_thread: Optional[threading.Thread] = None

    def update_hotkeys(
        self,
        ptt_vks: list[int],
        hands_free_lock_vks: Optional[list[int]] = None,
        paste_last_vks: Optional[list[int]] = None,
        copy_last_vks: Optional[list[int]] = None,
        tts_vks: Optional[list[int]] = None,
    ) -> None:
        with self._state_lock:
            self._ptt_vks = set(ptt_vks)
            if hands_free_lock_vks is not None:
                self._lock_vks = set(hands_free_lock_vks)
            if paste_last_vks is not None:
                self._paste_last_vks = set(paste_last_vks)
            if copy_last_vks is not None:
                self._copy_last_vks = set(copy_last_vks)
            if tts_vks is not None:
                self._tts_vks = set(tts_vks)
            self._pressed.clear()
            self._suppressed_vks.clear()
            self._ptt_active = False

    def set_recording_state(self, state: str) -> None:
        with self._state_lock:
            self._recording_state = state
            if state == "idle":
                self._hands_free_active = False
            elif state == "hands_free":
                self._hands_free_active = True

    def start_capture(self) -> None:
        with self._state_lock:
            self._captured_vks = []
            self._capture_mode = True

    def stop_capture(self) -> None:
        with self._state_lock:
            self._capture_mode = False
            self._captured_vks = []

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._dispatch_thread = threading.Thread(target=self._dispatch_loop, daemon=True, name="HotkeyDispatch")
        self._dispatch_thread.start()
        self._hook_thread = threading.Thread(target=self._hook_loop, daemon=True, name="Win32KeyHook")
        self._hook_thread.start()
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True, name="AsyncKeyWatchdog")
        self._poll_thread.start()

    def stop(self) -> None:
        self._running = False
        if self._hook_tid:
            user32.PostThreadMessageW(self._hook_tid, WM_QUIT, 0, 0)
        self._event_q.put(("__quit__", None))

    def _emit(self, name: str, payload: object = None) -> None:
        self._event_q.put((name, payload))

    def _dispatch_loop(self) -> None:
        while self._running:
            try:
                name, payload = self._event_q.get(timeout=0.5)
            except queue.Empty:
                continue
            if name == "__quit__":
                break
            if name == "__dummy_key__":
                try:
                    _inject_dummy_key()
                except Exception:
                    pass
                continue
            try:
                self._on_event(name, payload)
            except Exception:
                log.exception("Hotkey event handler error for %s", name)

    def _hook_loop(self) -> None:
        self._hook_tid = kernel32.GetCurrentThreadId()
        self._hook_proc = HOOKPROC(self._low_level_proc)
        self._hook_handle = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._hook_proc, None, 0)
        if not self._hook_handle:
            log.warning("SetWindowsHookExW failed; relying on GetAsyncKeyState watchdog.")
            return
        log.info("WH_KEYBOARD_LL hook installed (handle=%s)", self._hook_handle)

        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass

        if self._hook_handle:
            user32.UnhookWindowsHookEx(self._hook_handle)
            self._hook_handle = None

    def _reinstall_hook(self) -> None:
        """Cleanly bounce the LL hook thread if Windows silently dropped it."""
        if not self._running:
            return
        log.info("Reinstalling WH_KEYBOARD_LL hook...")
        if self._hook_tid:
            user32.PostThreadMessageW(self._hook_tid, WM_QUIT, 0, 0)
        if self._hook_thread and self._hook_thread.is_alive():
            self._hook_thread.join(timeout=0.5)
        self._hook_thread = threading.Thread(target=self._hook_loop, daemon=True, name="Win32KeyHook")
        self._hook_thread.start()

    def _all_physically_down(self, target: set[int]) -> bool:
        return bool(target) and all(_is_vk_physically_down(k, target) for k in target)

    def _matches_set_live(self, target: set[int], just_pressed_vk: Optional[int] = None) -> bool:
        """Check whether all keys in target are active (using both tracked set AND hardware state)."""
        if not target:
            return False
        norm_just = _normalize_vk(just_pressed_vk, target) if just_pressed_vk is not None else None
        norm_pressed = {_normalize_vk(k, target) for k in self._pressed}
        for req in target:
            if req == norm_just or req in norm_pressed:
                continue
            if _is_vk_physically_down(req, target):
                continue
            return False
        return True

    def _activate_ptt_unlocked(self, suppress_start_menu_async: bool) -> None:
        self._ptt_active = True
        if suppress_start_menu_async:
            self._emit("__dummy_key__")
        if self._recording_state == "hands_free":
            self._hands_free_active = False
            self._emit("hands_free_stop")
        elif self._recording_state in ("idle", "reading", "paused", "loading"):
            self._emit("ptt_down")

    def _deactivate_ptt_unlocked(self) -> None:
        self._ptt_active = False
        if not self._hands_free_active:
            self._emit("ptt_up")

    def _poll_loop(self) -> None:
        """20ms hardware GetAsyncKeyState fallback/sync loop.

        Guarantees Ctrl+Win ALWAYS works even if an elevated window has focus or Windows
        silently unhooked WH_KEYBOARD_LL, and guarantees key release is never missed.
        """
        prev_esc = False
        prev_paste = False
        prev_copy = False
        prev_tts = False
        fallback_hits = 0

        while self._running:
            time.sleep(0.02)
            with self._state_lock:
                if self._capture_mode:
                    continue

                ptt_vks = self._ptt_vks
                ptt_now = self._all_physically_down(ptt_vks)

                # 1. Detect PTT press if LL hook missed it (e.g. elevated window or dropped hook)
                if ptt_now and not self._ptt_active:
                    need_dummy = (VK_LWIN in ptt_vks or VK_RWIN in ptt_vks)
                    self._activate_ptt_unlocked(suppress_start_menu_async=need_dummy)
                    # If LL hook has seen zero events in the last 3s while user just pressed a key, bounce it!
                    if (time.monotonic() - self._last_hook_activity) > 2.0:
                        fallback_hits += 1
                    else:
                        fallback_hits = 0
                # 2. Detect PTT release if LL hook missed key-up (prevents stuck recording!)
                elif not ptt_now and self._ptt_active:
                    self._deactivate_ptt_unlocked()

                # 3. Hands-free lock key while holding PTT (if hook missed it)
                if self._ptt_active and self._recording_state == "ptt" and not self._hands_free_active:
                    for lk in self._lock_vks:
                        if lk not in ptt_vks and (user32.GetAsyncKeyState(lk) & 0x8000):
                            self._hands_free_active = True
                            self._emit("lock_hands_free")
                            break

                # 4. Esc cancel fallback (cancels STT recording OR stops Read-Aloud playback)
                esc_now = bool(user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
                if esc_now and not prev_esc and self._recording_state in ("ptt", "hands_free", "reading", "paused", "loading"):
                    self._ptt_active = False
                    self._hands_free_active = False
                    self._emit("cancel")
                prev_esc = esc_now

                # 5. Read-Aloud & Replay shortcuts fallback
                now = time.monotonic()
                tts_now = self._all_physically_down(self._tts_vks)
                paste_now = self._all_physically_down(self._paste_last_vks)
                copy_now = self._all_physically_down(self._copy_last_vks)
                if self._recording_state in ("idle", "reading", "paused", "loading") and (now - self._last_combo_fire) > 0.38:
                    if tts_now and not prev_tts and not ptt_now:
                        self._last_combo_fire = now
                        if VK_LWIN in self._tts_vks or VK_RWIN in self._tts_vks:
                            self._emit("__dummy_key__")
                        self._emit("tts_trigger")
                    elif self._recording_state == "idle" and paste_now and not prev_paste:
                        self._last_combo_fire = now
                        self._emit("paste_last")
                    elif self._recording_state == "idle" and copy_now and not prev_copy:
                        self._last_combo_fire = now
                        self._emit("copy_last")
                prev_tts = tts_now
                prev_paste = paste_now
                prev_copy = copy_now

            # Reinstall LL hook outside lock if it appears to have been dropped by Windows
            if fallback_hits >= 1:
                fallback_hits = 0
                self._reinstall_hook()

    def _low_level_proc(self, nCode: int, wParam: int, lParam: int) -> int:
        if nCode < 0:
            return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

        try:
            kb = KBDLLHOOKSTRUCT.from_address(lParam)
            if kb.flags & LLKHF_INJECTED:
                return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

            self._last_hook_activity = time.monotonic()
            vk = int(kb.vkCode)
            is_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            is_up = wParam in (WM_KEYUP, WM_SYSKEYUP)

            with self._state_lock:
                # --- Hotkey Capture Mode (for Settings dialog) ---
                if self._capture_mode:
                    if is_down:
                        if vk == VK_ESCAPE:
                            self._capture_mode = False
                            self._emit("capture_cancelled")
                            return 1
                        if vk not in self._captured_vks and len(self._captured_vks) < 3:
                            self._captured_vks.append(vk)
                            self._emit("capture_preview", list(self._captured_vks))
                        return 1
                    elif is_up:
                        if self._captured_vks:
                            chosen = list(self._captured_vks)
                            self._capture_mode = False
                            self._captured_vks = []
                            self._emit("capture_done", chosen)
                        return 1

                was_pressed = vk in self._pressed
                if is_down:
                    self._pressed.add(vk)
                elif is_up:
                    self._pressed.discard(vk)

                # --- Key UP ---
                if is_up:
                    if self._ptt_active:
                        norm_vk = _normalize_vk(vk, self._ptt_vks)
                        if norm_vk in self._ptt_vks:
                            self._deactivate_ptt_unlocked()

                    if vk in self._suppressed_vks:
                        self._suppressed_vks.discard(vk)
                        return 1

                    return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

                # --- Key DOWN ---
                if is_down:
                    # 1. Cancel recording or Read-Aloud on Esc
                    if vk == VK_ESCAPE and self._recording_state in ("ptt", "hands_free", "reading", "paused", "loading"):
                        self._ptt_active = False
                        self._hands_free_active = False
                        self._suppressed_vks.add(vk)
                        self._emit("cancel")
                        return 1

                    # 2. Hands-Free Lock while holding PTT (tap Space or Left Alt)
                    if (
                        self._ptt_active
                        and self._recording_state == "ptt"
                        and vk in self._lock_vks
                        and _normalize_vk(vk, self._ptt_vks) not in self._ptt_vks
                        and not was_pressed
                    ):
                        self._hands_free_active = True
                        self._suppressed_vks.add(vk)
                        self._emit("lock_hands_free")
                        return 1

                    # 3. PTT chord pressed! (Uses live hardware check so missed prior Ctrl never blocks!)
                    if self._matches_set_live(self._ptt_vks, just_pressed_vk=vk):
                        norm_vk = _normalize_vk(vk, self._ptt_vks)
                        should_suppress = False
                        if norm_vk in (VK_LWIN, VK_RWIN) and norm_vk in self._ptt_vks:
                            # Suppress Win keydown completely -> Windows Start Menu never opens!
                            should_suppress = True
                        elif norm_vk == VK_CAPITAL and norm_vk in self._ptt_vks:
                            should_suppress = True
                        elif norm_vk == VK_SPACE and norm_vk in self._ptt_vks:
                            should_suppress = True
                        elif 0x70 <= norm_vk <= 0x87 and norm_vk in self._ptt_vks:
                            should_suppress = True

                        if not self._ptt_active:
                            # If Win was pressed BEFORE Ctrl (so Win wasn't suppressed on keydown),
                            # inject a harmless dummy key asynchronously to cancel the Start Menu!
                            win_was_unsuppressed = (
                                (VK_LWIN in self._ptt_vks or VK_RWIN in self._ptt_vks)
                                and not should_suppress
                            )
                            self._activate_ptt_unlocked(suppress_start_menu_async=win_was_unsuppressed)

                        if should_suppress:
                            self._suppressed_vks.add(vk)
                            return 1
                        return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

                    # 4. Read-Aloud & Replay shortcuts
                    now = time.monotonic()
                    if (
                        self._tts_vks
                        and self._recording_state in ("idle", "reading", "paused", "loading")
                        and not self._ptt_active
                        and self._matches_set_live(self._tts_vks, vk)
                        and not was_pressed
                        and (now - self._last_combo_fire) > 0.38
                    ):
                        self._last_combo_fire = now
                        norm_vk = _normalize_vk(vk, self._tts_vks)
                        should_suppress = norm_vk in (VK_LWIN, VK_RWIN) or (0x70 <= norm_vk <= 0x87)
                        if (VK_LWIN in self._tts_vks or VK_RWIN in self._tts_vks) and not should_suppress:
                            self._emit("__dummy_key__")
                        self._emit("tts_trigger")
                        if should_suppress:
                            self._suppressed_vks.add(vk)
                            return 1
                        return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

                    if self._recording_state == "idle" and (now - self._last_combo_fire) > 0.35:
                        if self._paste_last_vks and self._matches_set_live(self._paste_last_vks, vk) and not was_pressed:
                            self._last_combo_fire = now
                            self._suppressed_vks.add(vk)
                            self._emit("paste_last")
                            return 1
                        if self._copy_last_vks and self._matches_set_live(self._copy_last_vks, vk) and not was_pressed:
                            self._last_combo_fire = now
                            self._suppressed_vks.add(vk)
                            self._emit("copy_last")
                            return 1
        except Exception:
            log.exception("Exception in WH_KEYBOARD_LL callback")

        return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)
