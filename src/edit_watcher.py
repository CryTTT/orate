"""100% local post-paste edit watcher using native Windows UI Automation.

Just like Wispr Flow's Auto-Dictionary: briefly inspects the active text box a few seconds
after Orate pastes text to detect if you corrected a misheard word (e.g. 'orange' -> 'Orate'),
and automatically adds that correction to your local Dictionary. Never reads text continuously
and never transmits anything off-device.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

from .config import APPDATA_DIR
from .dictionary import DictionaryStore
from .injector import get_foreground_hwnd

log = logging.getLogger("orate.edit_watcher")

UIA_CLSID = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
UIA_VALUE_PATTERN_ID = 10002
UIA_TEXT_PATTERN_ID = 10014


def _read_focused_textbox_text() -> Optional[str]:
    """Read current text from the focused Windows UIA editable element (ValuePattern / TextPattern)."""
    try:
        import comtypes
        import comtypes.client

        # Ensure comtypes typelib cache is writable even when frozen inside Program Files / PyInstaller
        gen_dir = APPDATA_DIR / "comtypes_gen"
        gen_dir.mkdir(parents=True, exist_ok=True)
        comtypes.client.gen_dir = str(gen_dir)

        uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
        uia = comtypes.client.CreateObject(UIA_CLSID, interface=uia_mod.IUIAutomation)
        elem = uia.GetFocusedElement()
        if not elem:
            return None

        # 1. Try TextPattern first (works in VS Code, Chrome/Electron contenteditable, Word, Notepad)
        try:
            tp_unk = elem.GetCurrentPattern(UIA_TEXT_PATTERN_ID)
            if tp_unk:
                tp = tp_unk.QueryInterface(uia_mod.IUIAutomationTextPattern)
                doc = tp.DocumentRange
                if doc:
                    txt = doc.GetText(6000)
                    if isinstance(txt, str) and txt.strip():
                        return txt
        except Exception:
            pass

        # 2. Fallback to ValuePattern (standard Win32/Qt/Web <input> & <textarea>)
        try:
            vp_unk = elem.GetCurrentPattern(UIA_VALUE_PATTERN_ID)
            if vp_unk:
                vp = vp_unk.QueryInterface(uia_mod.IUIAutomationValuePattern)
                val = vp.CurrentValue
                if isinstance(val, str) and val.strip():
                    return val
        except Exception:
            pass

        return None
    except Exception:
        return None


class PostPasteEditWatcher:
    """Watches a single pasted dictation briefly for user word corrections."""

    def __init__(
        self,
        dictionary: DictionaryStore,
        on_learned: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self._dict = dictionary
        self._on_learned = on_learned
        self._gen = 0
        self._lock = threading.Lock()

    def cancel(self) -> None:
        with self._lock:
            self._gen += 1

    def watch(self, pasted_text: str, target_hwnd: int) -> None:
        """Start a lightweight background watch for user edits to `pasted_text`."""
        if not pasted_text or not pasted_text.strip() or not target_hwnd:
            return
        with self._lock:
            self._gen += 1
            my_gen = self._gen

        threading.Thread(
            target=self._watch_worker,
            args=(my_gen, pasted_text.strip(), target_hwnd),
            daemon=True,
            name="EditWatcher",
        ).start()

    def _is_alive(self, my_gen: int, target_hwnd: int) -> bool:
        with self._lock:
            if my_gen != self._gen:
                return False
        return get_foreground_hwnd() == target_hwnd

    def _watch_worker(self, my_gen: int, pasted_text: str, target_hwnd: int) -> None:
        try:
            import comtypes

            comtypes.CoInitialize()
        except Exception:
            return

        try:
            # Wait briefly for paste to land in target app
            time.sleep(0.75)
            if not self._is_alive(my_gen, target_hwnd):
                return

            baseline = _read_focused_textbox_text()
            if not baseline:
                return

            # Sample at 4.5s, 8.5s, and 13.0s — catches normal human edits without continuous polling
            for delay in (3.8, 4.0, 4.5):
                time.sleep(delay)
                if not self._is_alive(my_gen, target_hwnd):
                    return

                current = _read_focused_textbox_text()
                if not current or current == baseline:
                    continue

                corrections = self._dict.extract_edit_corrections(pasted_text, baseline, current)
                if corrections:
                    for wrong, right in corrections:
                        rule = self._dict.add_rule(wrong, right, source="auto")
                        if rule is not None:
                            log.info("Auto-learned edit correction: %r -> %r", wrong, right)
                            if self._on_learned is not None:
                                try:
                                    self._on_learned(wrong, right)
                                except Exception:
                                    pass
                    # Update baseline so we don't re-learn the same edit twice
                    baseline = current
        except Exception:
            log.debug("Edit watcher exited cleanly", exc_info=True)
        finally:
            try:
                import comtypes

                comtypes.CoUninitialize()
            except Exception:
                pass
