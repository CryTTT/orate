"""1:1 Wispr Flow Floating Pill Overlay (PySide6 + Win32 WS_EX_NOACTIVATE).

Visual states matching Wispr Flow on Windows (dark obsidian theme):
- Idle (visible mode): sleek 44x10 obsidian capsule anchored cleanly above the taskbar.
- Idle hover: smoothly expands to 96x28 with subtle center dots + dark tooltip ("Hold Ctrl + Win or click").
- Idle (auto-hide mode): invisible until hotkey is pressed.
- Recording (Push-to-Talk): 112x36 obsidian pill with 11 crisp white live speech-reactive waveform bars.
- Recording (Hands-Free): 172x36 obsidian pill with circular Cancel (X) button, 11 live waveform bars, and red Stop button.
- Transcribing: 92x36 obsidian pill with smoothly undulating white wave dots.
- Status / Loading / Toast: auto-fitted sleek obsidian pill with crisp spinner or short message.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import math
import time
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .audio import NUM_BARS

user32 = ctypes.windll.user32

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000
WM_MOUSEACTIVATE = 0x0021
WM_NCHITTEST = 0x0084
HTTRANSPARENT = -1
MA_NOACTIVATE = 3


class _POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wt.DWORD),
    ]


class FlowPill(QWidget):
    """Non-focus-stealing, 60 FPS animated Wispr Flow floating pill with quick Paste/Copy last."""

    clicked_start = Signal()
    clicked_stop = Signal()
    clicked_cancel = Signal()
    clicked_paste_last = Signal()
    clicked_copy_last = Signal()
    clicked_tts_pause = Signal()
    clicked_tts_stop = Signal()
    clicked_tts_speed = Signal()
    right_clicked = Signal(object)  # global QPoint

    CANVAS_W = 420
    CANVAS_H = 88

    def __init__(self) -> None:
        super().__init__(None)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, False)
        self.setMouseTracking(True)
        self.setFixedSize(self.CANVAS_W, self.CANVAS_H)

        # Behavior settings
        self._hide_when_idle = False
        self._dock_edge = "bottom"
        self._follow_active_monitor = True
        self._hotkey_label = "Ctrl + Win"

        # Logical state: "idle" | "ptt" | "hands_free" | "transcribing" | "status"
        self._state = "idle"
        self._status_text = ""
        self._status_spinner = False
        self._toast_until = 0.0

        # Hover / button states
        self._hovered_pill = False
        self._hovered_btn: Optional[str] = None  # "cancel" | "stop" | "dictate" | "paste" | "copy" | "tts_pause" | "tts_speed" | "tts_stop"
        self._has_last_transcript = False
        self._last_snippet = ""
        self._tts_speed_label = "1.0×"

        # Smooth animated properties
        self._cur_w = 44.0
        self._cur_h = 10.0
        self._cur_alpha = 1.0
        self._tooltip_alpha = 0.0
        self._target_bars = [0.0] * NUM_BARS
        self._display_bars = [0.0] * NUM_BARS
        self._phase = 0.0
        self._last_tick = time.perf_counter()
        self._exstyle_applied = False

        # Computed hitboxes in local canvas coords
        self._pill_rect = QRectF()
        self._cancel_rect = QRectF()
        self._stop_rect = QRectF()
        self._idle_dictate_rect = QRectF()
        self._idle_paste_rect = QRectF()
        self._idle_copy_rect = QRectF()
        self._tts_pause_rect = QRectF()
        self._tts_speed_rect = QRectF()
        self._tts_stop_rect = QRectF()

        self._font_tip = QFont("Plus Jakarta Sans", 9)
        self._font_tip.setWeight(QFont.Weight.Medium)
        self._font_status = QFont("Plus Jakarta Sans", 9)
        self._font_status.setWeight(QFont.Weight.Medium)

        # 60 FPS animation loop (automatically sleeps when hidden/idle at rest)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        self.reposition()

    # --- Native Win32 No-Activate Handling ---

    def _apply_win32_no_activate(self) -> None:
        if self._exstyle_applied:
            return
        try:
            hwnd = int(self.winId())
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ex |= WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
            self._exstyle_applied = True
        except Exception:
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_win32_no_activate()

    def nativeEvent(self, eventType, message):
        # 1. Never steal foreground focus on click (WM_MOUSEACTIVATE -> MA_NOACTIVATE)
        # 2. Pass clicks/hover straight through transparent pixels outside the pill (WM_NCHITTEST -> HTTRANSPARENT)
        try:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = wt.MSG.from_address(int(message))
                if msg.message == WM_MOUSEACTIVATE:
                    return True, MA_NOACTIVATE
                if msg.message == WM_NCHITTEST:
                    lp = int(msg.lParam)
                    # Signed 16-bit screen coords from lParam
                    sx = ctypes.c_short(lp & 0xFFFF).value
                    sy = ctypes.c_short((lp >> 16) & 0xFFFF).value
                    dpr = self.devicePixelRatioF() or 1.0
                    local = self.mapFromGlobal(QPointF(sx / dpr, sy / dpr).toPoint())
                    margin = 7.0 if self._state == "idle" else 3.0
                    hit = self._pill_rect.adjusted(-margin, -margin, margin, margin)
                    if not hit.contains(QPointF(local)):
                        return True, HTTRANSPARENT
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    # --- Public Configuration & State API ---

    def configure(
        self,
        hide_when_idle: bool,
        dock_edge: str,
        follow_active_monitor: bool,
        hotkey_label: str,
    ) -> None:
        self._hide_when_idle = hide_when_idle
        self._dock_edge = dock_edge if dock_edge in ("bottom", "top") else "bottom"
        self._follow_active_monitor = follow_active_monitor
        self._hotkey_label = hotkey_label or "Ctrl + Win"
        self.reposition()
        self._ensure_visibility()
        self.update()

    def set_state(self, state: str, status_text: str = "", spinner: bool = False) -> None:
        self._state = state
        if state == "status":
            self._status_text = status_text
            self._status_spinner = spinner
            self._toast_until = 0.0
        elif state != "idle":
            self._toast_until = 0.0
            self.reposition()
        if state in ("idle", "transcribing", "status"):
            self._target_bars = [0.0] * NUM_BARS
        self._ensure_visibility()
        self.update()

    def show_toast(self, text: str, duration_s: float = 1.6) -> None:
        self._state = "status"
        self._status_text = text
        self._status_spinner = False
        self._toast_until = time.monotonic() + duration_s
        self.reposition()
        self._ensure_visibility()
        self.update()

    def set_last_transcript(self, text: str) -> None:
        cleaned = " ".join((text or "").splitlines()).strip()
        self._has_last_transcript = bool(cleaned)
        if len(cleaned) > 30:
            cleaned = cleaned[:29].rstrip() + "…"
        self._last_snippet = cleaned
        if self.isVisible():
            self.update()

    def set_tts_speed(self, speed: float) -> None:
        self._tts_speed_label = f"{speed:.2f}".rstrip("0").rstrip(".") + "×"
        if self.isVisible():
            self.update()

    def update_levels(self, bars: list[float]) -> None:
        if len(bars) == NUM_BARS:
            self._target_bars = bars

    def _wake_animation(self) -> None:
        self._last_tick = time.perf_counter()
        if not self._timer.isActive():
            self._timer.start(16)

    def _ensure_visibility(self) -> None:
        self._wake_animation()
        should_show = (self._state != "idle") or (not self._hide_when_idle)
        if should_show and not self.isVisible():
            self.reposition()
            self.show()
            self._apply_win32_no_activate()
            self.raise_()

    def reposition(self) -> None:
        """Position cleanly centered above taskbar on the active (or primary) monitor."""
        screen = None
        if self._follow_active_monitor:
            try:
                fg = user32.GetForegroundWindow()
                if fg:
                    rect = _RECT()
                    if user32.GetWindowRect(fg, ctypes.byref(rect)):
                        cx = (rect.left + rect.right) // 2
                        cy = (rect.top + rect.bottom) // 2
                        # Map physical pixel point via Qt screens
                        for s in QApplication.screens():
                            dpr = s.devicePixelRatio()
                            g = s.geometry()
                            if (
                                g.left() * dpr <= cx <= (g.right() + 1) * dpr
                                and g.top() * dpr <= cy <= (g.bottom() + 1) * dpr
                            ):
                                screen = s
                                break
            except Exception:
                screen = None

        if screen is None:
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return

        avail = screen.availableGeometry()
        x = avail.x() + (avail.width() - self.CANVAS_W) // 2
        if self._dock_edge == "top":
            y = avail.y() + 6
        else:
            # Place pill's bottom edge ~10px above taskbar
            y = avail.y() + avail.height() - self.CANVAS_H - 2
        self.move(x, y)

    # --- Geometry Helpers ---

    def _target_dimensions(self) -> tuple[float, float, float]:
        """Return (target_width, target_height, target_alpha)."""
        if self._state == "idle":
            if self._hide_when_idle:
                return 44.0, 10.0, 0.0
            if self._hovered_pill:
                if self._has_last_transcript:
                    return 146.0, 30.0, 1.0
                return 102.0, 28.0, 1.0
            return 44.0, 10.0, 0.90

        if self._state == "ptt":
            return 112.0, 36.0, 1.0

        if self._state == "hands_free":
            return 174.0, 36.0, 1.0

        if self._state in ("reading", "paused"):
            return 206.0, 36.0, 1.0

        if self._state == "transcribing":
            return 90.0, 36.0, 1.0

        if self._state == "status":
            fm = QFontMetrics(self._font_status)
            tw = fm.horizontalAdvance(self._status_text)
            extra = 46 if self._status_spinner else 32
            w = float(max(96, min(self.CANVAS_W - 24, tw + extra)))
            return w, 34.0, 1.0

        return 44.0, 10.0, 0.9

    def _update_hitboxes(self) -> None:
        cx = self.CANVAS_W / 2.0
        if self._dock_edge == "top":
            pill_y = 10.0
        else:
            pill_y = self.CANVAS_H - self._cur_h - 10.0
        self._pill_rect = QRectF(cx - self._cur_w / 2.0, pill_y, self._cur_w, self._cur_h)

        self._cancel_rect = QRectF()
        self._stop_rect = QRectF()
        self._idle_dictate_rect = QRectF()
        self._idle_paste_rect = QRectF()
        self._idle_copy_rect = QRectF()
        self._tts_pause_rect = QRectF()
        self._tts_speed_rect = QRectF()
        self._tts_stop_rect = QRectF()

        if self._state == "hands_free":
            btn_d = 24.0
            btn_y = pill_y + (self._cur_h - btn_d) / 2.0
            self._cancel_rect = QRectF(self._pill_rect.left() + 6.0, btn_y, btn_d, btn_d)
            self._stop_rect = QRectF(self._pill_rect.right() - 6.0 - btn_d, btn_y, btn_d, btn_d)
        elif self._state in ("reading", "paused"):
            btn_d = 24.0
            btn_y = pill_y + (self._cur_h - btn_d) / 2.0
            self._tts_pause_rect = QRectF(self._pill_rect.left() + 6.0, btn_y, btn_d, btn_d)
            self._tts_stop_rect = QRectF(self._pill_rect.right() - 6.0 - btn_d, btn_y, btn_d, btn_d)
            self._tts_speed_rect = QRectF(self._tts_stop_rect.left() - 40.0, btn_y + 1.0, 35.0, btn_d - 2.0)
        elif self._state == "idle" and self._has_last_transcript and self._cur_w > 110.0:
            btn_d = 22.0
            btn_y = pill_y + (self._cur_h - btn_d) / 2.0
            self._idle_copy_rect = QRectF(self._pill_rect.right() - 5.0 - btn_d, btn_y, btn_d, btn_d)
            self._idle_paste_rect = QRectF(self._idle_copy_rect.left() - 4.0 - btn_d, btn_y, btn_d, btn_d)
            self._idle_dictate_rect = QRectF(
                self._pill_rect.left() + 4.0,
                pill_y + 2.0,
                max(24.0, self._idle_paste_rect.left() - self._pill_rect.left() - 10.0),
                self._cur_h - 4.0,
            )

    # --- 60 FPS Animation Loop ---

    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.05, max(0.001, now - self._last_tick))
        self._last_tick = now
        self._phase += dt

        # Auto-expire toast messages
        if self._state == "status" and self._toast_until > 0 and time.monotonic() >= self._toast_until:
            self._toast_until = 0.0
            self._state = "idle"

        tw, th, ta = self._target_dimensions()
        speed = min(1.0, dt * 16.0)

        changed = False
        if abs(self._cur_w - tw) > 0.15 or abs(self._cur_h - th) > 0.15 or abs(self._cur_alpha - ta) > 0.008:
            self._cur_w += (tw - self._cur_w) * speed
            self._cur_h += (th - self._cur_h) * speed
            self._cur_alpha += (ta - self._cur_alpha) * min(1.0, dt * 14.0)
            changed = True
        else:
            self._cur_w = tw
            self._cur_h = th
            self._cur_alpha = ta

        # Hide window cleanly once faded out in auto-hide mode, and sleep timer (0.0% idle CPU!)
        if self._state == "idle" and self._hide_when_idle and self._cur_alpha <= 0.02:
            if self.isVisible():
                self.hide()
            self._timer.stop()
            return

        # Hover tooltip fade
        tip_target = 1.0 if (self._state == "idle" and self._hovered_pill and not self._hide_when_idle) else 0.0
        if abs(self._tooltip_alpha - tip_target) > 0.01:
            self._tooltip_alpha += (tip_target - self._tooltip_alpha) * min(1.0, dt * 14.0)
            changed = True
        else:
            self._tooltip_alpha = tip_target

        # Smooth waveform bars (fast attack, smooth silky decay)
        if self._state in ("ptt", "hands_free", "reading"):
            for i in range(NUM_BARS):
                tgt = self._target_bars[i]
                idle_ripple = 0.06 + 0.04 * math.sin(self._phase * 4.5 + i * 0.65)
                eff_tgt = max(idle_ripple, tgt)
                cur = self._display_bars[i]
                k = 0.44 if eff_tgt > cur else 0.18
                self._display_bars[i] = cur + (eff_tgt - cur) * min(1.0, k * (dt * 60.0))
            changed = True
        elif self._state in ("transcribing", "status", "paused"):
            changed = True

        self._update_hitboxes()
        if changed and self.isVisible():
            self.update()
        elif not changed and self._state == "idle":
            # Fully settled at rest -> pause 60fps loop until next hover or state change (0% idle CPU!)
            self._timer.stop()

    # --- Mouse Interactions ---

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        # Generous vertical hover margin on the slim 10px idle pill so it's effortless to hover
        hit = self._pill_rect.adjusted(-8, -8, 8, 8) if self._state == "idle" else self._pill_rect
        was_hov = self._hovered_pill
        was_btn = self._hovered_btn

        self._hovered_pill = hit.contains(pos)
        self._hovered_btn = None
        if self._state == "hands_free":
            if self._cancel_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "cancel"
            elif self._stop_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "stop"
        elif self._state in ("reading", "paused"):
            if self._tts_pause_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "tts_pause"
            elif self._tts_speed_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "tts_speed"
            elif self._tts_stop_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "tts_stop"
        elif self._state == "idle" and self._has_last_transcript and self._cur_w > 110.0:
            if self._idle_paste_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "paste"
            elif self._idle_copy_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self._hovered_btn = "copy"
            elif self._idle_dictate_rect.contains(pos):
                self._hovered_btn = "dictate"

        if self._hovered_pill:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.unsetCursor()

        if was_hov != self._hovered_pill or was_btn != self._hovered_btn:
            self._wake_animation()
            self.update()

    def leaveEvent(self, event) -> None:
        self._hovered_pill = False
        self._hovered_btn = None
        self.unsetCursor()
        self._wake_animation()
        self.update()

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        if event.button() == Qt.MouseButton.RightButton:
            if self._pill_rect.adjusted(-8, -8, 8, 8).contains(pos):
                self.right_clicked.emit(event.globalPosition().toPoint())
            return

        if event.button() != Qt.MouseButton.LeftButton:
            return

        if self._state == "idle":
            if self._has_last_transcript and self._cur_w > 110.0:
                if self._idle_paste_rect.adjusted(-2, -2, 2, 2).contains(pos):
                    self.clicked_paste_last.emit()
                    return
                if self._idle_copy_rect.adjusted(-2, -2, 2, 2).contains(pos):
                    self.clicked_copy_last.emit()
                    return
            if self._pill_rect.adjusted(-8, -8, 8, 8).contains(pos):
                self.clicked_start.emit()
        elif self._state == "hands_free":
            if self._cancel_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self.clicked_cancel.emit()
            elif self._stop_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self.clicked_stop.emit()
            elif self._pill_rect.contains(pos):
                # Clicking middle of pill in hands-free stops & transcribes
                self.clicked_stop.emit()
        elif self._state == "ptt":
            if self._pill_rect.contains(pos):
                self.clicked_stop.emit()
        elif self._state in ("reading", "paused"):
            if self._tts_pause_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self.clicked_tts_pause.emit()
            elif self._tts_speed_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self.clicked_tts_speed.emit()
            elif self._tts_stop_rect.adjusted(-2, -2, 2, 2).contains(pos):
                self.clicked_tts_stop.emit()
            elif self._pill_rect.contains(pos):
                self.clicked_tts_pause.emit()

    # --- Custom 60 FPS Vector Rendering ---

    def paintEvent(self, event) -> None:
        if self._cur_alpha <= 0.01:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setOpacity(self._cur_alpha)

        self._update_hitboxes()
        r = self._pill_rect
        radius = r.height() / 2.0

        # 1. Soft drop shadow beneath pill
        for spread, alpha in ((5.0, 26), (2.5, 44)):
            sr = r.adjusted(-spread, -spread + 2.5, spread, spread + 2.5)
            path = QPainterPath()
            path.addRoundedRect(sr, sr.height() / 2.0, sr.height() / 2.0)
            p.fillPath(path, QColor(0, 0, 0, alpha))

        # 2. Deep obsidian capsule fill + subtle hairline border
        pill_path = QPainterPath()
        pill_path.addRoundedRect(r, radius, radius)
        fill_alpha = 238 if self._state != "idle" else (232 if self._hovered_pill else 218)
        p.fillPath(pill_path, QColor(14, 14, 16, fill_alpha))

        border_alpha = 48 if self._state != "idle" else (58 if self._hovered_pill else 46)
        p.setPen(QPen(QColor(255, 255, 255, border_alpha), 1.0))
        p.drawPath(pill_path)

        # 3. State-specific content
        if self._state == "idle":
            if self._cur_h > 18.0:
                self._paint_idle_hover_dots(p, r)
            if self._tooltip_alpha > 0.02:
                self._paint_tooltip(p, r)

        elif self._state == "ptt":
            self._paint_waveform(p, r.center())

        elif self._state == "hands_free":
            self._paint_cancel_button(p, self._cancel_rect)
            self._paint_waveform(p, r.center())
            self._paint_stop_button(p, self._stop_rect)

        elif self._state in ("reading", "paused"):
            self._paint_tts_controls(p, r)

        elif self._state == "transcribing":
            self._paint_transcribing_dots(p, r.center())

        elif self._state == "status":
            self._paint_status(p, r)

        p.end()

    def _paint_idle_hover_dots(self, p: QPainter, r: QRectF) -> None:
        alpha = int(170 * min(1.0, (self._cur_h - 14.0) / 14.0))
        if alpha <= 2:
            return

        if self._has_last_transcript and self._cur_w > 110.0:
            # Left zone: 5 quiet equalizer dots (click to dictate)
            d_rect = self._idle_dictate_rect
            count = 5
            gap = 6.5
            total_w = (count - 1) * gap
            cx = d_rect.center().x()
            cy = r.center().y()
            p.setPen(Qt.PenStyle.NoPen)
            dot_a = int(min(245, alpha * (1.35 if self._hovered_btn == "dictate" else 0.92)))
            p.setBrush(QColor(255, 255, 255, dot_a))
            for i in range(count):
                p.drawEllipse(QPointF(cx - total_w / 2.0 + i * gap, cy), 1.65, 1.65)

            # Subtle vertical hairline divider before recovery buttons
            div_x = self._idle_paste_rect.left() - 5.5
            p.setPen(QPen(QColor(255, 255, 255, int(46 * (alpha / 170.0))), 1.0))
            p.drawLine(QPointF(div_x, r.top() + 7.0), QPointF(div_x, r.bottom() - 7.0))

            # Quick Paste Last button (pastes latest message straight into focused text box!)
            self._paint_idle_action_btn(p, self._idle_paste_rect, kind="paste", hovered=(self._hovered_btn == "paste"), fade=alpha / 170.0)
            # Quick Copy Last button (copies latest message to clipboard!)
            self._paint_idle_action_btn(p, self._idle_copy_rect, kind="copy", hovered=(self._hovered_btn == "copy"), fade=alpha / 170.0)
            return

        # Default (no prior transcript): 7 subtle quiet dots representing the dormant equalizer
        count = 7
        gap = 7.0
        total_w = (count - 1) * gap
        cx = r.center().x()
        cy = r.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, alpha))
        for i in range(count):
            x = cx - total_w / 2.0 + i * gap
            p.drawEllipse(QPointF(x, cy), 1.6, 1.6)

    def _paint_idle_action_btn(self, p: QPainter, br: QRectF, kind: str, hovered: bool, fade: float) -> None:
        p.save()
        p.setOpacity(self._cur_alpha * fade)
        if hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 38))
            p.drawEllipse(br)

        c = br.center()
        ic_color = QColor(255, 255, 255, 245) if hovered else QColor(196, 200, 212, 205)
        pen = QPen(ic_color, 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if kind == "paste":
            # Crisp clipboard-with-down-arrow (Paste Last)
            p.drawRoundedRect(QRectF(c.x() - 4.3, c.y() - 4.2, 8.6, 9.6), 1.8, 1.8)
            p.drawLine(QPointF(c.x() - 2.0, c.y() - 5.2), QPointF(c.x() + 2.0, c.y() - 5.2))
            p.drawLine(QPointF(c.x(), c.y() - 1.5), QPointF(c.x(), c.y() + 2.8))
            p.drawLine(QPointF(c.x() - 2.0, c.y() + 1.0), QPointF(c.x(), c.y() + 3.0))
            p.drawLine(QPointF(c.x() + 2.0, c.y() + 1.0), QPointF(c.x(), c.y() + 3.0))
        else:
            # Crisp twin squares (Copy Last)
            p.drawRoundedRect(QRectF(c.x() - 1.5, c.y() - 1.5, 6.0, 6.2), 1.3, 1.3)
            cp = QPainterPath()
            cp.moveTo(c.x() + 2.0, c.y() - 1.8)
            cp.lineTo(c.x() + 2.0, c.y() - 4.2)
            cp.lineTo(c.x() - 4.2, c.y() - 4.2)
            cp.lineTo(c.x() - 4.2, c.y() + 2.2)
            cp.lineTo(c.x() - 1.8, c.y() + 2.2)
            p.drawPath(cp)
        p.restore()

    def _paint_tooltip(self, p: QPainter, r: QRectF) -> None:
        p.save()
        p.setOpacity(self._cur_alpha * self._tooltip_alpha)
        p.setFont(self._font_tip)
        if self._hovered_btn == "paste":
            text = f'Paste last (Shift+Alt+Z) · “{self._last_snippet}”' if self._last_snippet else "Paste last (Shift+Alt+Z)"
        elif self._hovered_btn == "copy":
            text = f'Copy last (Shift+Alt+X) · “{self._last_snippet}”' if self._last_snippet else "Copy last (Shift+Alt+X)"
        else:
            text = f"Click or hold {self._hotkey_label} to dictate"
        fm = QFontMetrics(self._font_tip)
        tw = fm.horizontalAdvance(text)
        box_w = min(self.CANVAS_W - 12, tw + 22)
        box_h = 26
        bx = (self.CANVAS_W - box_w) / 2.0
        if self._dock_edge == "top":
            by = r.bottom() + 8.0
        else:
            by = r.top() - box_h - 8.0

        tr = QRectF(bx, by, box_w, box_h)
        tpath = QPainterPath()
        tpath.addRoundedRect(tr, 8.0, 8.0)
        p.fillPath(tpath, QColor(16, 16, 20, 244))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        p.drawPath(tpath)

        p.setPen(QColor(235, 235, 240, 240))
        elided = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(box_w - 16))
        p.drawText(tr, Qt.AlignmentFlag.AlignCenter, elided)
        p.restore()

    def _paint_waveform(self, p: QPainter, center: QPointF) -> None:
        bar_w = 2.6
        gap = 4.2
        total_w = NUM_BARS * bar_w + (NUM_BARS - 1) * gap
        start_x = center.x() - total_w / 2.0
        cy = center.y()
        min_h = 3.6
        max_h = 20.0

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(NUM_BARS):
            lvl = self._display_bars[i]
            bh = min_h + lvl * (max_h - min_h)
            x = start_x + i * (bar_w + gap)
            y = cy - bh / 2.0
            # Subtle brightness boost when louder
            alpha = int(185 + 70 * min(1.0, lvl * 1.4))
            p.setBrush(QColor(255, 255, 255, alpha))
            p.drawRoundedRect(QRectF(x, y, bar_w, bh), bar_w / 2.0, bar_w / 2.0)

    def _paint_cancel_button(self, p: QPainter, br: QRectF) -> None:
        hovered = self._hovered_btn == "cancel"
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(68, 32, 36, 245) if hovered else QColor(36, 36, 42, 240))
        p.drawEllipse(br)

        c = br.center()
        d = 3.8
        pen = QPen(QColor(252, 165, 165) if hovered else QColor(180, 180, 190), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
        p.drawLine(QPointF(c.x() + d, c.y() - d), QPointF(c.x() - d, c.y() + d))

    def _paint_stop_button(self, p: QPainter, br: QRectF) -> None:
        hovered = self._hovered_btn == "stop"
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(220, 38, 38, 255) if hovered else QColor(239, 68, 68, 245))
        p.drawEllipse(br)

        c = br.center()
        sq = 7.6
        p.setBrush(QColor(255, 255, 255, 248))
        p.drawRoundedRect(QRectF(c.x() - sq / 2.0, c.y() - sq / 2.0, sq, sq), 2.0, 2.0)

    def _paint_tts_controls(self, p: QPainter, r: QRectF) -> None:
        """Sleek obsidian Read-Aloud playback bar: Pause/Resume | Live Wave | Speed | Stop."""
        # 1. Left circular Pause / Resume button
        pr = self._tts_pause_rect
        hov_p = self._hovered_btn == "tts_pause"
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 248, 240, 44 if hov_p else 26))
        p.drawEllipse(pr)
        pc = pr.center()
        p.setBrush(QColor(252, 248, 242, 248))
        if self._state == "paused":
            tri = QPainterPath()
            tri.moveTo(pc.x() - 2.6, pc.y() - 4.4)
            tri.lineTo(pc.x() + 4.4, pc.y())
            tri.lineTo(pc.x() - 2.6, pc.y() + 4.4)
            tri.closeSubpath()
            p.drawPath(tri)
        else:
            p.drawRoundedRect(QRectF(pc.x() - 3.6, pc.y() - 4.2, 2.5, 8.4), 1.0, 1.0)
            p.drawRoundedRect(QRectF(pc.x() + 1.1, pc.y() - 4.2, 2.5, 8.4), 1.0, 1.0)

        # 2. Center live outgoing voice waveform (or calm dots when paused)
        wave_cx = (pr.right() + self._tts_speed_rect.left()) / 2.0
        wave_center = QPointF(wave_cx, r.center().y())
        if self._state == "paused":
            count = 7
            gap = 6.8
            tw = (count - 1) * gap
            p.setBrush(QColor(246, 240, 234, 130))
            for i in range(count):
                p.drawEllipse(QPointF(wave_cx - tw / 2.0 + i * gap, r.center().y()), 1.5, 1.5)
        else:
            self._paint_waveform(p, wave_center)

        # 3. Clickable speed pill chip (1.0x / 1.25x / 1.5x...)
        sr = self._tts_speed_rect
        hov_s = self._hovered_btn == "tts_speed"
        p.setBrush(QColor(255, 248, 240, 36 if hov_s else 16))
        p.setPen(QPen(QColor(255, 248, 240, 62 if hov_s else 28), 0.9))
        p.drawRoundedRect(sr, sr.height() / 2.0, sr.height() / 2.0)
        f = QFont("Plus Jakarta Sans", 7.8)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(252, 248, 242, 242 if hov_s else 205))
        p.drawText(sr, Qt.AlignmentFlag.AlignCenter, self._tts_speed_label)

        # 4. Far-right circular Stop (X) button
        self._paint_cancel_button(p, self._tts_stop_rect)

    def _paint_transcribing_dots(self, p: QPainter, center: QPointF) -> None:
        # 5 smoothly undulating white dots (Wispr Flow thinking indicator)
        count = 5
        gap = 8.5
        total_w = (count - 1) * gap
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(count):
            wave = 0.5 + 0.5 * math.sin(self._phase * 7.5 - i * 0.72)
            radius = 1.8 + 1.5 * wave
            alpha = int(95 + 160 * wave)
            x = center.x() - total_w / 2.0 + i * gap
            y = center.y() - 1.6 * math.sin(self._phase * 7.5 - i * 0.72)
            p.setBrush(QColor(255, 255, 255, alpha))
            p.drawEllipse(QPointF(x, y), radius, radius)

    def _paint_status(self, p: QPainter, r: QRectF) -> None:
        p.setFont(self._font_status)
        if self._status_spinner:
            # Tiny crisp spinner on the left
            sx = r.left() + 18.0
            sy = r.center().y()
            sr = 5.5
            pen = QPen(QColor(255, 255, 255, 55), 1.8)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(sx, sy), sr, sr)

            arc_pen = QPen(QColor(255, 255, 255, 235), 1.8)
            arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc_pen)
            start_deg = int((-self._phase * 320.0) % 360) * 16
            p.drawArc(QRectF(sx - sr, sy - sr, sr * 2, sr * 2), start_deg, 110 * 16)

            text_rect = QRectF(r.left() + 30.0, r.top(), r.width() - 38.0, r.height())
            p.setPen(QColor(235, 235, 240, 240))
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._status_text)
        else:
            p.setPen(QColor(235, 235, 240, 240))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._status_text)
