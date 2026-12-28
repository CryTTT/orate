"""Bulletproof Win32 Unicode text injection via clipboard-preserving Ctrl+V.

Uses proper hardware scan codes (MapVirtualKeyW) and staggered SendInput timing so
Chromium/Electron apps (Chrome, VS Code, Slack, Discord, Antigravity), Win32 apps,
and modern terminals reliably receive Ctrl+V every single time.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import threading
import time
from typing import Optional

log = logging.getLogger("orate.injector")

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0

VK_CONTROL = 0x11
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_MENU = 0x12
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_SHIFT = 0x10
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wt.DWORD),
        ("union", _INPUT_UNION),
    ]


kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GlobalFree.argtypes = [wt.HGLOBAL]
kernel32.GlobalFree.restype = wt.HGLOBAL

user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wt.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wt.BOOL
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.IsClipboardFormatAvailable.restype = wt.BOOL
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
user32.MapVirtualKeyW.restype = wt.UINT
user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int


def get_foreground_hwnd() -> int:
    return int(user32.GetForegroundWindow() or 0)


def get_window_app_name(hwnd: int) -> str:
    """Extract a clean short app name from a window title (e.g. 'Chrome', 'VS Code')."""
    if not hwnd:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        n = user32.GetWindowTextW(hwnd, buf, 256)
        title = buf.value[:n].strip() if n > 0 else ""
        if not title:
            return ""
        # Take the rightmost segment after common title separators (" - ", " — ", " | ")
        for sep in (" — ", " - ", " | "):
            if sep in title:
                tail = title.split(sep)[-1].strip()
                if 2 <= len(tail) <= 32:
                    return tail
        return title[:28] + ("…" if len(title) > 28 else "")
    except Exception:
        return ""


def _open_clipboard_retry(retries: int = 16, delay: float = 0.012) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def get_clipboard_text() -> Optional[str]:
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
        return None
    if not _open_clipboard_retry():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str) -> bool:
    if not _open_clipboard_retry():
        return False
    try:
        user32.EmptyClipboard()
        encoded = (text + "\0").encode("utf-16-le")
        hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
        if not hmem:
            return False
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            return False
        try:
            ctypes.memmove(ptr, encoded, len(encoded))
        finally:
            kernel32.GlobalUnlock(hmem)
        if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
            kernel32.GlobalFree(hmem)
            return False
        return True
    finally:
        user32.CloseClipboard()


def _send_one_key(vk: int, key_up: bool = False) -> int:
    scan = int(user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC))
    flags = KEYEVENTF_KEYUP if key_up else 0
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return int(user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)))


def _wait_modifiers_released(timeout_s: float = 0.40) -> None:
    """Wait briefly for physical modifiers to lift, then ensure logical release."""
    mods = (VK_LCONTROL, VK_RCONTROL, VK_LMENU, VK_RMENU, VK_LSHIFT, VK_RSHIFT, VK_LWIN, VK_RWIN)
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in mods):
            return
        time.sleep(0.01)

    for vk in mods:
        if user32.GetAsyncKeyState(vk) & 0x8000:
            _send_one_key(vk, key_up=True)
    time.sleep(0.02)


def paste_text(
    text: str,
    restore_clipboard: bool = True,
    target_hwnd: int = 0,
    own_hwnds: tuple[int, ...] = (),
) -> bool:
    """Paste Unicode text at the active cursor position via staggered Ctrl+V."""
    if not text:
        return False

    previous_text: Optional[str] = None
    if restore_clipboard:
        previous_text = get_clipboard_text()

    if not set_clipboard_text(text):
        log.warning("Failed to set clipboard text")
        return False

    # If our own window somehow grabbed foreground focus, restore the target app first
    fg = get_foreground_hwnd()
    if fg in own_hwnds and target_hwnd and target_hwnd not in own_hwnds and user32.IsWindow(target_hwnd):
        user32.SetForegroundWindow(target_hwnd)
        time.sleep(0.04)

    _wait_modifiers_released()
    time.sleep(0.025)

    # Staggered Ctrl+V with proper hardware scan codes (works in Chrome/Electron/VS Code/Win32/Terminal)
    sent = 0
    sent += _send_one_key(VK_CONTROL, key_up=False)
    time.sleep(0.022)
    sent += _send_one_key(VK_V, key_up=False)
    time.sleep(0.022)
    sent += _send_one_key(VK_V, key_up=True)
    time.sleep(0.022)
    sent += _send_one_key(VK_CONTROL, key_up=True)

    log.info("Pasted %d chars (SendInput=%d/4, fg=%s)", len(text), sent, get_foreground_hwnd())

    if restore_clipboard and previous_text is not None:
        def _restore() -> None:
            time.sleep(0.65)
            if get_clipboard_text() == text:
                set_clipboard_text(previous_text)

        threading.Thread(target=_restore, daemon=True).start()

    return sent == 4


def capture_selected_text(restore_clipboard: bool = True) -> str:
    """Capture currently highlighted text from any active Windows app without clobbering the clipboard.

    Uses staggered hardware-scan Ctrl+C and checks GetClipboardSequenceNumber() so unselected
    stale clipboard contents are never accidentally read aloud.
    """
    VK_C = 0x43
    previous_text: Optional[str] = get_clipboard_text() if restore_clipboard else None
    seq_before = int(user32.GetClipboardSequenceNumber())

    # Wait briefly for Read-Aloud hotkey modifiers (e.g. Alt + Win) to release before sending Ctrl+C
    _wait_modifiers_released(timeout_s=0.45)
    time.sleep(0.025)

    sent = 0
    sent += _send_one_key(VK_CONTROL, key_up=False)
    time.sleep(0.020)
    sent += _send_one_key(VK_C, key_up=False)
    time.sleep(0.020)
    sent += _send_one_key(VK_C, key_up=True)
    time.sleep(0.020)
    sent += _send_one_key(VK_CONTROL, key_up=True)

    if sent < 4:
        log.warning("capture_selected_text SendInput incomplete (%d/4)", sent)

    # Poll briefly (up to 240ms) for the active app to write the selection to the clipboard
    deadline = time.monotonic() + 0.24
    changed = False
    while time.monotonic() < deadline:
        if int(user32.GetClipboardSequenceNumber()) != seq_before:
            changed = True
            break
        time.sleep(0.012)

    if not changed:
        return ""

    selected = (get_clipboard_text() or "").strip()

    if restore_clipboard and previous_text is not None and previous_text != selected:
        def _restore() -> None:
            time.sleep(0.10)
            if (get_clipboard_text() or "").strip() == selected:
                set_clipboard_text(previous_text)

        threading.Thread(target=_restore, daemon=True, name="RestoreClipboardAfterCopy").start()

    log.info("Captured %d highlighted chars for Read-Aloud", len(selected))
    return selected
