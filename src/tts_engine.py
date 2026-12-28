"""100% local, sentence-streaming Text-to-Speech engine powered by Kokoro-82M (INT8 ONNX).

Highlights:
- Apache 2.0 Kokoro-82M INT8 ONNX (~88 MB model + ~27 MB voices, 54 built-in voices)
- Runs ~2.8x real-time on an Intel i5 laptop CPU via ONNX Runtime (6 threads, ORT_SEQUENTIAL)
- Zero external Windows installs required (kokoro-onnx bundles espeakng-loader DLLs)
- Low-latency sentence streaming: splits long selections into a compact opening clause + natural
  sentences, synthesizing upcoming sentences in the background while playing via sounddevice
- Real-time Pause/Resume, Stop, live Speed adjustment, and 11-band output FFT levels so both the
  floating pill and 3D Shima Enaga companion animate in sync with the spoken voice.
"""

from __future__ import annotations

import logging
import os
import queue
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

from .audio import NUM_BARS
from .config import APPDATA_DIR
from .text_speech import normalize_for_speech

log = logging.getLogger("orate.tts")

TTS_MODELS_DIR = APPDATA_DIR / "models" / "tts"
KOKORO_MODEL_FILE = "kokoro-v1.0.int8.onnx"
KOKORO_VOICES_FILE = "voices-v1.0.bin"

KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
)

# Curated top natural voices: (voice_id, display_label, lang_code)
TTS_VOICES: list[tuple[str, str, str]] = [
    ("af_heart", "Heart — US Female (Warm & Natural)", "en-us"),
    ("af_bella", "Bella — US Female (Clear & Expressive)", "en-us"),
    ("af_nova", "Nova — US Female (Calm & Smooth)", "en-us"),
    ("af_sky", "Sky — US Female (Light & Bright)", "en-us"),
    ("af_sarah", "Sarah — US Female (Crisp)", "en-us"),
    ("am_adam", "Adam — US Male (Deep & Clear)", "en-us"),
    ("am_michael", "Michael — US Male (Warm Narrator)", "en-us"),
    ("am_fenrir", "Fenrir — US Male (Rich & Steady)", "en-us"),
    ("bf_emma", "Emma — UK Female (Refined)", "en-gb"),
    ("bm_george", "George — UK Male (Classic Narrator)", "en-gb"),
    ("hf_alpha", "Alpha — Hindi Female", "hi"),
    ("ef_dora", "Dora — Spanish Female", "es"),
    ("ff_siwis", "Siwis — French Female", "fr-fr"),
    ("jf_alpha", "Alpha — Japanese Female", "ja"),
]

TTS_SPEED_STEPS: list[float] = [0.85, 1.0, 1.15, 1.25, 1.5, 1.75]


def voice_lang(voice_id: str) -> str:
    for vid, _label, lang in TTS_VOICES:
        if vid == voice_id:
            return lang
    if voice_id.startswith("b"):
        return "en-gb"
    if voice_id.startswith("h"):
        return "hi"
    if voice_id.startswith("j"):
        return "ja"
    if voice_id.startswith("e"):
        return "es"
    if voice_id.startswith("f"):
        return "fr-fr"
    return "en-us"


def is_tts_model_cached() -> bool:
    m = TTS_MODELS_DIR / KOKORO_MODEL_FILE
    v = TTS_MODELS_DIR / KOKORO_VOICES_FILE
    return m.exists() and v.exists() and m.stat().st_size > 20_000_000 and v.stat().st_size > 5_000_000


def clean_text_for_speech(text: str) -> str:
    """Normalize highlighted text (math, LaTeX, units, currency, markdown, prose) into clean speech."""
    return normalize_for_speech(text)


