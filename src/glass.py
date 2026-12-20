"""Heavy Liquid Metal & High-Contrast Smoked Crystal Glass primitives for Orate.

Two-layer monochrome material system:
- Outer Chassis (LiquidGlassShell): deep brushed gunmetal obsidian with bold diagonal
  liquid-mercury reflections and a machined multi-stop chrome outer bezel.
- Elevated Glass Surfaces (GlassCard / GlassTranscriptWell): distinctly lighter frosted
  silver-graphite crystal panels with thick specular glass meniscus, crisp metallic
  rims, and clear figure-ground separation from the dark chassis.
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

from .fonts import FONT_BRAND, FONT_MONO, FONT_SANS


def enable_win_acrylic(hwnd: int) -> None:
    """Apply native Windows dark window frame attribute."""
    try:
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


class LiquidChromeLogo(QWidget):
    """Machined liquid-chrome rounded badge with 5 polished silver waveform bars."""

    def __init__(self, size: int = 30, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = float(self.width())
        r = QRectF(0.8, 0.8, s - 1.6, s - 1.6)
        rad = s * 0.28

        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)

        # Brushed dark titanium tile fill
        bg = QLinearGradient(0, 0, s, s)
        bg.setColorAt(0.0, QColor(62, 65, 74))
        bg.setColorAt(0.45, QColor(24, 25, 30))
        bg.setColorAt(1.0, QColor(42, 45, 52))
        p.fillPath(path, bg)

        # Curved top crystal sheen
        p.save()
        p.setClipPath(path)
        sheen = QLinearGradient(0, 0, 0, s * 0.5)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 58))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(r, sheen)
        p.restore()

        # Polished chrome rim
        rim = QLinearGradient(0, 0, s, s)
        rim.setColorAt(0.0, QColor(255, 255, 255, 195))
        rim.setColorAt(0.5, QColor(180, 186, 198, 70))
        rim.setColorAt(1.0, QColor(255, 255, 255, 140))
        p.setPen(QPen(rim, 1.15))
        p.drawPath(path)

        # 5 liquid-silver waveform bars
        heights = [0.24, 0.44, 0.60, 0.44, 0.24]
        bw = s * 0.088
        gap = s * 0.068
        tw = len(heights) * bw + (len(heights) - 1) * gap
        x0 = (s - tw) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        bar_grad = QLinearGradient(0, s * 0.2, 0, s * 0.8)
        bar_grad.setColorAt(0.0, QColor(255, 255, 255))
        bar_grad.setColorAt(1.0, QColor(200, 206, 218))
        p.setBrush(bar_grad)
        for i, hf in enumerate(heights):
            bh = s * hf
            p.drawRoundedRect(QRectF(x0 + i * (bw + gap), (s - bh) / 2.0, bw, bh), bw / 2.0, bw / 2.0)
        p.end()


class LiquidChromeWordmark(QWidget):
    """Sculptural Instrument Serif Italic 'Orate' cast in brushed liquid chrome silver."""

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
        p.translate(0.0, 1.5)
        p.fillPath(path, QColor(0, 0, 0, 170))
        p.restore()

        chrome = QLinearGradient(0, 4, self.width(), self.height() - 4)
        chrome.setColorAt(0.0, QColor(255, 255, 255, 255))
        chrome.setColorAt(0.28, QColor(206, 212, 224, 255))
        chrome.setColorAt(0.52, QColor(255, 255, 255, 255))
        chrome.setColorAt(0.78, QColor(162, 169, 182, 255))
        chrome.setColorAt(1.0, QColor(242, 245, 250, 255))
        p.fillPath(path, chrome)
        p.end()


class LiquidGlassShell(QWidget):
    """Deep machined liquid-gunmetal outer chassis with sweeping chrome reflections."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        rect = QRectF(1.2, 1.2, w - 2.4, h - 2.4)
        radius = 22.0

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

        # 1. Deep liquid obsidian-gunmetal base
        base = QLinearGradient(0, 0, w, h)
        base.setColorAt(0.0, QColor(16, 17, 21, 252))
        base.setColorAt(0.42, QColor(8, 9, 11, 254))
        base.setColorAt(0.78, QColor(13, 14, 18, 253))
        base.setColorAt(1.0, QColor(7, 8, 10, 254))
        p.fillRect(rect, base)

        # 2. Bold brushed liquid-mercury ambient pools
        m1 = QRadialGradient(QPointF(w * 0.12, h * 0.03), w * 0.48)
        m1.setColorAt(0.0, QColor(255, 255, 255, 58))
        m1.setColorAt(0.42, QColor(210, 218, 232, 22))
        m1.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, m1)

        m2 = QRadialGradient(QPointF(w * 0.88, h * 0.08), w * 0.40)
        m2.setColorAt(0.0, QColor(240, 245, 255, 42))
        m2.setColorAt(0.50, QColor(180, 188, 204, 14))
        m2.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, m2)

        m3 = QRadialGradient(QPointF(w * 0.82, h * 0.96), w * 0.44)
        m3.setColorAt(0.0, QColor(225, 232, 245, 34))
        m3.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(rect, m3)

        # 3. Diagonal liquid-crystal sheen sweep across top plane
        streak = QPainterPath()
        streak.moveTo(0, 0)
        streak.lineTo(w * 0.72, 0)
        streak.cubicTo(w * 0.54, h * 0.16, w * 0.24, h * 0.18, 0, h * 0.28)
        streak.closeSubpath()
        sg = QLinearGradient(0, 0, w * 0.48, h * 0.25)
        sg.setColorAt(0.0, QColor(255, 255, 255, 28))
        sg.setColorAt(0.6, QColor(255, 255, 255, 8))
        sg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(streak, sg)

        # 4. Crisp outer liquid-chrome bevel frame
        p.setClipping(False)
        inner_r = rect.adjusted(1.5, 1.5, -1.5, -1.5)
        inner_path = QPainterPath()
        inner_path.addRoundedRect(inner_r, radius - 1.5, radius - 1.5)
        p.setPen(QPen(QColor(0, 0, 0, 165), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(inner_path)

        rim = QLinearGradient(0, 0, w, h)
        rim.setColorAt(0.0, QColor(255, 255, 255, 175))
        rim.setColorAt(0.24, QColor(210, 216, 228, 72))
        rim.setColorAt(0.52, QColor(255, 255, 255, 32))
        rim.setColorAt(0.80, QColor(232, 238, 248, 92))
        rim.setColorAt(1.0, QColor(255, 255, 255, 138))
        p.setPen(QPen(rim, 1.5))
        p.drawPath(clip)
        p.end()


class GlassCard(QFrame):
    """Distinctly elevated frosted silver-graphite Liquid Glass panel with heavy chrome rim.

    Visibly differentiated in tone from the deep gunmetal outer chassis so content chambers
    stand out cleanly without needing extra boxes or buttons.
    """

    def __init__(
        self,
        radius: float = 18.0,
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

        # 1. Distinctly separated frosted smoked-silver/graphite glass body
        if self._elevated_surface:
            # Elevated smoked-silver crystal chamber (clearly lighter than the #090A0C outer chassis!)
            fill = QLinearGradient(0, 0, w * 0.35, h)
            fill.setColorAt(0.0, QColor(36, 39, 46, 232))
            fill.setColorAt(0.35, QColor(26, 28, 34, 236))
            fill.setColorAt(0.82, QColor(22, 24, 29, 240))
            fill.setColorAt(1.0, QColor(31, 34, 41, 236))
            p.fillRect(r, fill)
        else:
            boost = 1.35 if (self._hovered or self._emphasized) else 1.0
            fill = QLinearGradient(0, 0, w * 0.25, h)
            fill.setColorAt(0.0, QColor(42, 45, 54, min(245, int(195 * boost))))
            fill.setColorAt(0.40, QColor(25, 27, 33, min(245, int(190 * boost))))
            fill.setColorAt(0.80, QColor(20, 22, 27, min(245, int(195 * boost))))
            fill.setColorAt(1.0, QColor(34, 37, 45, min(245, int(200 * boost))))
            p.fillRect(r, fill)

        # 2. Curved liquid-glass upper specular meniscus reflection
        meniscus = QPainterPath()
        meniscus.moveTo(0, 0)
        meniscus.lineTo(w, 0)
        meniscus.lineTo(w, min(38.0, h * 0.28))
        meniscus.cubicTo(w * 0.64, min(18.0, h * 0.14), w * 0.36, min(46.0, h * 0.34), 0, min(28.0, h * 0.22))
        meniscus.closeSubpath()
        mg = QLinearGradient(0, 0, 0, min(48.0, h * 0.35))
        mg.setColorAt(0.0, QColor(255, 255, 255, 58 if self._emphasized else 40))
        mg.setColorAt(0.55, QColor(255, 255, 255, 16 if self._emphasized else 11))
        mg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillPath(meniscus, mg)

        # 3. Diagonal brushed liquid-platinum sheen in corner
        rg = QRadialGradient(QPointF(w * 0.10, h * 0.05), max(w, h) * 0.62)
        rg.setColorAt(0.0, QColor(255, 255, 255, 36 if self._emphasized else 22))
        rg.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(r, rg)

        if self._dotted:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 18))
            for y in range(12, int(h), 14):
                for x in range(12, int(w), 14):
                    p.drawEllipse(QPointF(x, y), 0.7, 0.7)

        # 4. Crisp top crystal bevel highlight + deep bottom glass shadow
        p.setPen(QPen(QColor(255, 255, 255, 118 if (self._hovered or self._emphasized) else 76), 1.0))
        p.drawLine(QPointF(self._radius, 1.8), QPointF(w - self._radius, 1.8))
        p.setPen(QPen(QColor(0, 0, 0, 145), 1.5))
        p.drawLine(QPointF(self._radius, h - 2.0), QPointF(w - self._radius, h - 2.0))
        p.restore()

        # 5. Polished liquid-chrome multi-stop metallic rim
        rim = QLinearGradient(0, 0, w, h)
        if self._emphasized:
            rim.setColorAt(0.0, QColor(255, 255, 255, 235))
            rim.setColorAt(0.30, QColor(210, 216, 228, 108))
            rim.setColorAt(0.65, QColor(255, 255, 255, 68))
            rim.setColorAt(1.0, QColor(255, 255, 255, 175))
        elif self._hovered:
            rim.setColorAt(0.0, QColor(255, 255, 255, 185))
            rim.setColorAt(0.35, QColor(205, 212, 224, 78))
            rim.setColorAt(0.70, QColor(255, 255, 255, 50))
            rim.setColorAt(1.0, QColor(255, 255, 255, 130))
        else:
            rim.setColorAt(0.0, QColor(255, 255, 255, 145))
            rim.setColorAt(0.30, QColor(205, 212, 224, 54))
            rim.setColorAt(0.68, QColor(255, 255, 255, 34))
            rim.setColorAt(1.0, QColor(255, 255, 255, 98))

        p.setPen(QPen(rim, 1.3 if self._emphasized else 1.15))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.end()


class MechanicalKeycap(QWidget):
    """Machined liquid-titanium 3D physical keyboard keycap with chrome bevel & specular dish."""

    def __init__(self, label: str, large: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._label = label
        self._large = large
        self._font = QFont(FONT_MONO, 11 if large else 8)
        self._font.setWeight(QFont.Weight.DemiBold)
        fm = QFontMetrics(self._font)
        tw = fm.horizontalAdvance(label)
        h = 46 if large else 29
        w = max(h + 12, tw + (32 if large else 20))
        self.setFixedSize(w, h)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = float(self.width()), float(self.height())
        rad = 11.0 if self._large else 7.0

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawRoundedRect(QRectF(1.5, 3.0, w - 3.0, h - 2.0), rad, rad)

        outer = QRectF(0.8, 0.8, w - 1.6, h - 2.6)
        op = QPainterPath()
        op.addRoundedRect(outer, rad, rad)
        skirt = QLinearGradient(0, 0, w, h)
        skirt.setColorAt(0.0, QColor(102, 107, 118))
        skirt.setColorAt(0.45, QColor(36, 39, 46))
        skirt.setColorAt(1.0, QColor(20, 21, 25))
        p.fillPath(op, skirt)

        skirt_rim = QLinearGradient(0, 0, w, h)
        skirt_rim.setColorAt(0.0, QColor(255, 255, 255, 165))
        skirt_rim.setColorAt(0.5, QColor(255, 255, 255, 50))
        skirt_rim.setColorAt(1.0, QColor(255, 255, 255, 108))
        p.setPen(QPen(skirt_rim, 1.1))
        p.drawPath(op)

        lip_b = 6.0 if self._large else 3.5
        lip_s = 3.2 if self._large else 2.2
        top_r = QRectF(lip_s, 2.2, w - lip_s * 2.0, h - lip_b - 3.2)
        tp = QPainterPath()
        tp.addRoundedRect(top_r, rad - 2.5, rad - 2.5)
        top_grad = QLinearGradient(0, top_r.top(), w * 0.4, top_r.bottom())
        top_grad.setColorAt(0.0, QColor(116, 121, 134))
        top_grad.setColorAt(0.35, QColor(56, 60, 69))
        top_grad.setColorAt(0.85, QColor(36, 39, 46))
        top_grad.setColorAt(1.0, QColor(72, 76, 86))
        p.fillPath(tp, top_grad)

        rim_top = QLinearGradient(0, top_r.top(), 0, top_r.bottom())
        rim_top.setColorAt(0.0, QColor(255, 255, 255, 185))
        rim_top.setColorAt(0.5, QColor(255, 255, 255, 42))
        rim_top.setColorAt(1.0, QColor(255, 255, 255, 72))
        p.setPen(QPen(rim_top, 1.0))
        p.drawPath(tp)

        p.setFont(self._font)
        p.setPen(QColor(255, 255, 255, 250))
        p.drawText(top_r, Qt.AlignmentFlag.AlignCenter, self._label)
        p.end()


class GlassSwitch(QWidget):
    """Liquid-chrome monochrome pill toggle switch."""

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
            chrome = QLinearGradient(0, 0, 0, h)
            chrome.setColorAt(0.0, QColor(255, 255, 255, int(250 * t)))
            chrome.setColorAt(0.55, QColor(214, 220, 230, int(248 * t)))
            chrome.setColorAt(1.0, QColor(244, 246, 250, int(250 * t)))
            p.fillPath(track_path, QColor(255, 255, 255, int((44 if self._hovered else 30) * (1.0 - t))))
            p.fillPath(track_path, chrome)
        else:
            p.fillPath(track_path, QColor(255, 255, 255, 44 if self._hovered else 30))

        p.setPen(QPen(QColor(255, 255, 255, int(82 + 125 * t)), 1.05))
        p.drawPath(track_path)

        thumb_d = h - 6.0
        travel = w - thumb_d - 6.0
        tx = 3.0 + travel * t
        ty = 3.0

        p.setPen(Qt.PenStyle.NoPen)
        if t > 0.5:
            tg = QLinearGradient(tx, ty, tx, ty + thumb_d)
            tg.setColorAt(0.0, QColor(42, 44, 52))
            tg.setColorAt(1.0, QColor(12, 13, 16))
        else:
            tg = QLinearGradient(tx, ty, tx, ty + thumb_d)
            tg.setColorAt(0.0, QColor(255, 255, 255))
            tg.setColorAt(1.0, QColor(196, 202, 214))
        p.setBrush(tg)
        p.drawEllipse(QRectF(tx, ty, thumb_d, thumb_d))
        p.end()


class GlassSettingRow(QWidget):
    """Clean monochrome settings row: label on left, liquid-chrome GlassSwitch on right."""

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
        lbl_t.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 9.4pt; font-weight: 500; color: #F4F5F8;')
        col.addWidget(lbl_t)
        if subtitle:
            lbl_s = QLabel(subtitle)
            lbl_s.setStyleSheet(f'font-family: "{FONT_SANS}"; font-size: 8.1pt; color: #8A909E;')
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
    """32-segment liquid-silver hardware audio meter."""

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
        segs = 32
        gap = 3.5
        w = float(self.width())
        h = float(self.height())
        seg_w = max(2.0, (w - (segs - 1) * gap) / segs)
        active = int(round(self._level * segs))

        p.setPen(Qt.PenStyle.NoPen)
        for i in range(segs):
            x = i * (seg_w + gap)
            bar_h = h * (0.42 if i >= active else 0.92)
            y = (h - bar_h) / 2.0
            if i < active:
                frac = i / max(1, segs - 1)
                g = QLinearGradient(x, y, x, y + bar_h)
                g.setColorAt(0.0, QColor(255, 255, 255, int(205 + 50 * frac)))
                g.setColorAt(1.0, QColor(186, 192, 206, int(195 + 50 * frac)))
                p.setBrush(g)
            else:
                p.setBrush(QColor(255, 255, 255, 32))
            p.drawRoundedRect(QRectF(x, y, seg_w, bar_h), seg_w / 2.0, seg_w / 2.0)
        p.end()
