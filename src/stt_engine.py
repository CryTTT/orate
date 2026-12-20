"""Unified local Speech-to-Text engine supporting:
1. NVIDIA Parakeet TDT 0.6B v3 (INT8 ONNX via onnx-asr) - Default, fastest & best WER on CPU
2. OpenAI Whisper Large-v3-Turbo / Small (INT8 via faster-whisper + Silero VAD) - 99 languages incl. Hindi/Hinglish
"""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from .config import get_model_info

SAMPLE_RATE = 16000


def is_model_cached(model_id: str) -> bool:
    """Return True if the model's Hugging Face cache folder is already present locally."""
    info = get_model_info(model_id)
    hf_cache = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    if not hf_cache.exists():
        return False
    repo_hint = info["repo_model"].lower()
    if info["id"] == "parakeet-tdt-0.6b-v3":
        key = "parakeet-tdt-0.6b-v3"
    elif info["id"] == "whisper-large-v3-turbo":
        key = "faster-whisper-large-v3-turbo"
    elif info["id"] == "whisper-small":
        key = "faster-whisper-small"
    else:
        key = repo_hint
    for entry in hf_cache.iterdir():
        if entry.is_dir() and key in entry.name.lower():
            snaps = entry / "snapshots"
            if snaps.exists() and any(snaps.iterdir()):
                return True
    return False


def stitch_transcript_parts(parts: list[str]) -> str:
    """Cleanly join live-streamed transcript chunks without duplicate boundary words or odd spacing."""
    cleaned = [re.sub(r"\s+", " ", p).strip() for p in parts if p and p.strip()]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]

    merged = cleaned[0]
    for nxt in cleaned[1:]:
        # Deduplicate exact 1-word overlap at chunk boundary (rare edge case during continuous speech)
        prev_words = merged.split()
        next_words = nxt.split()
        if prev_words and next_words:
            w_prev = re.sub(r"[^\w]", "", prev_words[-1]).lower()
            w_next = re.sub(r"[^\w]", "", next_words[0]).lower()
            if w_prev and w_prev == w_next and len(w_prev) >= 3:
                nxt = " ".join(next_words[1:]).strip()
                if not nxt:
                    continue
        if nxt[0] in ",.!?;:":
            merged = merged + nxt
        else:
            merged = merged + " " + nxt

    merged = re.sub(r"\s+([,.!?;:])", r"\1", merged)
    return re.sub(r"\s+", " ", merged).strip()

# Common Whisper hallucination artifacts on near-silent clips
_WHISPER_HALLUCINATION_RE = re.compile(
    r"^\s*("
    r"thank(s| you)( very much| for watching| for listening)?[.!]*"
    r"|you[.!]*"
    r"|bye[.!]*"
    r"|subtitles by.*"
    r"|transcribed by.*"
    r"|www\..*"
    r"|\.+|\?+|!+"
    r")\s*$",
    re.IGNORECASE,
)


