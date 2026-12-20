"""Soft Twilight Silk & Warm Frosted Pearl Glass primitives for Orate.

Gentle, cozy, non-technical material system:
- Outer Canvas (LiquidGlassShell): velvety warm twilight-cashmere base with dreamy
  moonlight-ivory and whisper-mist diffused blooms and soft 26px corners.
- Surfaces (GlassCard): pillowy warm frosted silk panels with whisper-soft pearl rims
  and serene tonal separation — zero harsh metallic bevels, zero tech-bro chrome.
- Controls (MechanicalKeycap / GlassSwitch / GlassMicMeter): tactile, rounded, warm
  frosted-pearl elements designed to feel calm and welcoming rather than industrial.
"""

from __future__ import annotations

import ctypes
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .fonts import FONT_BRAND, FONT_SANS


def enable_win_acrylic(hwnd: int) -> None:
    """Apply native Windows dark window frame attribute."""
    try:
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


class LiquidChromeLogo(QWidget):
    """Soft frosted-pearl pebble badge with 5 gentle warm-ivory voice bars."""

    def __init__(self, size: int = 30, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self.width())
        r = QRectF(0.8, 0.8, s - 1.6, s - 1.6)
        rad = s * 0.36

        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)

        bg = QLinearGradient(0, 0, s, s)
        bg.setColorAt(0.0, QColor(74, 68, 78, 225))
        bg.setColorAt(1.0, QColor(46, 42, 50, 235))
        p.fillPath(path, bg)

        p.save()
        p.setClipPath(path)
        sheen = QRadialGradient(QPointF(s * 0.30, s * 0.18), s * 0.72)
        sheen.setColorAt(0.0, QColor(255, 248, 240, 56))
        sheen.setColorAt(1.0, QColor(255, 248, 240, 0))
        p.fillRect(r, sheen)
        p.restore()

        p.setPen(QPen(QColor(255, 248, 240, 82), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

        heights = [0.24, 0.42, 0.56, 0.42, 0.24]
        bw = s * 0.088
        gap = s * 0.068
        tw = len(heights) * bw + (len(heights) - 1) * gap
        x0 = (s - tw) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(252, 247, 240, 242))
        for i, hf in enumerate(heights):
            bh = s * hf
            p.drawRoundedRect(QRectF(x0 + i * (bw + gap), (s - bh) / 2.0, bw, bh), bw / 2.0, bw / 2.0)
        p.end()


class LiquidChromeWordmark(QWidget):
    """Sculptural Instrument Serif Italic 'Orate' in soft warm moonlight pearl."""

    def __init__(self, text: str = "Orate", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._text = text
        self._font = QFont(FONT_BRAND, 26)
        self._font.setItalic(True)
        self._font.setWeight(QFont.Weight.Normal)
        fm = QFontMetrics(self._font)
        self.setFixedSize(fm.horizontalAdvance(text) + 14, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        path = QPainterPath()
        fm = QFontMetrics(self._font)
        baseline = (self.height() + fm.ascent() - fm.descent()) / 2.0 - 1.0
        path.addText(QPointF(2.0, baseline), self._font, self._text)

        p.save()
        p.translate(0.0, 1.2)
        p.fillPath(path, QColor(12, 10, 16, 110))
        p.restore()

        pearl = QLinearGradient(0, 4, self.width(), self.height() - 4)
        pearl.setColorAt(0.0, QColor(255, 252, 247, 255))
        pearl.setColorAt(0.55, QColor(242, 235, 228, 255))
        pearl.setColorAt(1.0, QColor(255, 250, 244, 255))
        p.fillPath(path, pearl)
        p.end()


class LiquidGlassShell(QWidget):
    """Velvety warm twilight-cashmere outer shell with soft moonlight & rose-mist clouds."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.2, 1.2, w - 2.4, h - 2.4)
        radius = 26.0

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

        # 1. Soft velvety twilight-cashmere base (warm, calm, zero cold black terminal feel)
        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.00, QColor(36, 34, 42, 252))
        base.setColorAt(0.45, QColor(27, 25, 31, 254))
        base.setColorAt(1.00, QColor(33, 30, 38, 253))
        p.fillRect(rect, base)

        # 2. Gentle warm candlelight-ivory & soft blush-mist ambient pools
        c1 = QRadialGradient(QPointF(w * 0.20, h * 0.12), w * 0.56)
        c1.setColorAt(0.0, QColor(255, 242, 230, 30))
        c1.setColorAt(0.55, QColor(245, 232, 224, 10))
        c1.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, c1)

        c2 = QRadialGradient(QPointF(w * 0.82, h * 0.22), w * 0.48)
        c2.setColorAt(0.0, QColor(232, 222, 244, 24))
        c2.setColorAt(0.60, QColor(215, 206, 228, 8))
        c2.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, c2)

        c3 = QRadialGradient(QPointF(w * 0.50, h * 0.88), w * 0.52)
        c3.setColorAt(0.0, QColor(252, 238, 228, 22))
        c3.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, c3)

        # 3. Delicate whisper-soft frosted pearl border
        p.setClipping(False)
        rim = QLinearGradient(0, 0, w, h)
        rim.setColorAt(0.0, QColor(255, 248, 240, 76))
        rim.setColorAt(0.5, QColor(240, 232, 226, 28))
        rim.setColorAt(1.0, QColor(255, 248, 240, 56))
        p.setPen(QPen(rim, 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(clip)
        p.end()


class GlassCard(QFrame):
    """Soft, pillowy warm frosted-silk panel with gentle translucent glow."""

    def __init__(
        self,
        radius: float = 20.0,
        emphasized: bool = False,
        hoverable: bool = False,
        dotted: bool = False,
        elevated_surface: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._radius = radius
        self._emphasized = emphasized
        self._hoverable = hoverable
        self._dotted = dotted
        self._elevated_surface = elevated_surface
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        if hoverable:
            self.setMouseTracking(True)

    def set_emphasized(self, emphasized: bool) -> None:
        self._emphasized = emphasized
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
        r = QRectF(0.8, 0.8, w - 1.6, h - 1.6)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)

        p.save()
        p.setClipPath(path)

        # Warm soft frosted-cashmere fill
        if self._elevated_surface:
            fill = QLinearGradient(0, 0, 0, h)
            fill.setColorAt(0.0, QColor(52, 48, 58, 224))
            fill.setColorAt(1.0, QColor(40, 37, 46, 232))
            p.fillRect(r, fill)
        else:
            lift = 10 if (self._hovered or self._emphasized) else 0
            fill = QLinearGradient(0, 0, w * 0.25, h)
            fill.setColorAt(0.0, QColor(50 + lift, 46 + lift, 56 + lift, 206))
            fill.setColorAt(1.0, QColor(38 + lift, 35 + lift, 44 + lift, 214))
            p.fillRect(r, fill)

        # Whisper-soft top warm ivory sheen
        sheen = QLinearGradient(0, 0, 0, min(52.0, h * 0.35))
        sheen.setColorAt(0.0, QColor(255, 248, 242, 28 if self._emphasized else 18))
        sheen.setColorAt(1.0, QColor(255, 248, 242, 0))
        p.fillRect(QRectF(r.left(), r.top(), r.width(), min(52.0, h * 0.35)), sheen)
        p.restore()

        # Soft pearl border
        bd_a = 92 if self._emphasized else (68 if self._hovered else 42)
        p.setPen(QPen(QColor(255, 248, 240, bd_a), 1.1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class MechanicalKeycap(QWidget):
    """Soft, pillowy frosted-pearl shortcut pebble chip (friendly, never harsh industrial)."""

    def __init__(self, label: str, large: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._label = label
        self._large = large
        self._font = QFont(FONT_SANS, 10 if large else 8.5)
        self._font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(self._font)
        tw = fm.horizontalAdvance(label)
        h = 38 if large else 27
        w = max(h + 10, tw + (28 if large else 20))
        self.setFixedSize(w, h)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        rad = h * 0.44
        rect = QRectF(0.8, 0.8, w - 1.6, h - 1.6)
        path = QPainterPath()
        path.addRoundedRect(rect, rad, rad)

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(255, 248, 242, 34))
        bg.setColorAt(1.0, QColor(255, 248, 242, 16))
        p.fillPath(path, bg)

        p.setPen(QPen(QColor(255, 248, 242, 58), 1.0))
        p.drawPath(path)

        p.setFont(self._font)
        p.setPen(QColor(248, 243, 237, 238))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._label)
        p.end()


class GlassSwitch(QWidget):
    """Soft warm-pearl pill toggle switch."""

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
        t = self._pos

        track_path = QPainterPath()
        track_path.addRoundedRect(tr, rad, rad)

        if t > 0.02:
            p.fillPath(track_path, QColor(255, 248, 240, int((38 if self._hovered else 24) * (1.0 - t))))
            p.fillPath(track_path, QColor(248, 241, 232, int(242 * t)))
        else:
            p.fillPath(track_path, QColor(255, 248, 240, 38 if self._hovered else 24))

        p.setPen(QPen(QColor(255, 248, 240, int(52 + 120 * t)), 1.0))
        p.drawPath(track_path)

        thumb_d = h - 6.0
        travel = w - thumb_d - 6.0
        tx = 3.0 + travel * t
        ty = 3.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(38, 35, 44) if t > 0.5 else QColor(248, 242, 236))
        p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        p.end()


class GlassSettingRow(QWidget):
    """Gentle settings row: soft label on left, warm pearl GlassSwitch on right."""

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
        lbl_t.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 9.4pt; font-weight: 500; color: #F7F2EC;')
        col.addWidget(lbl_t)
        if subtitle:
            lbl_s = QLabel(subtitle)
            lbl_s.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 8.1pt; color: #A69FA9;')
            lbl_s.setWordWrap(True)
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
    """Soft rounded warm-pearl audio meter."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(16)
        self._level = 0.0

    def set_level(self, lvl: float) -> None:
        self._level = max(0.0, min(1.0, lvl))
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        segs = 28
        gap = 4.0
        w = float(self.width())
        h = float(self.height())
        seg_w = max(2.5, (w - (segs - 1) * gap) / segs)
        active = int(round(self._level * segs))

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(segs):
            x = i * (seg_w + gap)
            bar_h = h * (0.38 if i >= active else 0.86)
            y = (h - bar_h) / 2.0
            if i < active:
                p.setBrush(QColor(248, 242, 234, 228))
            else:
                p.setBrush(QColor(255, 248, 240, 28))
            p.drawRoundedRect(QRectF(x, y, seg_w, bar_h), seg_w / 2.0, seg_w / 2.0)
        p.end()