def split_into_speech_chunks(text: str, first_max: int = 68, chunk_max: int = 230) -> list[str]:
    """Split prose into a snappy opening clause plus natural sentences for instant streaming."""
    cleaned = clean_text_for_speech(text)
    if not cleaned:
        return []

    # Split at sentence boundaries while keeping terminal punctuation
    raw_sents = [p.strip() for p in re.split(r"(?<=[.!?])\s+", cleaned) if p.strip()]
    pieces: list[str] = []

    for sent in raw_sents:
        limit = first_max if not pieces else chunk_max
        if len(sent) <= limit:
            pieces.append(sent)
            continue

        # Break overly long sentences gently at commas / semicolons / colons / dashes
        sub_parts = [p.strip() for p in re.split(r"(?<=[,;:\u2014\u2013])\s+", sent) if p.strip()]
        buf = ""
        for sp in sub_parts:
            cur_limit = first_max if not pieces else chunk_max
            if not buf:
                buf = sp
            elif len(buf) + 1 + len(sp) <= cur_limit:
                buf = f"{buf} {sp}"
            else:
                pieces.append(buf)
                buf = sp
        if buf:
            # Hard-split any mega-clause with no punctuation at word boundaries
            while len(buf) > (first_max if not pieces else chunk_max):
                lim = first_max if not pieces else chunk_max
                cut = buf.rfind(" ", 0, lim)
                if cut < 25:
                    cut = lim
                pieces.append(buf[:cut].strip())
                buf = buf[cut:].strip()
            if buf:
                pieces.append(buf)

    # Merge tiny consecutive trailing fragments (after the fast first chunk) so prosody flows smoothly
    if len(pieces) <= 2:
        return pieces

    merged: list[str] = [pieces[0]]
    for p in pieces[1:]:
        if len(merged) >= 2 and len(merged[-1]) + 1 + len(p) <= chunk_max and len(merged[-1]) < 95:
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    return merged


def _compute_fft_bars(samples: np.ndarray) -> list[float]:
    if samples.size < 64:
        return [0.0] * NUM_BARS
    rms = float(np.sqrt(np.mean(samples * samples) + 1e-12))
    if rms < 0.004:
        return [0.0] * NUM_BARS
    win = samples * np.hanning(samples.size)
    spec = np.abs(np.fft.rfft(win))
    edges = np.geomspace(2, max(14, spec.size - 1), NUM_BARS + 1).astype(int)
    bars: list[float] = []
    for i in range(NUM_BARS):
        lo = edges[i]
        hi = max(lo + 1, edges[i + 1])
        mag = float(np.mean(spec[lo:hi]))
        val = min(1.0, max(0.0, (mag - 0.12) / 3.2)) ** 0.72
        bars.append(val)
    return bars


