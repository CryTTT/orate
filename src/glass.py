"""Liquid Glass UI primitives for Orate (frosted refraction, specular rims, animated switches)."""

from __future__ import annotations

import ctypes
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


def enable_win_acrylic(hwnd: int) -> None:
    """Apply subtle Windows 10/11 translucent blur-behind while keeping rounded corners clean."""
    try:
        # Windows 11 rounded corners + dark mode attribute
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


class LiquidGlassShell(QWidget):
    """Outer rounded-20px Liquid Glass window canvas with ambient aurora light & specular rim."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        radius = 20.0

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

        # 1. Deep smoked liquid obsidian-slate glass base
        base_grad = QLinearGradient(0, 0, w, h)
        base_grad.setColorAt(0.0, QColor(14, 16, 24, 242))
        base_grad.setColorAt(0.5, QColor(11, 13, 19, 245))
        base_grad.setColorAt(1.0, QColor(12, 16, 22, 244))
        p.fillRect(rect, base_grad)

        # 2. Subtle ambient liquid-light aurora refractions behind the frosted glass
        # Top-right cool sapphire/cyan light
        g1 = QRadialGradient(QPointF(w * 0.84, h * 0.10), w * 0.48)
        g1.setColorAt(0.0, QColor(56, 189, 248, 34))
        g1.setColorAt(0.45, QColor(99, 102, 241, 18))
        g1.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, g1)

        # Bottom-left emerald privacy radiance
        g2 = QRadialGradient(QPointF(w * 0.12, h * 0.88), w * 0.42)
        g2.setColorAt(0.0, QColor(16, 185, 129, 40))
        g2.setColorAt(0.5, QColor(20, 184, 166, 16))
        g2.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, g2)

        # Upper-left soft violet-ice specular mist
        g3 = QRadialGradient(QPointF(w * 0.22, h * 0.08), w * 0.36)
        g3.setColorAt(0.0, QColor(139, 92, 246, 26))
        g3.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, g3)

        # 3. Top glass light sheen (gives curved frosted-glass depth)
        sheen = QLinearGradient(0, 0, 0, h * 0.22)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 18))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)

        # 4. Crisp top-lit Liquid Glass specular outer border
        p.setClipping(False)
        rim = QLinearGradient(0, 0, 0, h)
        rim.setColorAt(0.0, QColor(255, 255, 255, 76))
        rim.setColorAt(0.35, QColor(255, 255, 255, 26))
        rim.setColorAt(1.0, QColor(255, 255, 255, 18))
        p.setPen(QPen(rim, 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(clip)
        p.end()


class GlassCard(QFrame):
    """Frosted Liquid Glass container with specular top-edge sheen and hover illumination."""

    def __init__(
        self,
        radius: float = 16.0,
        accent: str = "none",  # "none" | "emerald" | "cyan" | "indigo" | "amber"
        hoverable: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._radius = radius
        self._accent = accent
        self._hoverable = hoverable
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        if hoverable:
            self.setMouseTracking(True)

    def set_accent(self, accent: str) -> None:
        self._accent = accent
        self.update()

    def enterEvent(self, event) -> None:
        if self._hoverable:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hoverable:
            self._hovered = False
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        r = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)

        p.save()
        p.setClipPath(path)

        # Frosted translucent glass fill
        fill_alpha = 20 if self._hovered else 12
        base = QLinearGradient(0, 0, 0, h)
        base.setColorAt(0.0, QColor(255, 255, 255, fill_alpha + 8))
        base.setColorAt(0.45, QColor(255, 255, 255, fill_alpha))
        base.setColorAt(1.0, QColor(255, 255, 255, max(6, fill_alpha - 4)))
        p.fillRect(r, base)

        # Optional liquid accent glow inside glass
        accent_map = {
            "emerald": (QColor(16, 185, 129, 54), QColor(52, 211, 153, 130)),
            "cyan": (QColor(56, 189, 248, 42), QColor(125, 211, 252, 105)),
            "indigo": (QColor(129, 140, 248, 44), QColor(165, 180, 252, 110)),
            "amber": (QColor(251, 191, 36, 36), QColor(253, 224, 71, 95)),
        }
        if self._accent in accent_map:
            glow_c, _ = accent_map[self._accent]
            rg = QRadialGradient(QPointF(w * 0.14, h * 0.12), max(w, h) * 0.75)
            rg.setColorAt(0.0, glow_c)
            rg.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.fillRect(r, rg)

        # Top hairline inner gloss reflection
        gloss = QLinearGradient(0, 0, 0, min(26.0, h * 0.45))
        gloss.setColorAt(0.0, QColor(255, 255, 255, 24 if self._hovered else 16))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(r, gloss)
        p.restore()

        # Specular gradient glass rim
        rim = QLinearGradient(0, 0, 0, h)
        if self._accent in accent_map:
            _, rim_c = accent_map[self._accent]
            rim.setColorAt(0.0, rim_c)
            rim.setColorAt(1.0, QColor(rim_c.red(), rim_c.green(), rim_c.blue(), 36))
        else:
            top_a = 88 if self._hovered else 54
            bot_a = 28 if self._hovered else 16
            rim.setColorAt(0.0, QColor(255, 255, 255, top_a))
            rim.setColorAt(0.5, QColor(255, 255, 255, int((top_a + bot_a) * 0.45)))
            rim.setColorAt(1.0, QColor(255, 255, 255, bot_a))

        p.setPen(QPen(rim, 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class GlassSwitch(QWidget):
    """Smooth animated Apple/Liquid Glass pill toggle switch."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._hovered = False
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._anim = QTimer(self)
        self._anim.setInterval(14)
        self._anim.timeout.connect(self._step)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        checked = bool(checked)
        if self._checked == checked:
            return
        self._checked = checked
        if not self.isVisible():
            self._pos = 1.0 if checked else 0.0
            self.update()
        else:
            self._anim.start()
        if not self.signalsBlocked():
            self.toggled.emit(self._checked)

    def _step(self) -> None:
        target = 1.0 if self._checked else 0.0
        diff = target - self._pos
        if abs(diff) < 0.02:
            self._pos = target
            self._anim.stop()
        else:
            self._pos += diff * 0.34
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        tr = QRectF(1.0, 1.0, w - 2.0, h - 2.0)
        rad = tr.height() / 2.0

        # Track color interpolates smoothly between frosted dark glass and luminous emerald
        t = self._pos
        track_path = QPainterPath()
        track_path.addRoundedRect(tr, rad, rad)

        if t > 0.01:
            g = QLinearGradient(0, 0, w, h)
            g.setColorAt(0.0, QColor(16, 185, 129, int(235 * t)))
            g.setColorAt(1.0, QColor(52, 211, 153, int(245 * t)))
            p.fillPath(track_path, QColor(255, 255, 255, int((28 if self._hovered else 20) * (1.0 - t))))
            p.fillPath(track_path, g)
        else:
            p.fillPath(track_path, QColor(255, 255, 255, 32 if self._hovered else 22))

        border_c = QColor(
            int(255 * (1 - t) + 110 * t),
            int(255 * (1 - t) + 231 * t),
            int(255 * (1 - t) + 183 * t),
            int(58 + 55 * t),
        )
        p.setPen(QPen(border_c, 1.0))
        p.drawPath(track_path)

        # Sliding glass thumb with soft drop shadow & specular top highlight
        thumb_d = h - 6.0
        travel = w - thumb_d - 6.0
        tx = 3.0 + travel * t
        ty = 3.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 55))
        p.drawEllipse(QRectF(tx, ty + 1.0, thumb_d, thumb_d))

        thumb_grad = QLinearGradient(tx, ty, tx, ty + thumb_d)
        thumb_grad.setColorAt(0.0, QColor(255, 255, 255, 252))
        thumb_grad.setColorAt(1.0, QColor(228, 232, 240, 245))
        p.setBrush(thumb_grad)
        p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        p.end()


