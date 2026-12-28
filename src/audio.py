"""Low-latency microphone capture, 11-bar visualizer, and live silence-boundary chunk emitter.

During long speeches, emits completed sentence/breath chunks in real time so Orate can
transcribe them in the background while the user is still talking — reducing final wait
time on 30-120s dictations from several seconds down to ~250-400 ms.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import sounddevice as sd


SAMPLE_RATE = 16000
CHANNELS = 1
BLOCK_SIZE = 512  # 32ms blocks at 16kHz
NUM_BARS = 11

# Live streaming chunk thresholds (tuned so natural mid-sentence breaths never force false periods!)
STREAM_MIN_SPEECH_S = 8.5      # Keep normal sentences whole in one pass (~350-450ms on CPU at 20x RT)
STREAM_PAUSE_FLUSH_S = 1.05    # Only flush on genuine >1.0s thought/sentence pauses, not tiny breaths
STREAM_MAX_CHUNK_S = 22.0      # Background flush cap for long non-stop monologues
STREAM_SILENCE_RMS = 0.0085    # Threshold distinguishing speech vs breath pause
STREAM_TRAIL_KEEP_BLOCKS = 4   # Keep ~128ms leading cushion for next chunk


@dataclass
class MicDevice:
    index: int
    name: str
    is_default: bool


def list_input_devices() -> list[MicDevice]:
    """Return deduplicated list of usable Windows input devices (preferring WASAPI/MME)."""
    try:
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
    except Exception:
        return []

    api_priority = {}
    for idx, api in enumerate(hostapis):
        name_l = api.get("name", "").lower()
        if "wasapi" in name_l:
            api_priority[idx] = 0
        elif "directsound" in name_l:
            api_priority[idx] = 1
        elif "mme" in name_l:
            api_priority[idx] = 2
        else:
            api_priority[idx] = 3

    best_by_name: dict[str, tuple[int, MicDevice]] = {}
    for idx, dev in enumerate(devices):
        if dev.get("max_input_channels", 0) <= 0:
            continue
        raw_name = str(dev.get("name", "")).strip()
        if not raw_name:
            continue
        low_name = raw_name.lower()
        if low_name in {"microsoft sound mapper - input", "primary sound capture driver"} or low_name.endswith("()"):
            continue
        prio = api_priority.get(dev.get("hostapi", -1), 9)
        is_def = idx == default_in
        existing = best_by_name.get(raw_name)
        if existing is None or prio < existing[0] or (prio == existing[0] and is_def):
            best_by_name[raw_name] = (prio, MicDevice(index=idx, name=raw_name, is_default=is_def))

    result = [item[1] for item in best_by_name.values()]
    result.sort(key=lambda d: (not d.is_default, d.name.lower()))
    return result


def resolve_device_index(device_name: str) -> Optional[int]:
    if not device_name:
        return None
    for d in list_input_devices():
        if d.name == device_name:
            return d.index
    low = device_name.lower()
    for d in list_input_devices():
        if low in d.name.lower() or d.name.lower() in low:
            return d.index
    return None


def _compute_waveform_bars(chunk: np.ndarray, num_bars: int = NUM_BARS) -> list[float]:
    if chunk.size == 0:
        return [0.0] * num_bars

    rms = float(np.sqrt(np.mean(chunk * chunk) + 1e-12))
    norm_rms = min(1.0, max(0.0, (rms - 0.004) / 0.095)) ** 0.72
    if norm_rms < 0.02:
        return [0.0] * num_bars

    windowed = chunk * np.hanning(len(chunk))
    spec = np.abs(np.fft.rfft(windowed))
    freqs = np.fft.rfftfreq(len(chunk), d=1.0 / SAMPLE_RATE)

    half = (num_bars + 1) // 2
    edges = np.geomspace(110.0, 4200.0, half + 1)
    band_vals = []
    for i in range(half):
        mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
        if np.any(mask):
            val = float(np.mean(spec[mask]))
            v = min(1.0, np.log1p(val * 3.8) / 2.6)
        else:
            v = norm_rms
        band_vals.append(v)

    center = (num_bars - 1) / 2.0
    bars: list[float] = []
    for idx in range(num_bars):
        dist = abs(idx - center)
        band_idx = min(half - 1, int(round(dist)))
        taper = float(np.exp(-0.16 * dist * dist))
        level = (0.48 * norm_rms + 0.52 * band_vals[band_idx]) * (0.42 + 0.58 * taper)
        bars.append(float(min(1.0, max(0.0, level))))
    return bars


class AudioRecorder:
    """Thread-safe 16kHz mono recorder with live waveform + live silence-boundary chunk streaming."""

    def __init__(
        self,
        on_levels: Optional[Callable[[list[float], float], None]] = None,
        on_chunk_ready: Optional[Callable[[np.ndarray], None]] = None,
    ) -> None:
        self._on_levels = on_levels
        self._on_chunk_ready = on_chunk_ready
        self._lock = threading.Lock()
        self._stream: Optional[sd.InputStream] = None
        self._chunks: list[np.ndarray] = []
        self._chunk_rms: list[float] = []
        self._recording = False
        self._peak_rms = 0.0
        self._total_samples = 0
        self._cur_samples = 0
        self._has_voiced_in_cur = False
        self._trailing_quiet_samples = 0
        self._noise_floor = 0.004
        # Cache resolved device index so Ctrl+Win opens mic immediately without querying PortAudio every time
        self._cached_device_name: Optional[str] = None
        self._cached_device_idx: Optional[int] = None

    def invalidate_device_cache(self) -> None:
        with self._lock:
            self._cached_device_name = None
            self._cached_device_idx = None

    def _get_device_index_fast(self, device_name: str) -> Optional[int]:
        if not device_name:
            return None
        if self._cached_device_name == device_name:
            return self._cached_device_idx
        idx = resolve_device_index(device_name)
        self._cached_device_name = device_name
        self._cached_device_idx = idx
        return idx

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self, device_name: str = "") -> None:
        with self._lock:
            self._stop_stream_unlocked()
            self._chunks = []
            self._chunk_rms = []
            self._peak_rms = 0.0
            self._total_samples = 0
            self._cur_samples = 0
            self._has_voiced_in_cur = False
            self._trailing_quiet_samples = 0
            self._noise_floor = 0.004
            self._recording = True

            device_idx = self._get_device_index_fast(device_name)

            def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:
                if not self._recording:
                    return
                mono = indata[:, 0].copy()
                rms = float(np.sqrt(np.mean(mono * mono) + 1e-12))

                flushed_audio: Optional[np.ndarray] = None
                with self._lock:
                    if not self._recording:
                        return
                    self._chunks.append(mono)
                    self._chunk_rms.append(rms)
                    self._total_samples += mono.size
                    self._cur_samples += mono.size
                    if rms > self._peak_rms:
                        self._peak_rms = rms

                    # Adaptive noise floor tracking on quiet blocks
                    if rms < self._noise_floor * 1.8:
                        self._noise_floor = 0.92 * self._noise_floor + 0.08 * rms
                    silence_thresh = max(STREAM_SILENCE_RMS, self._noise_floor * 2.4)

                    if rms > silence_thresh:
                        self._has_voiced_in_cur = True
                        self._trailing_quiet_samples = 0
                    else:
                        self._trailing_quiet_samples += mono.size

                    # Check whether to emit a completed chunk for live background transcription
                    if self._on_chunk_ready is not None and self._has_voiced_in_cur:
                        cur_dur = self._cur_samples / SAMPLE_RATE
                        quiet_dur = self._trailing_quiet_samples / SAMPLE_RATE

                        if cur_dur >= STREAM_MIN_SPEECH_S and quiet_dur >= STREAM_PAUSE_FLUSH_S:
                            # Clean sentence/breath boundary! Flush all except tiny trailing cushion
                            keep = min(STREAM_TRAIL_KEEP_BLOCKS, len(self._chunks) // 4)
                            split = len(self._chunks) - keep
                            if split > 0:
                                flushed_audio = np.concatenate(self._chunks[:split], axis=0).astype(np.float32, copy=False)
                                self._chunks = self._chunks[split:]
                                self._chunk_rms = self._chunk_rms[split:]
                                self._cur_samples = sum(c.size for c in self._chunks)
                                self._has_voiced_in_cur = False
                                self._trailing_quiet_samples = 0

                        elif cur_dur >= STREAM_MAX_CHUNK_S:
                            # Continuous speech with no long pause: split at quietest dip in last 2.2s
                            lookback_blocks = int((2.2 * SAMPLE_RATE) / BLOCK_SIZE)
                            start_idx = max(1, len(self._chunk_rms) - lookback_blocks)
                            rel_min = int(np.argmin(self._chunk_rms[start_idx:]))
                            split = start_idx + rel_min + 1
                            if split < len(self._chunks):
                                flushed_audio = np.concatenate(self._chunks[:split], axis=0).astype(np.float32, copy=False)
                                self._chunks = self._chunks[split:]
                                self._chunk_rms = self._chunk_rms[split:]
                                self._cur_samples = sum(c.size for c in self._chunks)
                                self._has_voiced_in_cur = any(r > silence_thresh for r in self._chunk_rms)
                                self._trailing_quiet_samples = 0

                if flushed_audio is not None and self._on_chunk_ready is not None:
                    try:
                        self._on_chunk_ready(flushed_audio)
                    except Exception:
                        pass

                if self._on_levels is not None:
                    bars = _compute_waveform_bars(mono, NUM_BARS)
                    try:
                        self._on_levels(bars, rms)
                    except Exception:
                        pass

            def _open_stream(dev_idx: Optional[int]) -> sd.InputStream:
                st = sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    channels=CHANNELS,
                    dtype="float32",
                    blocksize=BLOCK_SIZE,
                    latency="low",
                    device=dev_idx,
                    callback=_callback,
                )
                st.start()
                return st

            try:
                self._stream = _open_stream(device_idx)
            except Exception:
                # Audio device list may be stale (e.g., Bluetooth earbuds connected/disconnected) -> refresh PortAudio!
                self._cached_device_name = None
                self._cached_device_idx = None
                try:
                    sd._terminate()
                    sd._initialize()
                    refreshed_idx = self._get_device_index_fast(device_name)
                    self._stream = _open_stream(refreshed_idx)
                except Exception:
                    try:
                        self._stream = _open_stream(None)
                    except Exception:
                        self._recording = False
                        raise

    def stop(self) -> tuple[np.ndarray, float, float]:
        """Stop recording and return (remaining_audio_float32_16k, total_duration_s, peak_rms)."""
        with self._lock:
            self._recording = False
            self._stop_stream_unlocked()
            total_duration = float(self._total_samples) / SAMPLE_RATE
            peak = self._peak_rms
            if not self._chunks:
                return np.zeros(0, dtype=np.float32), total_duration, peak
            audio = np.concatenate(self._chunks, axis=0).astype(np.float32, copy=False)
            self._chunks = []
            self._chunk_rms = []
            self._cur_samples = 0
            return audio, total_duration, peak

    def cancel(self) -> None:
        with self._lock:
            self._recording = False
            self._stop_stream_unlocked()
            self._chunks = []
            self._chunk_rms = []
            self._cur_samples = 0

    def _stop_stream_unlocked(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
