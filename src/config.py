"""Persistent JSON configuration for Orate."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


APP_NAME = "Orate"
APPDATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
CONFIG_PATH = APPDATA_DIR / "config.json"


# Available local STT models
MODEL_CATALOG = [
    {
        "id": "parakeet-tdt-0.6b-v3",
        "name": "Parakeet TDT 0.6B v3 (INT8)",
        "engine": "onnx-asr",
        "repo_model": "nemo-parakeet-tdt-0.6b-v3",
        "quantization": "int8",
        "size_label": "~650 MB",
        "languages_label": "English + 25 European languages",
        "description": "Fastest & most accurate on CPU (~0.3s latency, 6.3% WER, auto punctuation).",
        "supports_language_hint": False,
    },
    {
        "id": "whisper-large-v3-turbo",
        "name": "Whisper Large-v3-Turbo (INT8)",
        "engine": "faster-whisper",
        "repo_model": "large-v3-turbo",
        "quantization": "int8",
        "size_label": "~810 MB",
        "languages_label": "99 languages (incl. Hindi, Hinglish, Asian)",
        "description": "Best local multilingual accuracy with Silero VAD anti-hallucination.",
        "supports_language_hint": True,
    },
    {
        "id": "whisper-small",
        "name": "Whisper Small (INT8)",
        "engine": "faster-whisper",
        "repo_model": "small",
        "quantization": "int8",
        "size_label": "~250 MB",
        "languages_label": "99 languages (faster multilingual on CPU)",
        "description": "Lightweight multilingual fallback for rapid Hindi/Hinglish on CPU.",
        "supports_language_hint": True,
    },
]

WHISPER_LANGUAGES = [
    ("auto", "Auto-detect (Multilingual / Hinglish)"),
    ("en", "English"),
    ("hi", "Hindi (Devanagari)"),
    ("es", "Spanish"),
    ("fr", "French"),
    ("de", "German"),
    ("it", "Italian"),
    ("pt", "Portuguese"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("zh", "Chinese"),
    ("ar", "Arabic"),
    ("ru", "Russian"),
]

HOTKEY_PRESETS = [
    {"id": "lctrl+lwin", "label": "Ctrl + Win", "vks": [162, 91]},
    {"id": "ralt", "label": "Right Alt", "vks": [165]},
    {"id": "capslock", "label": "Caps Lock", "vks": [20]},
    {"id": "lctrl+space", "label": "Ctrl + Space", "vks": [162, 32]},
    {"id": "f9", "label": "F9", "vks": [120]},
]

TTS_HOTKEY_PRESETS = [
    {"id": "lalt+lwin", "label": "Alt + Win", "vks": [164, 91]},
    {"id": "lctrl+lshift+r", "label": "Ctrl + Shift + R", "vks": [162, 160, 82]},
    {"id": "lalt+lshift+r", "label": "Alt + Shift + R", "vks": [164, 160, 82]},
    {"id": "f10", "label": "F10", "vks": [121]},
]


def get_model_info(model_id: str) -> dict[str, Any]:
    for m in MODEL_CATALOG:
        if m["id"] == model_id:
            return m
    return MODEL_CATALOG[0]


@dataclass
class AppConfig:
    # Model settings
    model_id: str = "parakeet-tdt-0.6b-v3"
    whisper_language: str = "auto"

    # Hotkey settings (Windows Virtual Key codes)
    # Default: Left Ctrl (162) + Left Win (91) — exact Wispr Flow Windows default!
    ptt_vks: list[int] = field(default_factory=lambda: [162, 91])
    ptt_label: str = "Ctrl + Win"
    # While holding PTT, tap Space (32) or Left Alt (164) to lock hands-free
    hands_free_lock_vks: list[int] = field(default_factory=lambda: [32, 164])
    # Dedicated hands-free toggle shortcut (optional; empty = disabled, use lock key or pill click)
    hands_free_toggle_vks: list[int] = field(default_factory=lambda: [162, 91, 164])
    # Quick replay shortcuts matching Wispr Flow Windows defaults
    paste_last_vks: list[int] = field(default_factory=lambda: [160, 164, 90])   # Shift + Alt + Z
    copy_last_vks: list[int] = field(default_factory=lambda: [160, 164, 88])    # Shift + Alt + X

    # Local Read-Aloud (TTS — Kokoro-82M INT8 ONNX) settings
    tts_vks: list[int] = field(default_factory=lambda: [164, 91])               # Alt + Win
    tts_label: str = "Alt + Win"
    tts_voice: str = "af_heart"
    tts_speed: float = 1.0

    # Audio & Mic settings
    mic_device_name: str = ""   # Empty string = System Default
    enable_sounds: bool = True
    mute_system_audio: bool = True

    # Floating Pill UX settings
    hide_pill_when_idle: bool = False  # Show subtle minimal pill at bottom by default; toggleable to hide when idle
    dock_edge: str = "bottom"          # "bottom" or "top"
    follow_active_monitor: bool = True

    # Text Injection & Adaptive Dictionary settings
    restore_clipboard: bool = True
    add_trailing_space: bool = False
    auto_learn_edits: bool = True

    # System
    launch_at_startup: bool = False
    last_transcript: str = ""

    def save(self) -> None:
        APPDATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CONFIG_PATH)

    @classmethod
    def load(cls) -> "AppConfig":
        if not CONFIG_PATH.exists():
            cfg = cls()
            cfg.save()
            return cfg
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
            filtered = {k: v for k, v in data.items() if k in valid_fields}
            return cls(**filtered)
        except Exception:
            return cls()
