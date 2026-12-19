"""Synthesizes and plays subtle, studio-clean acoustic feedback chimes."""

from __future__ import annotations

import math
import struct
import wave
import winsound
from pathlib import Path

from .config import APPDATA_DIR

ASSETS_SOUNDS_DIR = APPDATA_DIR / "sounds"


def _write_wav(path: Path, samples: list[float], sample_rate: int = 44100) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for s in samples:
            clamped = max(-1.0, min(1.0, s))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def _tone(
    freq_start: float,
    freq_end: float,
    duration_s: float,
    volume: float = 0.16,
    sample_rate: int = 44100,
    overtone: float = 0.18,
) -> list[float]:
    n = int(sample_rate * duration_s)
    out: list[float] = []
    phase = 0.0
    phase2 = 0.0
    attack = max(1, int(sample_rate * 0.008))
    for i in range(n):
        t = i / max(1, n - 1)
        freq = freq_start + (freq_end - freq_start) * (t * t)
        phase += 2.0 * math.pi * freq / sample_rate
        phase2 += 2.0 * math.pi * (freq * 2.0) / sample_rate
        # Smooth attack + exponential decay
        env = (i / attack) if i < attack else math.exp(-5.5 * (t - attack / n))
        # Fade out tail smoothly to avoid click
        if i > n - int(sample_rate * 0.008):
            env *= (n - i) / max(1, int(sample_rate * 0.008))
        val = (math.sin(phase) + overtone * math.sin(phase2)) * env * volume
        out.append(val)
    return out


def ensure_sounds_generated() -> None:
    """Create crisp, subtle, low-fatigue dictation feedback chimes if missing."""
    sr = 44100
    ASSETS_SOUNDS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Start chime: warm ascending soft pop (~75ms)
    start_path = ASSETS_SOUNDS_DIR / "start.wav"
    if not start_path.exists():
        s = _tone(460.0, 620.0, 0.075, volume=0.14, sample_rate=sr, overtone=0.14)
        _write_wav(start_path, s, sr)

    # 2. Stop chime: warm descending soft pop (~85ms)
    stop_path = ASSETS_SOUNDS_DIR / "stop.wav"
    if not stop_path.exists():
        s = _tone(580.0, 410.0, 0.085, volume=0.13, sample_rate=sr, overtone=0.12)
        _write_wav(stop_path, s, sr)

    # 3. Hands-free lock chime: crisp double harmonic tap (~110ms)
    lock_path = ASSETS_SOUNDS_DIR / "lock.wav"
    if not lock_path.exists():
        t1 = _tone(540.0, 600.0, 0.045, volume=0.13, sample_rate=sr, overtone=0.15)
        gap = [0.0] * int(sr * 0.018)
        t2 = _tone(740.0, 820.0, 0.060, volume=0.14, sample_rate=sr, overtone=0.15)
        _write_wav(lock_path, t1 + gap + t2, sr)

    # 4. Cancel chime: muted low tap (~65ms)
    cancel_path = ASSETS_SOUNDS_DIR / "cancel.wav"
    if not cancel_path.exists():
        s = _tone(310.0, 220.0, 0.065, volume=0.12, sample_rate=sr, overtone=0.08)
        _write_wav(cancel_path, s, sr)


class SoundPlayer:
    def __init__(self) -> None:
        ensure_sounds_generated()

    def play(self, name: str, enabled: bool = True) -> None:
        if not enabled:
            return
        wav = ASSETS_SOUNDS_DIR / f"{name}.wav"
        if not wav.exists():
            return
        try:
            winsound.PlaySound(
                str(wav),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            pass