class LocalTTSEngine:
    """Thread-safe local Kokoro-82M INT8 ONNX streaming read-aloud engine."""

    def __init__(
        self,
        on_state: Optional[Callable[[str], None]] = None,
        on_levels: Optional[Callable[[list[float]], None]] = None,
        on_status: Optional[Callable[[str, bool], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._on_state = on_state
        self._on_levels = on_levels
        self._on_status = on_status
        self._on_error = on_error

        self._lock = threading.Lock()
        self._kokoro = None
        self._loading = False
        self._loaded = False

        # Playback session state
        self._session_id = 0
        self._state = "idle"  # "idle" | "loading" | "reading" | "paused"
        self._paused = False
        self._pause_event = threading.Event()
        self._pause_event.set()  # set = not paused
        self._speed = 1.0
        self._voice = "af_heart"

    @property
    def is_ready(self) -> bool:
        return self._loaded and self._kokoro is not None

    @property
    def is_loading(self) -> bool:
        return self._loading

    @property
    def is_active(self) -> bool:
        return self._state in ("loading", "reading", "paused")

    @property
    def is_paused(self) -> bool:
        return self._state == "paused"

    @property
    def speed(self) -> float:
        return self._speed

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.6, min(2.2, float(speed)))

    def _emit_state(self, new_state: str) -> None:
        self._state = new_state
        if self._on_state:
            try:
                self._on_state(new_state)
            except Exception:
                pass

    def _emit_status(self, msg: str, busy: bool) -> None:
        if self._on_status:
            try:
                self._on_status(msg, busy)
            except Exception:
                pass

    def _emit_levels(self, bars: list[float]) -> None:
        if self._on_levels:
            try:
                self._on_levels(bars)
            except Exception:
                pass

    # --- Model Download & ONNX Load ---

    def _download_file(self, url: str, dest: Path, label: str) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        last_pct = -1

        def _reporthook(blocks: int, block_size: int, total_size: int) -> None:
            nonlocal last_pct
            if total_size > 0:
                pct = min(100, int(blocks * block_size * 100 / total_size))
                if pct >= last_pct + 5 or pct == 100:
                    last_pct = pct
                    self._emit_status(f"Downloading {label} ({pct}%)…", True)

        req = urllib.request.Request(url, headers={"User-Agent": "Orate-LocalTTS/1.3"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            total = int(resp.headers.get("Content-Length", "0") or "0")
            downloaded = 0
            chunk_sz = 128 * 1024
            with open(tmp, "wb") as f:
                while True:
                    buf = resp.read(chunk_sz)
                    if not buf:
                        break
                    f.write(buf)
                    downloaded += len(buf)
                    _reporthook(downloaded // chunk_sz, chunk_sz, total)

        if tmp.exists():
            if dest.exists():
                dest.unlink()
            tmp.replace(dest)

    def ensure_loaded(self) -> None:
        with self._lock:
            if self._loaded and self._kokoro is not None:
                return
            self._loading = True

        try:
            m_path = TTS_MODELS_DIR / KOKORO_MODEL_FILE
            v_path = TTS_MODELS_DIR / KOKORO_VOICES_FILE
            if not (m_path.exists() and m_path.stat().st_size > 20_000_000):
                self._emit_status("Downloading Kokoro voice model…", True)
                self._download_file(KOKORO_MODEL_URL, m_path, "Kokoro voice")
            if not (v_path.exists() and v_path.stat().st_size > 5_000_000):
                self._emit_status("Downloading voice pack…", True)
                self._download_file(KOKORO_VOICES_URL, v_path, "voice pack")

            self._emit_status("Loading local voice…", True)
            t0 = time.perf_counter()
            import onnxruntime as ort
            from kokoro_onnx import Kokoro

            so = ort.SessionOptions()
            # 6 threads on hybrid Intel CPUs avoids E-core contention (same sweet spot as Parakeet)
            n_cores = os.cpu_count() or 4
            so.intra_op_num_threads = min(6, max(2, n_cores // 2 if n_cores >= 8 else n_cores))
            so.inter_op_num_threads = 1
            so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

            sess = ort.InferenceSession(str(m_path), sess_options=so, providers=["CPUExecutionProvider"])
            kokoro = Kokoro.from_session(sess, str(v_path))

            # Tiny 1-word warmup so first user Read-Aloud starts in ~400ms instead of ~3.5s
            try:
                kokoro.create("Hi.", voice="af_heart", speed=1.0, lang="en-us")
            except Exception:
                pass

            with self._lock:
                self._kokoro = kokoro
                self._loaded = True
            log.info("Kokoro-82M INT8 TTS ready in %.2fs", time.perf_counter() - t0)
            self._emit_status("Voice ready", False)
        finally:
            with self._lock:
                self._loading = False

    def warmup_if_cached_async(self) -> None:
        if not is_tts_model_cached() or self.is_ready or self._loading:
            return

        def _bg() -> None:
            try:
                self.ensure_loaded()
            except Exception:
                log.exception("Background TTS warmup failed")

        threading.Thread(target=_bg, daemon=True, name="TTSWarmup").start()

    # --- Streaming Read-Aloud Playback ---

    def speak(self, text: str, voice: str = "af_heart", speed: float = 1.0) -> bool:
        chunks = split_into_speech_chunks(text)
        if not chunks:
            return False

        with self._lock:
            self._session_id += 1
            sid = self._session_id
            self._voice = voice or "af_heart"
            self._speed = max(0.6, min(2.2, float(speed)))
            self._paused = False
            self._pause_event.set()

        self._emit_state("loading" if not self.is_ready else "reading")
        threading.Thread(
            target=self._run_session,
            args=(sid, chunks, self._voice),
            daemon=True,
            name=f"TTSSession-{sid}",
        ).start()
        return True

    def pause(self) -> bool:
        """Pause active playback in-place (preserving exact sample position). Returns True if newly paused."""
        with self._lock:
            if self._state in ("reading", "loading"):
                self._paused = True
                self._pause_event.clear()
                new_st = "paused"
            else:
                return False
        self._emit_levels([0.0] * NUM_BARS)
        self._emit_state(new_st)
        return True

    def resume(self) -> bool:
        """Resume paused playback from the exact paused position. Returns True if resumed."""
        with self._lock:
            if self._state == "paused":
                self._paused = False
                self._pause_event.set()
                new_st = "reading"
            else:
                return False
        self._emit_state(new_st)
        return True

    def toggle_pause(self) -> None:
        with self._lock:
            is_paused = self._state == "paused"
        if is_paused:
            self.resume()
        else:
            self.pause()

    def stop(self) -> None:
        with self._lock:
            self._session_id += 1
            self._paused = False
            self._pause_event.set()
            was_active = self._state != "idle"
        self._emit_levels([0.0] * NUM_BARS)
        if was_active:
            self._emit_state("idle")

    def _is_current(self, sid: int) -> bool:
        return sid == self._session_id

    def _run_session(self, sid: int, chunks: list[str], voice: str) -> None:
        try:
            self.ensure_loaded()
            if not self._is_current(sid):
                return

            kokoro = self._kokoro
            if kokoro is None:
                raise RuntimeError("TTS model failed to initialize")

            avail = set(kokoro.get_voices())
            use_voice = voice if voice in avail else ("af_heart" if "af_heart" in avail else next(iter(avail)))
            lang = voice_lang(use_voice)

            audio_q: queue.Queue[Optional[tuple[np.ndarray, int]]] = queue.Queue(maxsize=3)
            prod_error: list[Exception] = []

            def _producer() -> None:
                try:
                    for idx, chunk in enumerate(chunks):
                        if not self._is_current(sid):
                            break
                        cur_speed = self._speed
                        t0 = time.perf_counter()
                        samples, sr = kokoro.create(chunk, voice=use_voice, speed=cur_speed, lang=lang)
                        el = (time.perf_counter() - t0) * 1000.0
                        log.info(
                            "TTS chunk %d/%d (%d chars -> %.2fs audio) in %.0fms",
                            idx + 1,
                            len(chunks),
                            len(chunk),
                            len(samples) / max(1, sr),
                            el,
                        )
                        if not self._is_current(sid):
                            break
                        # Put with cancellation polling so stop() never blocks producer
                        item = (np.asarray(samples, dtype=np.float32), int(sr))
                        while self._is_current(sid):
                            try:
                                audio_q.put(item, timeout=0.15)
                                break
                            except queue.Full:
                                continue
                except Exception as exc:
                    prod_error.append(exc)
                finally:
                    while True:
                        try:
                            audio_q.put(None, timeout=0.15)
                            break
                        except queue.Full:
                            if not self._is_current(sid):
                                break

            threading.Thread(target=_producer, daemon=True, name=f"TTSProducer-{sid}").start()

            if self._pause_event.is_set():
                self._emit_state("reading")
            else:
                self._emit_state("paused")
            stream: Optional[sd.OutputStream] = None
            stream_sr = 0
            frame_sz = 1024  # ~42ms frames at 24kHz -> snappy pause/stop & silky 24fps FFT updates!

            try:
                while self._is_current(sid):
                    try:
                        item = audio_q.get(timeout=0.12)
                    except queue.Empty:
                        continue
                    if item is None:
                        break

                    samples, sr = item
                    if not self._is_current(sid):
                        break

                    if stream is None or sr != stream_sr:
                        if stream is not None:
                            stream.stop()
                            stream.close()
                        stream_sr = sr
                        stream = sd.OutputStream(samplerate=sr, channels=1, dtype="float32", blocksize=frame_sz)
                        stream.start()

                    # Stream frames with instant Pause/Resume & Stop responsiveness + live FFT!
                    pos = 0
                    total = samples.shape[0]
                    while pos < total and self._is_current(sid):
                        if not self._pause_event.is_set():
                            # Write silence briefly or wait cleanly while paused
                            self._emit_levels([0.0] * NUM_BARS)
                            self._pause_event.wait(timeout=0.10)
                            continue
                        end = min(total, pos + frame_sz)
                        block = samples[pos:end]
                        pos = end
                        self._emit_levels(_compute_fft_bars(block))
                        stream.write(block.reshape(-1, 1))

                    # Subtle natural 90ms breath between streamed sentences
                    if self._is_current(sid) and stream is not None:
                        silence = np.zeros((int(stream_sr * 0.09), 1), dtype=np.float32)
                        self._emit_levels([0.0] * NUM_BARS)
                        stream.write(silence)

                if prod_error and self._is_current(sid):
                    raise prod_error[0]
            finally:
                if stream is not None:
                    try:
                        stream.stop()
                        stream.close()
                    except Exception:
                        pass
                self._emit_levels([0.0] * NUM_BARS)
                if self._is_current(sid):
                    self._emit_state("idle")

        except Exception as exc:
            log.exception("TTS playback failed")
            self._emit_levels([0.0] * NUM_BARS)
            if self._is_current(sid):
                self._emit_state("idle")
                if self._on_error:
                    try:
                        self._on_error(str(exc))
                    except Exception:
                        pass
