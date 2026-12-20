<div align="center">

<img src="docs/screenshots/floating-pill.png" alt="Orate floating pill states" width="820" />

# Orate

**Fast, 100% local speech-to-text dictation for Windows — built for privacy.**

Hold `Ctrl + Win` anywhere on Windows, speak naturally, and release to paste directly at your cursor.<br/>
**Zero cloud servers. Zero accounts. Zero telemetry. Zero AI rewriting.**

[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=flat-square&logo=windows)](../../releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-34D399?style=flat-square)](LICENSE)
[![100% Offline](https://img.shields.io/badge/Privacy-100%25%20Offline-10B981?style=flat-square)](#-built-for-privacy)

[Download Latest Release (v1.2.0)](../../releases/latest) · [Features](#-features) · [Shortcuts](#%EF%B8%8F-shortcuts) · [Build From Source](#-build-from-source)

</div>

---

<p align="center">
  <img src="docs/screenshots/dashboard-home.png" alt="Orate Dashboard Home" width="880" />
</p>

## Why Orate?

Most modern dictation tools stream every word you say to remote cloud servers, require subscriptions/accounts, or silently rewrite your words with an LLM.

**Orate** gives you the effortless floating-pill ergonomics of Wispr Flow—powered entirely by state-of-the-art **on-device speech-to-text** running locally on your CPU:

- **Blazing fast on ordinary laptops**: Powered by **NVIDIA Parakeet TDT 0.6B v3 (INT8 ONNX)** running at **18×–21× real-time** on an Intel i5 laptop CPU (no dedicated GPU needed).
- **Instant even on long speeches**: Live silence-boundary streaming transcribes completed sentences in the background *while you're still speaking*, keeping post-release wait times around **~200–350 ms** even for 60-second dictations.
- **99-language multilingual option built-in**: Switch to **Whisper Large-v3-Turbo (INT8)** or **Whisper Small (INT8)** with Silero VAD in one click for Hindi, Hinglish, Mandarin, Japanese, Arabic, and 95+ more languages.

---

## 🔒 Built for Privacy

- **100% on-device inference** — All speech recognition runs locally via ONNX Runtime / CTranslate2.
- **No audio stored** — Microphone audio lives only in RAM during transcription and is discarded immediately.
- **No accounts, no subscriptions, no telemetry** — Zero outbound network calls after downloading your chosen open-source model weights.
- **Local-only history** — Transcripts are saved strictly in your local SQLite database (`%APPDATA%\Orate\history.sqlite`) with 1-click export (`.txt` / `.json`) and 1-click full wipe.

---

## ✨ Features

- **Minimal Obsidian Floating Pill** — Always-on-top, non-focus-stealing Win32 overlay with 60 FPS live 11-bar speech-reactive waveform, click-through transparency outside the pill, 0% idle CPU sleep, and optional auto-hide when idle.
- **Push-to-Talk & Hands-Free Mode** — Hold `Ctrl + Win` (with clean Windows Start Menu suppression) or lock into Hands-Free mode with on-pill Cancel (`×`) and Stop controls.
- **Clipboard-Preserving Auto-Paste** — Reliably pastes Unicode text into Chrome, VS Code, Slack, Discord, terminals, and Win32 apps, then restores your previous clipboard.
- **Auto-Mute While Dictating** — Automatically mutes system playback while you speak so your mic doesn't pick up music/videos, and restores audio the instant you release.
- **Dashboard & Analytics** — Searchable date-grouped transcript timeline, starring, copying, words dictated, speaking WPM, time saved, and local latency metrics.

<details>
<summary><strong>More Screenshots (Models & Settings)</strong></summary>
<br/>
<p align="center">
  <img src="docs/screenshots/dashboard-models.png" alt="Orate Local Speech Models" width="840" /><br/><br/>
  <img src="docs/screenshots/dashboard-settings.png" alt="Orate Settings" width="840" />
</p>
</details>

---

## ⌨️ Shortcuts

| Shortcut | Action |
| :--- | :--- |
| **Hold `Ctrl + Win`** *(customizable)* | Push-to-Talk — speak and release to paste at your cursor |
| **`Space` or `Alt`** *(while holding PTT)* | Lock into **Hands-Free** mode (or click the floating pill) |
| **Tap `Ctrl + Win`** *(during Hands-Free)* | Stop recording and paste (or click the red Stop button) |
| **`Esc`** | Cancel recording immediately without pasting |
| **`Shift + Alt + Z`** | Paste your last dictation again |
| **`Shift + Alt + X`** | Copy your last dictation to clipboard |

Preset hotkeys (`Ctrl + Win`, `Right Alt`, `Caps Lock`, `Ctrl + Space`, `F9`) and a custom hotkey recorder are available in **Settings**.

---

## 📦 Installation (Windows 10 / 11)

1. Go to the **[Releases](../../releases/latest)** page.
2. Download either:
   - **`Orate-Setup-1.2.0.exe`** — Recommended per-user Windows installer (no Administrator/UAC prompt required; optional Desktop shortcut & Start with Windows).
   - **`Orate-1.2.0-win64.zip`** — Portable build; extract and run `Orate.exe`.
3. On first launch, Orate downloads the default **Parakeet TDT 0.6B v3 (INT8)** model (~650 MB) once from Hugging Face and runs 100% offline thereafter.

> **Note on Windows SmartScreen**: Because Orate is a free, unsigned open-source build, Windows Defender SmartScreen may show *"Windows protected your PC"* on first run. Click **More info → Run anyway** (or verify against `SHA256SUMS.txt` / build from source below).

---

## 🛠️ Build From Source

Requires **Python 3.10+** on Windows:

```powershell
git clone https://github.com/CryTTT/orate.git
cd orate
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Build Standalone `.exe` & Installer

```powershell
pip install pyinstaller
pyinstaller --clean --noconfirm orate.spec
# Optional: compile Inno Setup 6 installer
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.2.0 installer\orate.iss
```

---

## Local Speech Models

| Model | Size | Languages | Best For |
| :--- | :--- | :--- | :--- |
| **NVIDIA Parakeet TDT 0.6B v3 (INT8)** *(Default)* | ~650 MB | English + 25 European | Fastest & most accurate on CPU (~18–21× real-time, auto punctuation) |
| **Whisper Large-v3-Turbo (INT8)** | ~810 MB | 99 languages | Best multilingual accuracy (incl. Hindi, Hinglish, Asian languages) |
| **Whisper Small (INT8)** | ~250 MB | 99 languages | Faster lightweight multilingual option on CPU |

---

## License

[MIT](LICENSE) — free to use, modify, and share.