class GlassSettingRow(QWidget):
    """Clean macOS/VisionOS settings row: label + subtitle on left, GlassSwitch on right."""

    toggled = Signal(bool)

    def __init__(self, title: str, subtitle: str = "", checked: bool = False) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(12)

        col = QVBoxLayout()
        col.setSpacing(1)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("font-size: 9.6pt; font-weight: 500; color: #F1F5F9;")
        col.addWidget(lbl_t)
        if subtitle:
            lbl_s = QLabel(subtitle)
            lbl_s.setStyleSheet("font-size: 8.3pt; color: #8B95A7;")
            col.addWidget(lbl_s)
        lay.addLayout(col, 1)

        self.switch = GlassSwitch(checked=checked)
        self.switch.toggled.connect(self.toggled.emit)
        lay.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignVCenter)

    def isChecked(self) -> bool:
        return self.switch.isChecked()

    def setChecked(self, checked: bool) -> None:
        self.switch.setChecked(checked)

    def blockSignals(self, block: bool) -> bool:
        self.switch.blockSignals(block)
        return super().blockSignals(block)


class GlassMicMeter(QWidget):
    """28-segment luminous liquid-glass live microphone meter."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(14)
        self._level = 0.0

    def set_level(self, lvl: float) -> None:
        self._level = max(0.0, min(1.0, lvl))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        segs = 32
        gap = 3.5
        w = float(self.width())
        h = float(self.height())
        seg_w = max(2.0, (w - (segs - 1) * gap) / segs)
        active = int(round(self._level * segs))

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(segs):
            x = i * (seg_w + gap)
            bar_h = h * (0.55 if i >= active else 0.85)
            y = (h - bar_h) / 2.0
            if i < active:
                frac = i / max(1, segs - 1)
                if frac < 0.62:
                    c = QColor(52, 211, 153, 235)
                elif frac < 0.84:
                    c = QColor(56, 189, 248, 235)
                else:
                    c = QColor(248, 113, 113, 240)
            else:
                c = QColor(255, 255, 255, 22)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(x, y, seg_w, bar_h), seg_w / 2.0, seg_w / 2.0)
        p.end()
