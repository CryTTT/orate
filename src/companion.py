"""Sweet, Soft Moonlight Sanctuary & 8-Frame Studio-3D Shima Enaga Companion for Orate.

Uses 8 pixel-locked studio-rendered 3D monochrome RGBA sprite frames
(idle, happy, sleepy, wink, think, peek_right, listen, hop) inside a serene,
non-technical warm twilight sanctuary:
- Soft breathing warm-pearl moonlight halo (zero tech-bro HUD circles or ticks!)
- Gentle drifting snow-fairy bokeh motes floating softly through warm twilight air
- Silky feathered water-like voice ripples blooming outward as you speak
- Natural blinking (sleepy frame), cozy drowsy idle mode after ~16s of quiet,
  playful wink/hop/happy/listen pokes, petting (^ ^ smile + floating soft hearts),
  right-click feather-ruffle vibration, double-click dictation, and live voice-synced
  singing & wing fluttering
- Glides softly up to rest right above the Transcript Drawer when you pull it open
- Zero CPU when hidden in system tray; cleanly resets transient physics on show/hide.
"""

from __future__ import annotations

import math
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from .fonts import FONT_SANS


def _avatar_asset_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "assets" / "avatar"
        if p.exists():
            return p
    return Path(__file__).resolve().parent.parent / "assets" / "avatar"


@dataclass
class _SoftRipple:
    born_at: float
    duration: float
    start_r: float
    end_r: float
    alpha: float


@dataclass
class _FloatParticle:
    x: float
    y: float
    vx: float
    vy: float
    born_at: float
    life: float
    size: float
    kind: str  # "spark" | "heart" | "note"


@dataclass
class _BokehMote:
    nx: float  # normalized -1..1 around center
    ny: float  # normalized -1..1
    vy: float  # gentle upward drift
    radius: float
    phase: float
    alpha: float