def _trim_silence(audio: np.ndarray, sr: int = SAMPLE_RATE, threshold: float = 0.004, pad_s: float = 0.18) -> np.ndarray:
    """Trim excessive leading/trailing silence while keeping clean breathing padding."""
    if audio.size == 0:
        return audio
    abs_a = np.abs(audio)
    # 20ms frame RMS
    hop = int(sr * 0.02)
    if audio.size <= hop * 2:
        return audio
    n_frames = audio.size // hop
    frames = abs_a[: n_frames * hop].reshape(n_frames, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    voiced = np.where(rms > threshold)[0]
    if voiced.size == 0:
        return np.zeros(0, dtype=np.float32)
    pad_samples = int(sr * pad_s)
    start = max(0, int(voiced[0]) * hop - pad_samples)
    end = min(audio.size, int(voiced[-1] + 1) * hop + pad_samples)
    return audio[start:end]


def _chunk_long_audio(audio: np.ndarray, sr: int = SAMPLE_RATE, max_chunk_s: float = 45.0) -> list[np.ndarray]:
    """Split very long recordings on low-energy silence dips so RAM stays low and accuracy stays high."""
    max_samples = int(sr * max_chunk_s)
    if audio.size <= max_samples:
        return [audio]

    chunks: list[np.ndarray] = []
    pos = 0
    search_window = int(sr * 6.0)
    frame_len = int(sr * 0.05)

    while pos < audio.size:
        end = min(audio.size, pos + max_samples)
        if end < audio.size:
            # Find quietest 50ms window in the last 6 seconds of this chunk
            win_start = max(pos + int(sr * 10.0), end - search_window)
            seg = audio[win_start:end]
            n_f = seg.size // frame_len
            if n_f > 0:
                energies = np.mean(seg[: n_f * frame_len].reshape(n_f, frame_len) ** 2, axis=1)
                best_idx = int(np.argmin(energies))
                end = win_start + best_idx * frame_len + frame_len // 2
        chunks.append(audio[pos:end])
        pos = end
    return chunks


class LocalSTTEngine:
    """Thread-safe local speech-to-text manager with lazy/background loading & hot model switching."""

    def __init__(self, on_status: Optional[Callable[[str, bool], None]] = None) -> None:
        """on_status(message, is_busy): notifies UI during download/load."""
        self._on_status = on_status
        self._lock = threading.Lock()
        self._loaded_model_id: Optional[str] = None
        self._engine_kind: Optional[str] = None
        self._model = None
        self._is_loading = False

    @property
    def loaded_model_id(self) -> Optional[str]:
        return self._loaded_model_id

    @property
    def is_ready(self) -> bool:
        return self._model is not None and not self._is_loading

    @property
    def is_loading(self) -> bool:
        return self._is_loading

    def _notify(self, msg: str, busy: bool) -> None:
        if self._on_status is not None:
            try:
                self._on_status(msg, busy)
            except Exception:
                pass

    def load_model(self, model_id: str) -> None:
        """Load (and download if needed) the specified local model."""
        with self._lock:
            if self._loaded_model_id == model_id and self._model is not None:
                return

            info = get_model_info(model_id)
            self._is_loading = True

            # Skip Hugging Face network revalidation when weights are already cached locally
            # (cuts cold start from ~10s to ~3s and keeps Orate fully offline).
            offline = is_model_cached(model_id)
            os.environ["HF_HUB_OFFLINE"] = "1" if offline else "0"
            try:
                import huggingface_hub.constants as _hfc

                _hfc.HF_HUB_OFFLINE = offline
            except Exception:
                pass
            self._model = None
            self._loaded_model_id = None
            self._engine_kind = None

            short_name = info["name"].split("(")[0].strip()
            self._notify(f"Loading {short_name}…", True)

            try:
                # Optimal CPU threading for modern Intel hybrid P+E CPUs:
                # 4-6 threads avoids E-core oversubscription (~2x faster on Alder Lake i5-1245U!)
                logical = os.cpu_count() or 8
                cpu_threads = min(6, max(2, logical // 2))

                if info["engine"] == "onnx-asr":
                    import onnxruntime as ort
                    import onnx_asr

                    sess_opts = ort.SessionOptions()
                    sess_opts.intra_op_num_threads = cpu_threads
                    sess_opts.inter_op_num_threads = 1
                    sess_opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                    sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

                    try:
                        model = onnx_asr.load_model(
                            info["repo_model"],
                            quantization=info.get("quantization", "int8"),
                            providers=["CPUExecutionProvider"],
                            sess_options=sess_opts,
                        )
                    except TypeError:
                        model = onnx_asr.load_model(
                            info["repo_model"],
                            quantization=info.get("quantization", "int8"),
                        )

                    # Warm up ONNX memory arena on a realistic 2.5s slice so the very first real dictation
                    # runs at full 20x real-time speed (~300ms instead of paying first-allocation latency!)
                    try:
                        model.recognize(np.zeros(int(SAMPLE_RATE * 2.5), dtype=np.float32), sample_rate=SAMPLE_RATE)
                    except Exception:
                        pass

                    self._model = model
                    self._engine_kind = "onnx-asr"

                elif info["engine"] == "faster-whisper":
                    from faster_whisper import WhisperModel

                    model = WhisperModel(
                        info["repo_model"],
                        device="cpu",
                        compute_type=info.get("quantization", "int8"),
                        cpu_threads=cpu_threads,
                        num_workers=1,
                    )
                    self._model = model
                    self._engine_kind = "faster-whisper"
                else:
                    raise ValueError(f"Unsupported engine: {info['engine']}")

                self._loaded_model_id = model_id
                self._notify("", False)
            except Exception as exc:
                self._model = None
                self._loaded_model_id = None
                self._engine_kind = None
                self._notify(f"Model error: {exc}", False)
                raise
            finally:
                self._is_loading = False

    def transcribe(
        self,
        audio: np.ndarray,
        model_id: str,
        whisper_language: str = "auto",
        initial_prompt: str = "",
    ) -> tuple[str, float]:
        """Transcribe 16kHz float32 mono audio. Returns (text, elapsed_seconds)."""
        if audio.size < int(SAMPLE_RATE * 0.15):
            return "", 0.0

        trimmed = _trim_silence(audio, SAMPLE_RATE)
        if trimmed.size < int(SAMPLE_RATE * 0.12):
            return "", 0.0

        # Ensure model is loaded
        if self._loaded_model_id != model_id or self._model is None:
            self.load_model(model_id)

        t0 = time.perf_counter()
        with self._lock:
            if self._model is None:
                return "", 0.0

            if self._engine_kind == "onnx-asr":
                chunks = _chunk_long_audio(trimmed, SAMPLE_RATE, max_chunk_s=50.0)
                parts: list[str] = []
                for ch in chunks:
                    res = self._model.recognize(ch, sample_rate=SAMPLE_RATE)
                    txt = res if isinstance(res, str) else str(res)
                    txt = txt.strip()
                    if txt:
                        parts.append(txt)
                text = " ".join(parts).strip()

            elif self._engine_kind == "faster-whisper":
                lang = None if (not whisper_language or whisper_language == "auto") else whisper_language
                segments, _info = self._model.transcribe(
                    trimmed,
                    language=lang,
                    initial_prompt=initial_prompt or None,
                    beam_size=1,
                    best_of=1,
                    temperature=0.0,
                    vad_filter=True,
                    vad_parameters={
                        "min_silence_duration_ms": 350,
                        "speech_pad_ms": 200,
                    },
                    condition_on_previous_text=False,
                    no_speech_threshold=0.55,
                )
                parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
                text = " ".join(parts).strip()
                # Filter classic short-clip Whisper hallucinations on low-energy audio
                if text and trimmed.size < SAMPLE_RATE * 2.5 and _WHISPER_HALLUCINATION_RE.match(text):
                    if float(np.sqrt(np.mean(trimmed * trimmed))) < 0.012:
                        text = ""
            else:
                text = ""

        elapsed = time.perf_counter() - t0
        # Normalize whitespace cleanly
        text = re.sub(r"\s+", " ", text).strip()
        return text, elapsed
