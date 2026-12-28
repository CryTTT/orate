<div align="center">

<img src="docs/screenshots/floating-pill.png" alt="Orate floating pill states" width="820" />

# Orate

**Fast, 100% local speech-to-text dictation & read-aloud for Windows — built for privacy.**

Hold `Ctrl + Win` anywhere on Windows to dictate at your cursor, or select any text and press `Alt + Win` to hear it read aloud.<br/>
**Zero cloud servers. Zero accounts. Zero telemetry. Zero AI rewriting.**

[![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=flat-square&logo=windows)](../../releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-34D399?style=flat-square)](LICENSE)
[![100% Offline](https://img.shields.io/badge/Privacy-100%25%20Offline-10B981?style=flat-square)](#-built-for-privacy)

[Download Latest Release (v1.4.0)](../../releases/latest) · [Features](#-features) · [Shortcuts](#%EF%B8%8F-shortcuts) · [Build From Source](#-build-from-source)

</div>

---

<p align="center">
  <img src="docs/screenshots/dashboard-home.png" alt="Orate Dashboard Home" width="880" />
</p>

## Why Orate?

Most modern voice tools stream every word you say or read to remote cloud servers, require subscriptions/accounts, or silently rewrite your words with an LLM.

**Orate** gives you the effortless floating-pill ergonomics of Wispr Flow—powered entirely by state-of-the-art **on-device speech-to-text and neural text-to-speech** running locally on your CPU:

- **Blazing fast dictation on ordinary laptops**: Powered by **NVIDIA Parakeet TDT 0.6B v3 (INT8 ONNX)** running at **18×–21× real-time** on an Intel i5 laptop CPU (no dedicated GPU needed).
- **Instant even on long speeches, with natural pause punctuation**: Live silence-boundary streaming transcribes completed sentences in the background *while you're still speaking*, keeping post-release wait times around **~200–350 ms** even for 60-second dictations — without inserting false full stops on brief mid-sentence breaths.
- **100% local neural Read-Aloud**: Select any text in any app and press `Alt + Win` to listen with **Kokoro-82M (INT8 ONNX, Apache 2.0)** — 14 curated natural voices, ~2.8× real-time CPU streaming, real-time pause/resume & speed controls, and a built-in **Math, LaTeX, KaTeX & Symbol verbalizer** so equations, Unicode math (`(𝑁𝑐, 𝑁𝑟)`), code, URLs, units, and dates sound natural.
- **99-language multilingual option built-in**: Switch to **Whisper Large-v3-Turbo (INT8)** or **Whisper Small (INT8)** with Silero VAD in one click for Hindi, Hinglish, Mandarin, Japanese, Arabic, and 95+ more languages.

---

## 🔒 Built for Privacy

- **100% on-device inference** — All speech recognition and text-to-speech synthesis run locally via ONNX Runtime / CTranslate2.
- **No audio stored** — Microphone audio lives only in RAM during transcription and is discarded immediately.
- **No accounts, no subscriptions, no telemetry** — Zero outbound network calls after downloading your chosen open-source model weights.
- **Local-only history** — Transcripts are saved strictly in your local SQLite database (`%APPDATA%\Orate\history.sqlite`) with 1-click export (`.txt` / `.json`) and 1-click full wipe.

---

## ✨ Features

- **Minimal Obsidian Floating Pill (Dictate + Read-Aloud + Instant Recovery)** — Always-on-top, non-focus-stealing Win32 overlay with 60 FPS live 11-bar waveforms (incoming mic & outgoing speech), click-through transparency outside the pill, 0% idle CPU sleep, on-pill **Pause / Resume / Speed (`0.85×–1.75×`) / Stop** controls during Read-Aloud, and one-click **Paste Last / Copy Last** recovery icons (`Shift+Alt+Z` / `Shift+Alt+X`).
- **Seamless Dictate-While-Listening** — Press `Ctrl + Win` while Read-Aloud is playing and Orate automatically pauses playback, dictates at your cursor, and resumes reading right where it left off.
- **Universal Math, LaTeX & Technical Speech Normalizer** — Spoken-English verbalizer (`<1 ms` local rules) that cleanly reads LaTeX (`\frac`, `\sqrt`, `\int`, `\sum`, Greek, sets), Unicode math italics & KaTeX/MathJax clipboard duplicates, powers/subscripts, currencies, units (`16kHz`, `650MB`, `v1.4.0`), dates, URLs, and code identifiers.
- **Interactive 3D Shima Enaga Companion & Soft Sanctuary UI** — A sweet, serene twilight-silk workspace featuring an 8-frame studio-3D Shima Enaga snow-fairy bird that reacts live to your voice, read-aloud playback, cursor, petting, and poking — with transcripts tucked cleanly into a collapsible pull-up drawer (with hover-to-play audio on any saved transcript).
- **100% Local Auto-Learning Dictionary** — When you edit a pasted word in any app, Orate quietly learns your correction locally (via Windows UI Automation) and applies it automatically on future dictations (`%APPDATA%\Orate\dictionary.json`).
- **Push-to-Talk & Hands-Free Mode** — Hold `Ctrl + Win` (with clean Windows Start Menu suppression and click-to-rebind shortcut chips for both Dictate and Read Aloud) or lock into Hands-Free mode with on-pill Cancel (`×`) and Stop controls.
- **Clipboard-Preserving Auto-Paste & Text Capture** — Reliably pastes Unicode text into Chrome, VS Code, Slack, Discord, terminals, and Win32 apps, and captures selected text for Read-Aloud — always restoring your previous clipboard.
- **Race-Free Auto-Mute While Dictating** — Automatically mutes system playback while you speak so your mic doesn't pick up music/videos, and reliably restores speakers before you listen or read aloud.

<details>
<summary><strong>More Screenshots (Transcript Drawer, Models & Settings)</strong></summary>
<br/>
<p align="center">
  <img src="docs/screenshots/dashboard-drawer.png" alt="Orate Pull-Up Transcript Drawer" width="840" /><br/><br/>
  <img src="docs/screenshots/dashboard-models.png" alt="Orate Local Speech & Read-Aloud Models" width="840" /><br/><br/>
  <img src="docs/screenshots/dashboard-settings.png" alt="Orate Settings, Shortcuts & Auto-Learning Dictionary" width="840" />
</p>
</details>

---

## ⌨️ Shortcuts

| Shortcut | Action |
| :--- | :--- |
| **Hold `Ctrl + Win`** *(customizable)* | Push-to-Talk — speak and release to paste at your cursor (auto-pauses Read-Aloud & resumes after) |
| **Tap `Alt + Win`** *(customizable)* | **Read Aloud** — reads your currently selected text locally (tap again to pause/resume) |
| **`Space` or `Alt`** *(while holding PTT)* | Lock into **Hands-Free** mode (or click the floating pill) |
| **Tap `Ctrl + Win`** *(during Hands-Free)* | Stop recording and paste (or click the red Stop button) |
| **`Esc`** | Cancel dictation or stop Read-Aloud immediately |
| **`Shift + Alt + Z`** | Paste your last dictation again |
| **`Shift + Alt + X`** | Copy your last dictation to clipboard |

Preset hotkeys and a custom hotkey recorder for both **Dictate** and **Read Aloud** are available in **Settings**.

---

## 📦 Installation (Windows 10 / 11)

1. Go to the **[Releases](../../releases/latest)** page.
2. Download either:
   - **`Orate-Setup-1.4.0.exe`** — Recommended per-user Windows installer (no Administrator/UAC prompt required; optional Desktop shortcut & Start with Windows).
   - **`Orate-1.4.0-win64.zip`** — Portable build; extract and run `Orate.exe`.
3. On first launch, Orate downloads the default **Parakeet TDT 0.6B v3 (INT8)** model (~650 MB) once from Hugging Face — and downloads **Kokoro-82M (INT8)** (~115 MB) on first Read-Aloud — then runs 100% offline thereafter.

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
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" /DAppVersion=1.4.0 installer\orate.iss
```

---

## Local AI Models

| Model | Role | Size | Languages / Voices | Best For |
| :--- | :--- | :--- | :--- | :--- |
| **NVIDIA Parakeet TDT 0.6B v3 (INT8)** *(Default)* | Speech-to-Text | ~650 MB | English + 25 European | Fastest & most accurate on CPU (~18–21× real-time, auto punctuation) |
| **Whisper Large-v3-Turbo (INT8)** | Speech-to-Text | ~810 MB | 99 languages | Best multilingual accuracy (incl. Hindi, Hinglish, Asian languages) |
| **Whisper Small (INT8)** | Speech-to-Text | ~250 MB | 99 languages | Faster lightweight multilingual option on CPU |
| **Kokoro-82M v1.0 (INT8 ONNX, Apache 2.0)** | Read-Aloud (TTS) | ~115 MB | 14 curated voices (US/UK) | Expressive low-latency local Read-Aloud (~2.8× real-time on CPU) |

---

## License

[MIT](LICENSE) — free to use, modify, and share.