class LiquidCompanionStage(QWidget):
    """Soft, cozy 60fps 8-frame 3D Shima Enaga Companion inside a serene moonlight sanctuary."""

    clicked_dictate = Signal()
    toggled_ambient_ear = Signal(bool)

    _FRAMES = ("idle", "happy", "sleepy", "wink", "think", "peek_right", "listen", "hop")

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumHeight(255)

        # Load all 8 pixel-locked 512x512 studio-3D RGBA frames
        self._pixmaps: dict[str, QPixmap] = {}
        asset_dir = _avatar_asset_dir()
        for name in self._FRAMES:
            fp = asset_dir / f"{name}.png"
            if fp.exists():
                pm = QPixmap(str(fp))
                if not pm.isNull():
                    self._pixmaps[name] = pm

        self._weights: dict[str, float] = {k: (1.0 if k == "idle" else 0.0) for k in self._FRAMES}

        # External live state: "idle" | "ptt" | "hands_free" | "transcribing"
        self._state: str = "idle"
        self._model_tag: str = ""
        self._ambient_ear: bool = False
        self._drawer_ratio: float = 0.0

        # Live 11-band audio levels (0..1)
        self._target_bars: list[float] = [0.0] * 11
        self._bars: list[float] = [0.0] * 11
        self._energy: float = 0.0

        # Cursor tracking & soft parallax
        self._look_x: float = 0.0
        self._look_y: float = 0.0
        self._mouse_local: QPointF = QPointF(-9999.0, -9999.0)
        self._hover_body: bool = False
        self._hover_ear_btn: bool = False
        self._ear_btn_rect: QRectF = QRectF()

        # Gentle spring physics (strictly clamped + reset on show/hide)
        self._hop_y: float = 0.0
        self._hop_vy: float = 0.0
        self._squish: float = 0.0
        self._squish_v: float = 0.0
        self._tilt_deg: float = 0.0
        self._ruffle_until: float = 0.0

        # Organic life timers (blinking, curious tilts, cozy sleepy mode!)
        self._now: float = time.monotonic()
        self._phase: float = 0.0
        self._next_blink_at: float = self._now + 2.5
        self._blink_until: float = 0.0
        self._next_idle_quirk_at: float = self._now + 5.5
        self._idle_quirk_frame: str = "idle"
        self._idle_quirk_until: float = 0.0
        self._last_activity_at: float = self._now
        self._last_cursor_screen: QPointF = QPointF(0.0, 0.0)
        self._last_startle_at: float = 0.0

        # Playful reactions: "none" | "happy" | "pet" | "hop" | "listen" | "think" | "wink"
        self._reaction: str = "none"
        self._reaction_until: float = 0.0
        self._poke_index: int = 0
        self._pet_accumulator: float = 0.0
        self._last_hover_x: float = 0.0
        self._last_pet_spark_at: float = 0.0
        self._last_voice_ripple_at: float = 0.0

        # Floating soft whisper toast above the bird (e.g. learned "Orate")
        self._toast_text: str = ""
        self._toast_until: float = 0.0

        # Soft dreamy atmosphere elements
        self._ripples: list[_SoftRipple] = []
        self._particles: list[_FloatParticle] = []
        self._motes: list[_BokehMote] = [
            _BokehMote(
                nx=random.uniform(-1.05, 1.05),
                ny=random.uniform(-0.95, 0.95),
                vy=random.uniform(0.045, 0.105),
                radius=random.uniform(2.0, 5.2),
                phase=random.uniform(0.0, math.tau),
                alpha=random.uniform(0.18, 0.42),
            )
            for _ in range(12)
        ]

        # 60fps animation timer (runs ONLY while visible)
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------
    # Public Reactive API
    # ------------------------------------------------------------------

    def set_model_tag(self, tag: str) -> None:
        self._model_tag = tag

    def set_drawer_ratio(self, ratio: float) -> None:
        self._drawer_ratio = max(0.0, min(1.0, float(ratio)))
        self._last_activity_at = time.monotonic()
        self.update()

    def set_ambient_ear(self, enabled: bool) -> None:
        if self._ambient_ear != enabled:
            self._ambient_ear = enabled
            self._last_activity_at = time.monotonic()
            if not enabled and self._state == "idle":
                self._target_bars = [0.0] * 11
            self.update()

    def set_live_state(self, state: str) -> None:
        prev = self._state
        self._state = state
        self._last_activity_at = time.monotonic()
        if state == "idle":
            if self._reaction == "think":
                self._reaction = "none"
            if not self._ambient_ear:
                self._target_bars = [0.0] * 11
        if not self.isVisible():
            return
        if state in ("ptt", "hands_free") and prev == "idle":
            self._hop_vy = max(-170.0, self._hop_vy - 105.0)
            self._spawn_ripple(68.0, 162.0, 0.85, 0.28)
            self._spawn_particles("note", 2)
        elif state == "transcribing":
            self._spawn_ripple(64.0, 138.0, 0.75, 0.20)
        self.update()

    def update_live_levels(self, bars: list[float]) -> None:
        if not bars:
            return
        n = len(self._target_bars)
        if len(bars) == n:
            self._target_bars = [max(0.0, min(1.0, float(v))) for v in bars]
        else:
            out = []
            for i in range(n):
                idx = int(i * (len(bars) - 1) / max(1, n - 1))
                out.append(max(0.0, min(1.0, float(bars[idx]))))
            self._target_bars = out

    def trigger_happy(self, toast: str = "") -> None:
        self._last_activity_at = time.monotonic()
        if not self.isVisible():
            return
        now = time.monotonic()
        self._reaction = "happy"
        self._reaction_until = now + 2.1
        self._hop_vy = max(-180.0, self._hop_vy - 135.0)
        self._spawn_ripple(68.0, 168.0, 0.95, 0.30)
        self._spawn_particles("heart", 3)
        self._spawn_particles("spark", 4)
        if toast:
            self._toast_text = toast
            self._toast_until = now + 2.3

    def trigger_learned(self, word: str) -> None:
        self._last_activity_at = time.monotonic()
        if not self.isVisible():
            return
        now = time.monotonic()
        self._reaction = "wink"
        self._reaction_until = now + 1.8
        self._hop_vy = max(-170.0, self._hop_vy - 120.0)
        self._toast_text = f'Learned “{word}”'
        self._toast_until = now + 2.8
        self._spawn_ripple(64.0, 156.0, 0.90, 0.28)
        self._spawn_particles("spark", 5)

    def trigger_ruffle(self) -> None:
        """Playful cozy feather-ruffle vibration!"""
        self._last_activity_at = time.monotonic()
        if not self.isVisible():
            return
        now = time.monotonic()
        self._ruffle_until = now + 0.42
        self._reaction = "listen"
        self._reaction_until = now + 0.55
        self._spawn_particles("spark", 5)

    def react_to_event(self, kind: str) -> None:
        self._last_activity_at = time.monotonic()
        if not self.isVisible():
            return
        now = time.monotonic()
        if kind == "copy":
            self._reaction = "happy"
            self._reaction_until = now + 0.95
            self._hop_vy = max(-160.0, self._hop_vy - 80.0)
            self._spawn_particles("spark", 3)
        elif kind == "star":
            self._reaction = "wink"
            self._reaction_until = now + 1.05
            self._hop_vy = max(-170.0, self._hop_vy - 110.0)
            self._spawn_particles("heart", 2)
            self._spawn_particles("spark", 3)
        elif kind == "delete":
            self._reaction = "think"
            self._reaction_until = now + 0.75
            self._squish = min(0.18, self._squish + 0.07)
        elif kind == "search":
            self._reaction = "think"
            self._reaction_until = now + 0.85
        elif kind == "greet":
            self._reaction = "wink"
            self._reaction_until = now + 0.65
            self._hop_vy = max(-150.0, self._hop_vy - 82.0)
        elif kind == "config":
            self._reaction = "think"
            self._reaction_until = now + 0.95

    def poke(self) -> None:
        self._last_activity_at = time.monotonic()
        if not self.isVisible():
            return
        now = time.monotonic()
        cycle = ("wink", "hop", "happy", "listen")
        self._reaction = cycle[self._poke_index % len(cycle)]
        self._poke_index += 1
        self._reaction_until = now + 1.05
        self._hop_vy = max(-185.0, self._hop_vy - 135.0)
        self._squish = min(0.22, self._squish + 0.13)
        self._spawn_ripple(62.0, 158.0, 0.82, 0.28)
        self._spawn_particles("heart" if self._reaction == "happy" else "spark", 4)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._now = time.monotonic()
        self._last_activity_at = self._now
        self._hop_y = 0.0
        self._hop_vy = -72.0
        self._squish = 0.0
        self._squish_v = 0.0
        self._ripples.clear()
        self._particles.clear()
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._hop_y = 0.0
        self._hop_vy = 0.0
        self._squish = 0.0
        self._squish_v = 0.0
        self._ripples.clear()
        self._particles.clear()
        if self._timer.isActive():
            self._timer.stop()

    # ------------------------------------------------------------------
    # Geometry Helpers
    # ------------------------------------------------------------------

    def _avatar_center(self) -> QPointF:
        w = float(self.width())
        h = float(self.height())
        base_cy = h * 0.50
        peek_cy = min(base_cy, max(56.0, h * 0.168))
        cy = base_cy + (peek_cy - base_cy) * (self._drawer_ratio ** 0.85)
        return QPointF(w * 0.5, cy)

    def _avatar_size(self) -> float:
        s_avail = min(self.width() * 0.72, max(205.0, self.height() * 0.90))
        base = max(225.0, min(302.0, s_avail))
        return base * (1.0 - 0.50 * self._drawer_ratio)

    def _spawn_ripple(self, r0: float, r1: float, dur: float, alpha: float) -> None:
        self._ripples.append(_SoftRipple(time.monotonic(), dur, r0, r1, alpha))

    def _spawn_particles(self, kind: str, count: int) -> None:
        now = time.monotonic()
        c = self._avatar_center()
        sz = self._avatar_size()
        for _ in range(count):
            ang = random.uniform(-math.pi * 0.88, -math.pi * 0.12)
            dist = random.uniform(sz * 0.22, sz * 0.36)
            spd = random.uniform(18.0, 42.0)
            self._particles.append(
                _FloatParticle(
                    x=c.x() + math.cos(ang) * dist,
                    y=c.y() + math.sin(ang) * dist,
                    vx=math.cos(ang) * spd * 0.55,
                    vy=math.sin(ang) * spd - 16.0,
                    born_at=now,
                    life=random.uniform(0.75, 1.25),
                    size=random.uniform(3.2, 5.4) if kind == "heart" else random.uniform(2.0, 3.6),
                    kind=kind,
                )
            )

    # ------------------------------------------------------------------
    # Mouse Interactions
    # ------------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:
        pos = event.position()
        prev_pos = self._mouse_local
        self._mouse_local = pos
        c = self._avatar_center()
        sz = self._avatar_size()
        dist = math.hypot(pos.x() - c.x(), pos.y() - c.y())
        was_hover = self._hover_body
        self._hover_body = dist <= sz * 0.36
        self._hover_ear_btn = self._ear_btn_rect.contains(pos)

        if self._hover_body or self._hover_ear_btn:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self._last_activity_at = time.monotonic()
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

        # Gentle startle on fast flick near bird
        now = time.monotonic()
        if dist < sz * 0.50 and prev_pos.x() > -1000.0:
            speed = math.hypot(pos.x() - prev_pos.x(), pos.y() - prev_pos.y())
            if speed > 68.0 and (now - self._last_startle_at) > 1.6:
                self._last_startle_at = now
                self._reaction = "hop"
                self._reaction_until = now + 0.50
                self._hop_vy = max(-150.0, self._hop_vy - 75.0)

        # Cozy petting -> happy ^ ^ smile + floating soft warm hearts!
        if self._hover_body:
            if was_hover:
                dx = abs(pos.x() - self._last_hover_x)
                if 1.5 < dx < 44.0:
                    self._pet_accumulator = min(140.0, self._pet_accumulator + dx)
                    if self._pet_accumulator > 54.0:
                        self._reaction = "pet"
                        self._reaction_until = now + 0.85
                        if now - self._last_pet_spark_at > 0.30:
                            self._last_pet_spark_at = now
                            self._spawn_particles("heart", 1)
                            self._spawn_particles("spark", 1)
            self._last_hover_x = pos.x()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_body = False
        self._hover_ear_btn = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        pos = event.position()
        c = self._avatar_center()
        sz = self._avatar_size()
        if event.button() == Qt.MouseButton.LeftButton:
            if self._ear_btn_rect.contains(pos):
                self._ambient_ear = not self._ambient_ear
                self.toggled_ambient_ear.emit(self._ambient_ear)
                if self._ambient_ear:
                    self._hop_vy = max(-150.0, self._hop_vy - 80.0)
                    self._spawn_ripple(64.0, 146.0, 0.80, 0.26)
                self.update()
                event.accept()
                return
            if math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= sz * 0.38:
                self.poke()
                event.accept()
                return
        elif event.button() == Qt.MouseButton.RightButton:
            if math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= sz * 0.38:
                self.trigger_ruffle()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            c = self._avatar_center()
            sz = self._avatar_size()
            if math.hypot(pos.x() - c.x(), pos.y() - c.y()) <= sz * 0.38:
                self.clicked_dictate.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    # ------------------------------------------------------------------
    # 60fps Motion & Smooth 8-Frame Blending
    # ------------------------------------------------------------------

    def _compute_target_weights(self, now: float, is_listening: bool) -> dict[str, float]:
        tgt = {k: 0.0 for k in self._FRAMES}

        if self._state == "transcribing":
            tgt["think"] = 1.0
            return tgt

        if is_listening:
            e = self._energy
            if e < 0.03:
                tgt["idle"] = 0.82
                tgt["listen"] = 0.18
            elif e < 0.38:
                pulse = 0.55 + 0.45 * math.sin(self._phase * 14.0)
                lw = min(1.0, (e / 0.32) * (0.65 + 0.35 * pulse))
                tgt["listen"] = lw
                tgt["idle"] = 1.0 - lw
            else:
                hw = min(0.85, (e - 0.30) * 1.45)
                tgt["hop"] = hw
                tgt["listen"] = 1.0 - hw
            return tgt

        if self._reaction in ("happy", "pet"):
            tgt["happy"] = 1.0
            return tgt
        if self._reaction == "wink":
            tgt["wink"] = 1.0
            return tgt
        if self._reaction == "hop":
            tgt["hop"] = 1.0
            return tgt
        if self._reaction == "listen":
            tgt["listen"] = 1.0
            return tgt
        if self._reaction == "think":
            tgt["think"] = 1.0
            return tgt

        # Natural peaceful blink (uses 'sleepy' frame!)
        if now < self._blink_until:
            tgt["sleepy"] = 1.0
            return tgt

        # Cozy sleepy marshmallow mode after 16 seconds of quiet rest!
        if (now - self._last_activity_at) > 16.0 and self._drawer_ratio < 0.15:
            tgt["sleepy"] = 1.0
            return tgt

        # Autonomous gentle curiosity
        if now < self._idle_quirk_until and self._idle_quirk_frame in tgt:
            tgt[self._idle_quirk_frame] = 1.0
            return tgt

        # Subtle organic gaze tilt when cursor rests far left or right
        if self._look_x < -0.58 and self._hover_body:
            tgt["think"] = 0.55
            tgt["idle"] = 0.45
            return tgt
        if self._look_x > 0.58 and self._hover_body:
            tgt["peek_right"] = 0.55
            tgt["idle"] = 0.45
            return tgt

        tgt["idle"] = 1.0
        return tgt

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, max(0.004, now - self._now))
        self._now = now

        # 1. Audio energy
        is_listening = self._state in ("ptt", "hands_free", "reading") or self._ambient_ear
        acc = 0.0
        for i in range(len(self._bars)):
            tgt = self._target_bars[i] if is_listening else 0.0
            cur = self._bars[i]
            rate = 0.44 if tgt > cur else 0.17
            cur += (tgt - cur) * rate
            self._bars[i] = cur
            acc += cur
        raw_energy = acc / max(1, len(self._bars))
        self._energy += (raw_energy - self._energy) * 0.26

        if is_listening and self._energy > 0.18 and (now - self._last_voice_ripple_at) > 0.48:
            self._last_voice_ripple_at = now
            self._spawn_ripple(66.0, 155.0 + self._energy * 34.0, 0.95, 0.24 + self._energy * 0.18)
            if self._energy > 0.34:
                self._spawn_particles("note", 1)

        # 2. Gentle phase advance
        is_sleepy = (
            self._state == "idle"
            and self._reaction == "none"
            and (now - self._last_activity_at) > 16.0
        )
        spd = 0.58 if is_sleepy else (1.0 + self._energy * 2.2)
        self._phase += dt * spd

        # 3. Clamped hop & soft squish
        if self._hop_y < 0.0 or self._hop_vy < 0.0:
            self._hop_vy = max(-200.0, min(360.0, self._hop_vy + 740.0 * dt))
            self._hop_y = max(-32.0, self._hop_y + self._hop_vy * dt)
            if self._hop_y >= 0.0:
                impact = min(1.0, abs(self._hop_vy) / 220.0)
                self._hop_y = 0.0
                self._hop_vy = 0.0
                self._squish_v = min(7.5, self._squish_v + 3.5 * impact)
                self._squish = min(0.20, self._squish + 0.065 * impact)

        self._squish_v = max(-9.0, min(9.0, self._squish_v + (-180.0 * self._squish - 12.5 * self._squish_v) * dt))
        self._squish = max(-0.18, min(0.22, self._squish + self._squish_v * dt))

        # 4. Cursor parallax
        gpos = QCursor.pos()
        local_cur = self.mapFromGlobal(gpos)
        self._mouse_local = QPointF(float(local_cur.x()), float(local_cur.y()))
        if math.hypot(gpos.x() - self._last_cursor_screen.x(), gpos.y() - self._last_cursor_screen.y()) > 4.0:
            self._last_cursor_screen = QPointF(float(gpos.x()), float(gpos.y()))
            if self.rect().contains(local_cur):
                self._last_activity_at = now

        c = self._avatar_center()
        dx = (self._mouse_local.x() - c.x()) / 260.0
        dy = (self._mouse_local.y() - c.y()) / 220.0
        mag = math.hypot(dx, dy)
        if mag > 1.0:
            dx /= mag
            dy /= mag
        self._look_x += (dx - self._look_x) * 0.11
        self._look_y += (dy - self._look_y) * 0.11
        tgt_tilt = (0.0 if is_sleepy else self._look_x * 4.5) + (
            math.sin(self._phase * 5.6) * 2.2 if self._reaction == "pet" else 0.0
        )
        self._tilt_deg += (tgt_tilt - self._tilt_deg) * 0.12

        # 5. Natural blinking & sweet idle quirks
        if now >= self._next_blink_at:
            self._blink_until = now + 0.15
            self._next_blink_at = now + random.uniform(2.8, 5.8)

        if self._state == "idle" and self._reaction == "none" and not is_sleepy and now >= self._next_idle_quirk_at:
            self._next_idle_quirk_at = now + random.uniform(5.8, 11.5)
            if self._drawer_ratio < 0.15:
                roll = random.random()
                if roll < 0.45:
                    self._idle_quirk_frame = "think"
                    self._idle_quirk_until = now + random.uniform(1.4, 2.2)
                elif roll < 0.78:
                    self._idle_quirk_frame = "peek_right"
                    self._idle_quirk_until = now + random.uniform(1.3, 2.0)
                else:
                    self._idle_quirk_frame = "wink"
                    self._idle_quirk_until = now + 0.55

        self._pet_accumulator = max(0.0, self._pet_accumulator - dt * 26.0)
        if self._reaction != "none" and now >= self._reaction_until:
            self._reaction = "none"

        # 6. Smooth 8-frame cross-fade blending
        tgt_w = self._compute_target_weights(now, is_listening)
        blend_rate = 0.46 if (is_listening or now < self._blink_until) else 0.22
        for k in self._FRAMES:
            self._weights[k] += (tgt_w[k] - self._weights[k]) * blend_rate

        # 7. Drift dreamy snow-fairy bokeh motes gently upward
        mote_spd = 1.0 + self._energy * 2.4 + (0.6 if self._reaction == "pet" else 0.0)
        for m in self._motes:
            m.ny -= m.vy * dt * mote_spd
            m.nx += math.sin(self._phase * 0.7 + m.phase) * 0.015 * dt
            if m.ny < -1.05:
                m.ny = 1.05
                m.nx = random.uniform(-1.05, 1.05)

        # 8. Prune ripples & advance floating hearts/sparkles
        self._ripples = [r for r in self._ripples if (now - r.born_at) < r.duration]
        next_parts: list[_FloatParticle] = []
        for pt in self._particles:
            if (now - pt.born_at) < pt.life:
                pt.x += pt.vx * dt
                pt.y += pt.vy * dt
                pt.vx *= 0.96
                pt.vy *= 0.98
                next_parts.append(pt)
        self._particles = next_parts

        self.update()

    # ------------------------------------------------------------------
    # Painting (Soft, Cozy, Sweet Sanctuary — Zero Tech-Bro HUD!)
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        w = float(self.width())
        h = float(self.height())
        c = self._avatar_center()
        sz = self._avatar_size()
        sc = sz / 260.0
        now = self._now
        backdrop_alpha = max(0.0, 1.0 - self._drawer_ratio * 1.35)

        # 1. Dreamy Warm-Pearl Cloud Halo + Drifting Snow-Fairy Bokeh Motes
        if backdrop_alpha > 0.02:
            self._paint_soft_sanctuary(p, c.x(), c.y(), sc, backdrop_alpha)

        # 2. Pure Cloud-Soft Radial Mist Ripples (zero wireframe lines!)
        if backdrop_alpha > 0.05:
            p.setPen(Qt.PenStyle.NoPen)
            for rip in self._ripples:
                t = (now - rip.born_at) / rip.duration
                ease = 1.0 - (1.0 - t) ** 3
                r = (rip.start_r + (rip.end_r - rip.start_r) * ease) * sc
                al = int(255 * rip.alpha * backdrop_alpha * (1.0 - t) ** 1.6)
                if al > 1 and r > 8.0:
                    rg = QRadialGradient(c, r)
                    rg.setColorAt(0.00, QColor(255, 248, 240, 0))
                    rg.setColorAt(0.72, QColor(255, 248, 240, 0))
                    rg.setColorAt(0.88, QColor(255, 246, 238, al))
                    rg.setColorAt(1.00, QColor(255, 248, 240, 0))
                    p.setBrush(rg)
                    p.drawEllipse(c, r, r * 0.94)

        # 3. 8-FRAME STUDIO-3D SHIMA ENAGA WITH SILKY 60FPS MOTION
        breath_s = 1.0 + math.sin(self._phase * 1.9) * 0.016 + (0.026 if self._hover_body else 0.0)
        bob_y = math.sin(self._phase * 1.55) * 2.6 * sc
        ruffle_x = math.sin(now * 64.0) * 3.0 * sc if now < self._ruffle_until else 0.0
        ruffle_rot = math.sin(now * 58.0) * 4.2 if now < self._ruffle_until else 0.0

        draw_x = c.x() + self._look_x * 6.0 * sc + ruffle_x
        draw_y = c.y() + bob_y + self._hop_y * sc + self._look_y * 3.2 * sc

        p.save()
        p.translate(draw_x, draw_y)
        p.rotate(self._tilt_deg + ruffle_rot)
        sx = breath_s * (1.0 + self._squish * 0.26)
        sy = breath_s * (1.0 - self._squish * 0.20)
        p.scale(sx, sy)

        target_rect = QRectF(-sz * 0.5, -sz * 0.5, sz, sz)
        ordered = sorted(self._FRAMES, key=lambda k: self._weights.get(k, 0.0), reverse=True)
        total_w = sum(max(0.0, self._weights.get(k, 0.0)) for k in ordered)
        if total_w > 0.001:
            base_k = ordered[0]
            base_pm = self._pixmaps.get(base_k)
            if base_pm is not None:
                p.setOpacity(1.0)
                p.drawPixmap(target_rect, base_pm, QRectF(base_pm.rect()))
            for k in ordered[1:]:
                wk = self._weights.get(k, 0.0) / total_w
                if wk > 0.02 and k in self._pixmaps:
                    p.setOpacity(min(1.0, wk))
                    pm = self._pixmaps[k]
                    p.drawPixmap(target_rect, pm, QRectF(pm.rect()))
        p.restore()

        # 4. Sweet Floating Hearts, Sparkles & Gentle Sound Puffs
        for pt in self._particles:
            t = (now - pt.born_at) / pt.life
            al = int(225 * (1.0 - t) ** 1.35)
            if al <= 2:
                continue
            if pt.kind == "heart":
                self._paint_soft_heart(p, pt.x, pt.y, pt.size * (0.85 + 0.25 * math.sin(t * math.pi)), al)
            elif pt.kind == "note":
                p.setPen(QPen(QColor(255, 248, 240, al), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                r = (5.0 + t * 8.0) * sc
                p.drawArc(QRectF(pt.x - r, pt.y - r, r * 2.0, r * 2.0), 110 * 16, 70 * 16)
            else:
                # 4-point soft star sparkle
                self._paint_soft_spark(p, pt.x, pt.y, pt.size * (1.0 - 0.35 * t), al)

        # 5. Gentle floating whisper toast above avatar (warm sans, never monospace)
        if self._toast_text and now < self._toast_until:
            rem = self._toast_until - now
            fade = min(1.0, rem / 0.55)
            ty = c.y() - sz * 0.47 - (1.0 - fade) * 7.0
            f = QFont(FONT_SANS, 9)
            f.setWeight(QFont.Weight.Medium)
            p.setFont(f)
            p.setPen(QColor(250, 244, 236, int(220 * fade)))
            p.drawText(QRectF(c.x() - 130, ty - 14, 260, 28), Qt.AlignmentFlag.AlignCenter, self._toast_text)

        # 6. Soft whisper-gentle "Listen live" toggle tucked bottom-right
        if backdrop_alpha > 0.35:
            self._paint_ear_toggle(p, w, h, backdrop_alpha)

        p.end()

    def _paint_soft_sanctuary(self, p: QPainter, cx: float, cy: float, sc: float, alpha: float) -> None:
        """Dreamy breathing warm-pearl cloud halo + drifting snow-fairy bokeh motes."""
        breathe = 1.0 + math.sin(self._phase * 1.4) * 0.04 + self._energy * 0.22

        # Outer warm rose-ivory atmospheric cloud bloom (completely soft, zero edges!)
        cloud_r = 215.0 * sc * breathe
        cloud = QRadialGradient(QPointF(cx, cy - 4.0 * sc), cloud_r)
        al_core = int(min(68, (34 + self._energy * 42)) * alpha)
        cloud.setColorAt(0.00, QColor(255, 246, 236, al_core))
        cloud.setColorAt(0.38, QColor(246, 234, 228, int(al_core * 0.45)))
        cloud.setColorAt(0.72, QColor(225, 214, 232, int(al_core * 0.16)))
        cloud.setColorAt(1.00, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cloud)
        p.drawEllipse(QPointF(cx, cy - 4.0 * sc), cloud_r, cloud_r * 0.90)

        # Inner cozy pillow-glow directly behind the snow-bird when speaking
        if self._energy > 0.02 or self._reaction in ("happy", "pet"):
            boost = max(self._energy, 0.35 if self._reaction in ("happy", "pet") else 0.0)
            in_r = (118.0 + boost * 32.0) * sc
            ig = QRadialGradient(QPointF(cx, cy), in_r)
            ig.setColorAt(0.0, QColor(255, 250, 242, int(min(55, boost * 62) * alpha)))
            ig.setColorAt(1.0, QColor(255, 250, 242, 0))
            p.setBrush(ig)
            p.drawEllipse(QPointF(cx, cy), in_r, in_r)

        # Gentle drifting snow-fairy bokeh motes (soft radial glow specks, no hard circles!)
        span_x = 185.0 * sc
        span_y = 142.0 * sc
        for m in self._motes:
            mx = cx + m.nx * span_x
            my = cy + m.ny * span_y
            dist_n = math.hypot(m.nx, m.ny)
            edge_fade = max(0.0, min(1.0, 1.15 - dist_n * 0.72))
            twinkle = 0.65 + 0.35 * math.sin(self._phase * 1.6 + m.phase)
            ma = int(255 * m.alpha * edge_fade * twinkle * alpha)
            if ma <= 2:
                continue
            r = m.radius * sc
            mg = QRadialGradient(QPointF(mx, my), r)
            mg.setColorAt(0.0, QColor(255, 250, 244, ma))
            mg.setColorAt(0.55, QColor(252, 242, 234, ma // 2))
            mg.setColorAt(1.0, QColor(255, 250, 244, 0))
            p.setBrush(mg)
            p.drawEllipse(QPointF(mx, my), r, r)

    def _paint_soft_heart(self, p: QPainter, cx: float, cy: float, s: float, alpha: int) -> None:
        path = QPainterPath()
        path.moveTo(cx, cy + s * 0.85)
        path.cubicTo(cx - s * 1.35, cy + s * 0.10, cx - s * 1.15, cy - s * 0.95, cx, cy - s * 0.28)
        path.cubicTo(cx + s * 1.15, cy - s * 0.95, cx + s * 1.35, cy + s * 0.10, cx, cy + s * 0.85)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 236, 232, alpha))
        p.drawPath(path)

    def _paint_soft_spark(self, p: QPainter, cx: float, cy: float, s: float, alpha: int) -> None:
        path = QPainterPath()
        path.moveTo(cx, cy - s * 1.35)
        path.quadTo(cx, cy, cx + s * 1.35, cy)
        path.quadTo(cx, cy, cx, cy + s * 1.35)
        path.quadTo(cx, cy, cx - s * 1.35, cy)
        path.quadTo(cx, cy, cx, cy - s * 1.35)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 250, 242, alpha))
        p.drawPath(path)

    def _paint_ear_toggle(self, p: QPainter, w: float, h: float, alpha: float) -> None:
        """Gentle, friendly 'Listen live' whisper pill in soft warm sans."""
        bw, bh = 96.0, 26.0
        self._ear_btn_rect = QRectF(w - bw - 8.0, h - bh - 4.0, bw, bh)
        r = self._ear_btn_rect
        active = self._ambient_ear
        hovered = self._hover_ear_btn

        if active or hovered:
            bg_a = int((34 if active else 18) * alpha)
            bd_a = int((76 if active else 38) * alpha)
            p.setBrush(QColor(255, 248, 240, bg_a))
            p.setPen(QPen(QColor(255, 248, 240, bd_a), 1.0))
            p.drawRoundedRect(r, 13.0, 13.0)

        dot_x = r.left() + 13.0
        dot_y = r.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        if active:
            pulse = 0.65 + 0.35 * math.sin(self._phase * 4.5)
            p.setBrush(QColor(255, 244, 236, int(235 * pulse * alpha)))
            p.drawEllipse(QPointF(dot_x, dot_y), 3.3, 3.3)
        else:
            p.setPen(QPen(QColor(190, 182, 192, int(145 * alpha)), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(dot_x, dot_y), 2.8, 2.8)

        f = QFont(FONT_SANS, 8.2)
        f.setWeight(QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(246, 240, 234, int((225 if active else (185 if hovered else 125)) * alpha)))
        p.drawText(
            QRectF(r.left() + 22.0, r.top(), r.width() - 24.0, r.height()),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Listen live",
        )
