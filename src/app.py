"""Main Orate coordinator wiring hotkeys, audio, local STT, pill UI, tray, history, and Dashboard."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Optional

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication

from .audio import AudioRecorder
from .config import AppConfig
from .dashboard import OrateDashboard
from .dictionary import DictionaryStore
from .edit_watcher import PostPasteEditWatcher
from .history import HistoryStore
from .hotkeys import GlobalHotkeyManager
from .injector import capture_selected_text, get_foreground_hwnd, get_window_app_name, paste_text, set_clipboard_text
from .pill import FlowPill
from .sounds import SoundPlayer
from .startup import set_startup_enabled
from .stt_engine import LocalSTTEngine, stitch_transcript_parts
from .tray import TrayController
from .tts_engine import TTS_SPEED_STEPS, LocalTTSEngine
from .volume import SystemAudioMuter

log = logging.getLogger("orate.app")
IPC_SERVER_NAME = "Orate_IPC_v1"


class OrateApp(QObject):
    """Coordinates the pure local speech-to-text pipeline and Dashboard."""

    _sig_hotkey = Signal(str, object)
    _sig_levels = Signal(object)
    _sig_model_status = Signal(str, bool)
    _sig_transcription_done = Signal(str, float, float, str)  # text, wait_s, speech_dur_s, app_name
    _sig_transcription_error = Signal(str)
    _sig_learned_word = Signal(str, str)  # wrong, right
    _sig_tts_state = Signal(str)
    _sig_tts_levels = Signal(object)
    _sig_tts_status = Signal(str, bool)
    _sig_tts_error = Signal(str)
    _sig_tts_captured = Signal(str)

    def __init__(self, qt_app: QApplication, start_hidden: bool = False) -> None:
        super().__init__()
        self.qt_app = qt_app
        self.config = AppConfig.load()
        self.history = HistoryStore()
        self.dictionary = DictionaryStore()
        self.edit_watcher = PostPasteEditWatcher(self.dictionary, on_learned=self._on_learned_bg)

        # Logical state: "idle" | "ptt" | "hands_free" | "transcribing"
        self._state = "idle"
        self._tts_paused_for_stt = False
        self._rec_started_at = 0.0
        self._target_hwnd = 0
        self._target_app_name = ""
        self._active_model_load_id: Optional[str] = None

        # Live background streaming chunk pipeline
        self._session_id = 0
        self._mute_gen = 0
        self._session_parts: dict[int, list[str]] = {}
        self._stt_queue: queue.Queue = queue.Queue()
        self._stt_worker_running = True
        self._stt_worker = threading.Thread(target=self._stt_worker_loop, daemon=True, name="LiveSTTWorker")
        self._stt_worker.start()

        # Subsystems
        self.sounds = SoundPlayer()
        self.muter = SystemAudioMuter()
        self.recorder = AudioRecorder(
            on_levels=self._on_audio_levels_bg,
            on_chunk_ready=self._on_audio_chunk_bg,
        )
        self.stt = LocalSTTEngine(on_status=self._on_model_status_bg)
        self.tts = LocalTTSEngine(
            on_state=self._sig_tts_state.emit,
            on_levels=self._sig_tts_levels.emit,
            on_status=self._sig_tts_status.emit,
            on_error=self._sig_tts_error.emit,
        )
        self.tts.set_speed(self.config.tts_speed)

        # UI
        self.pill = FlowPill()
        self.tray = TrayController(self.config)
        self.dashboard = OrateDashboard(self.config, self.history, self.dictionary)

        # Global Win32 dual-engine hotkey manager
        self.hotkeys = GlobalHotkeyManager(
            ptt_vks=self.config.ptt_vks,
            hands_free_lock_vks=self.config.hands_free_lock_vks,
            paste_last_vks=self.config.paste_last_vks,
            copy_last_vks=self.config.copy_last_vks,
            tts_vks=self.config.tts_vks,
            on_event=self._on_hotkey_bg,
        )

        # Wire thread-safe bridges
        self._sig_hotkey.connect(self._handle_hotkey)
        self._sig_levels.connect(self.pill.update_levels)
        self._sig_levels.connect(self.dashboard.update_live_levels)
        self._sig_model_status.connect(self._handle_model_status)
        self._sig_transcription_done.connect(self._handle_transcription_done)
        self._sig_transcription_error.connect(self._handle_transcription_error)
        self._sig_learned_word.connect(self._handle_learned_word)
        self._sig_tts_state.connect(self._handle_tts_state)
        self._sig_tts_levels.connect(self._handle_tts_levels)
        self._sig_tts_status.connect(self._handle_tts_status)
        self._sig_tts_error.connect(self._handle_tts_error)
        self._sig_tts_captured.connect(self._handle_tts_captured)

        # Wire pill interactions
        self.pill.clicked_start.connect(self.start_hands_free)
        self.pill.clicked_stop.connect(self.finish_recording)
        self.pill.clicked_cancel.connect(self.cancel_recording)
        self.pill.clicked_paste_last.connect(self._paste_last)
        self.pill.clicked_copy_last.connect(self._copy_last)
        self.pill.clicked_tts_pause.connect(self.tts.toggle_pause)
        self.pill.clicked_tts_stop.connect(self.stop_read_aloud)
        self.pill.clicked_tts_speed.connect(self._cycle_tts_speed)
        self.pill.right_clicked.connect(self.tray.show_menu_at)
        self.pill.set_last_transcript(self.config.last_transcript)
        self.pill.set_tts_speed(self.config.tts_speed)

        # Wire tray menu
        self.tray.toggle_dictation.connect(self._toggle_hands_free)
        self.tray.read_selected.connect(self.trigger_read_aloud)
        self.tray.select_model.connect(self._select_model)
        self.tray.select_mic.connect(self._select_mic)
        self.tray.toggle_hide_idle.connect(self._set_hide_idle)
        self.tray.toggle_mute_audio.connect(self._set_mute_audio)
        self.tray.toggle_sounds.connect(self._set_sounds)
        self.tray.paste_last.connect(self._paste_last)
        self.tray.copy_last.connect(self._copy_last)
        self.tray.open_dashboard.connect(lambda: self.dashboard.open_page(0))
        self.tray.open_settings.connect(lambda: self.dashboard.open_page(2))
        self.tray.quit_app.connect(self.shutdown)

        # Wire dashboard
        self.dashboard.config_changed.connect(self._apply_config)
        self.dashboard.request_model_select.connect(self._select_model)
        self.dashboard.request_start_dictation.connect(self._toggle_hands_free)
        self.dashboard.request_speak_text.connect(self.speak_text)
        self.dashboard.request_stop_tts.connect(self.stop_read_aloud)
        self.dashboard.request_capture_start.connect(self.hotkeys.start_capture)
        self.dashboard.request_capture_stop.connect(self.hotkeys.stop_capture)

        # Single-instance IPC server so clicking Desktop icon brings Dashboard to front
        self._ipc = QLocalServer(self)
        QLocalServer.removeServer(IPC_SERVER_NAME)
        if self._ipc.listen(IPC_SERVER_NAME):
            self._ipc.newConnection.connect(self._on_ipc_connection)

        self._apply_pill_config()

        # Hotkeys are live immediately; the dual-engine watchdog keeps them reliable during model load.
        self.hotkeys.start()

        if not start_hidden:
            self.dashboard.open_page(0)

        # Pre-load local speech model silently, then install keyboard hook once imports finish
        self._load_model_async(self.config.model_id)

    def _on_ipc_connection(self) -> None:
        sock = self._ipc.nextPendingConnection()
        if sock is not None:
            sock.waitForReadyRead(200)
            sock.close()
            sock.deleteLater()
        self.dashboard.open_page(0)

    # --- Background Callback Bridges ---

    def _on_hotkey_bg(self, name: str, payload: object) -> None:
        self._sig_hotkey.emit(name, payload)

    def _on_audio_levels_bg(self, bars: list[float], rms: float) -> None:
        self._sig_levels.emit(bars)

    def _on_audio_chunk_bg(self, chunk: np.ndarray) -> None:
        sid = self._session_id
        self._stt_queue.put(("chunk", sid, chunk, self.config.model_id, self.config.whisper_language, 0.0, 0.0, ""))

    def _on_model_status_bg(self, message: str, busy: bool) -> None:
        self._sig_model_status.emit(message, busy)

    def _on_learned_bg(self, wrong: str, right: str) -> None:
        self._sig_learned_word.emit(wrong, right)

    def _handle_learned_word(self, wrong: str, right: str) -> None:
        self.dashboard.refresh_dictionary()
        self.dashboard.on_word_learned(right)
        if self._state == "idle":
            self.pill.show_toast(f'Learned "{right}"', duration_s=1.4)

    def _stt_worker_loop(self) -> None:
        while self._stt_worker_running:
            try:
                item = self._stt_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                break

            kind, sid, audio, model_id, lang, finish_t0, total_dur_s, app_name = item
            if sid != self._session_id:
                self._session_parts.pop(sid, None)
                continue

            try:
                prompt = self.dictionary.whisper_prompt()
                if kind == "chunk":
                    text, elapsed = self.stt.transcribe(
                        audio, model_id=model_id, whisper_language=lang, initial_prompt=prompt
                    )
                    if sid != self._session_id:
                        self._session_parts.pop(sid, None)
                        continue
                    if text:
                        self._session_parts.setdefault(sid, []).append(text)
                        log.info(
                            "Live chunk (%.1fs) -> %d chars in %.0fms",
                            len(audio) / 16000.0,
                            len(text),
                            elapsed * 1000.0,
                        )

                elif kind == "final":
                    parts = self._session_parts.pop(sid, [])
                    if audio.size >= int(16000 * 0.12):
                        tail_text, tail_elapsed = self.stt.transcribe(
                            audio, model_id=model_id, whisper_language=lang, initial_prompt=prompt
                        )
                        if tail_text:
                            parts.append(tail_text)
                        log.info(
                            "Final tail (%.1fs) -> %d chars in %.0fms",
                            len(audio) / 16000.0,
                            len(tail_text),
                            tail_elapsed * 1000.0,
                        )
                    if sid != self._session_id:
                        continue
                    full_text = stitch_transcript_parts(parts)
                    # Apply learned local dictionary corrections (e.g. 'orange' -> 'Orate')
                    full_text = self.dictionary.apply(full_text)
                    total_wait = time.perf_counter() - finish_t0
                    self._sig_transcription_done.emit(full_text, total_wait, total_dur_s, app_name)
            except Exception as exc:
                log.exception("STT worker error")
                self._session_parts.pop(sid, None)
                if kind == "final" and sid == self._session_id:
                    self._sig_transcription_error.emit(str(exc))

    # --- Model Management ---

    def _load_model_async(self, model_id: str) -> None:
        if self._active_model_load_id == model_id and self.stt.is_loading:
            return
        self._active_model_load_id = model_id

        def _worker() -> None:
            try:
                self.stt.load_model(model_id)
            except Exception as exc:
                self._sig_model_status.emit(f"Load failed: {exc}", False)

        threading.Thread(target=_worker, daemon=True, name="ModelLoader").start()

    def _handle_model_status(self, message: str, busy: bool) -> None:
        if busy:
            self.dashboard.set_model_status("Loading…", True)
            self.tray.update_state("status", model_ready=False)
        else:
            if message and message.lower().startswith(("model error", "load failed")):
                self.hotkeys.start()
                self.dashboard.set_model_status("Error", False)
                self.tray.update_state("idle", model_ready=False)
                self.pill.show_toast("Model failed to load — check Models", duration_s=3.0)
            else:
                self.dashboard.set_model_status("Ready", False)
                self.tray.update_state(self._state, model_ready=True)
                self.hotkeys.start()
                if self._state == "idle":
                    self.pill.set_state("idle")
                # Silently pre-warm Kokoro TTS in background if already downloaded
                self.tts.warmup_if_cached_async()

    # --- Hotkey Event Handling ---

    def _handle_hotkey(self, name: str, payload: object) -> None:
        log.info("Hotkey event: %s (state=%s)", name, self._state)
        if name == "capture_preview":
            self.dashboard.on_capture_preview(payload)  # type: ignore[arg-type]
        elif name == "capture_done":
            self.dashboard.on_capture_done(payload)  # type: ignore[arg-type]
        elif name == "capture_cancelled":
            self.dashboard.on_capture_cancelled()
        elif name == "ptt_down":
            self.start_ptt()
        elif name == "ptt_up":
            if self._state == "ptt":
                self.finish_recording()
        elif name == "lock_hands_free":
            self.lock_hands_free()
        elif name == "hands_free_stop":
            if self._state == "hands_free":
                self.finish_recording()
        elif name == "cancel":
            if self._state in ("ptt", "hands_free"):
                self.cancel_recording()
            elif self.tts.is_active:
                self.stop_read_aloud()
        elif name == "tts_trigger":
            self.trigger_read_aloud()
        elif name == "paste_last":
            self._paste_last()
        elif name == "copy_last":
            self._copy_last()

    # --- Dictation State Machine ---

    def _set_state(self, new_state: str) -> None:
        self._state = new_state
        self.hotkeys.set_recording_state(new_state)
        self.tray.update_state(new_state, model_ready=self.stt.is_ready)
        self.dashboard.set_live_state(new_state)

    def _own_hwnds(self) -> tuple[int, ...]:
        hwnds = []
        for w in (self.pill, self.dashboard):
            try:
                hwnds.append(int(w.winId()))
            except Exception:
                pass
        return tuple(hwnds)

    def _start_recording(self, mode: str) -> None:
        if self._state != "idle":
            return

        # Temporarily pause Read-Aloud if speaking so STT captures cleanly, then auto-resume after!
        self._tts_paused_for_stt = False
        if self.tts.is_active:
            if self.tts.pause():
                self._tts_paused_for_stt = True
                log.info("Temporarily paused Read-Aloud for dictation")
        # Recording is allowed even while the model is still warming up — the STT worker
        # simply waits for the load to finish before transcribing.

        fg = get_foreground_hwnd()
        if fg and fg not in self._own_hwnds():
            self._target_hwnd = fg
            self._target_app_name = get_window_app_name(fg)
        else:
            self._target_app_name = ""

        # Stop any active post-paste edit watcher from the previous dictation
        self.edit_watcher.cancel()

        self._session_id += 1
        self._session_parts.clear()

        try:
            self.recorder.start(self.config.mic_device_name)
        except Exception:
            log.exception("Microphone start failed")
            if not self._resume_tts_if_needed():
                self.pill.show_toast("Microphone unavailable", duration_s=1.8)
            return

        self._rec_started_at = time.monotonic()
        self._set_state(mode)
        self.pill.set_state(mode)
        self.sounds.play("start", self.config.enable_sounds)
        log.info("Recording started (mode=%s, sid=%d, app=%r)", mode, self._session_id, self._target_app_name)

        if self.config.mute_system_audio:
            self._mute_gen += 1
            gen = self._mute_gen
            delay_ms = 85 if self.config.enable_sounds else 0
            QTimer.singleShot(delay_ms, lambda _g=gen: self._mute_if_still_recording(_g))

    def _mute_if_still_recording(self, gen: int) -> None:
        if gen == self._mute_gen and self._state in ("ptt", "hands_free") and self.config.mute_system_audio:
            self.muter.mute()

    def start_ptt(self) -> None:
        self._start_recording("ptt")

    def start_hands_free(self) -> None:
        self._start_recording("hands_free")

    def _toggle_hands_free(self) -> None:
        if self._state in ("ptt", "hands_free"):
            self.finish_recording()
        elif self._state == "idle":
            self.start_hands_free()

    def lock_hands_free(self) -> None:
        if self._state != "ptt":
            return
        self._set_state("hands_free")
        self.pill.set_state("hands_free")
        if not self.config.mute_system_audio:
            self.sounds.play("lock", self.config.enable_sounds)

    def cancel_recording(self) -> None:
        if self._state not in ("ptt", "hands_free"):
            return
        self._session_id += 1
        self._mute_gen += 1
        self._session_parts.clear()
        self.recorder.cancel()
        self.muter.restore()
        self.sounds.play("cancel", self.config.enable_sounds)
        self._set_state("idle")
        if not self._resume_tts_if_needed():
            self.pill.set_state("idle")

    def finish_recording(self) -> None:
        if self._state not in ("ptt", "hands_free"):
            return

        finish_t0 = time.perf_counter()
        sid = self._session_id
        self._mute_gen += 1
        audio, duration, peak_rms = self.recorder.stop()
        self.muter.restore()
        self.sounds.play("stop", self.config.enable_sounds)
        log.info("Recording stopped (dur=%.2fs, tail=%.2fs, peak_rms=%.4f)", duration, len(audio) / 16000.0, peak_rms)

        if duration < 0.18 or peak_rms < 0.002:
            self._session_id += 1
            self._session_parts.clear()
            self._set_state("idle")
            if not self._resume_tts_if_needed():
                self.pill.set_state("idle")
            return

        self._set_state("transcribing")
        self.pill.set_state("transcribing")

        self._stt_queue.put(
            (
                "final",
                sid,
                audio,
                self.config.model_id,
                self.config.whisper_language,
                finish_t0,
                duration,
                self._target_app_name,
            )
        )

    def _handle_transcription_done(self, text: str, elapsed: float, speech_dur_s: float, app_name: str) -> None:
        self._set_state("idle")
        wait_ms = elapsed * 1000.0
        log.info("Transcribed %d chars in %.0fms", len(text), wait_ms)

        if not text:
            if not self._resume_tts_if_needed():
                self.pill.set_state("idle")
            return

        out_text = text + (" " if self.config.add_trailing_space else "")
        self.config.last_transcript = text
        self.config.save()
        self.pill.set_last_transcript(text)

        # Persist 100% locally in SQLite and refresh Dashboard live
        try:
            self.history.add(
                text=text,
                duration_s=speech_dur_s,
                latency_ms=wait_ms,
                model_id=self.config.model_id,
                app_name=app_name,
            )
            self.dashboard.refresh_history()
            self.dashboard.on_dictation_completed(text)
        except Exception:
            log.exception("Failed saving transcript to local history")

        if not self._resume_tts_if_needed():
            self.pill.set_state("idle")

        restore = self.config.restore_clipboard
        target_hwnd = self._target_hwnd
        own_hwnds = self._own_hwnds()
        threading.Thread(
            target=paste_text,
            args=(out_text, restore, target_hwnd, own_hwnds),
            daemon=True,
            name="TextInjector",
        ).start()

        # Watch briefly for user edits to auto-learn vocabulary corrections (like Wispr Flow)
        if self.config.auto_learn_edits and target_hwnd:
            self.edit_watcher.watch(text, target_hwnd)

    def _handle_transcription_error(self, error_msg: str) -> None:
        self._set_state("idle")
        if not self._resume_tts_if_needed():
            self.pill.show_toast("Transcription error", duration_s=1.8)

    def _resume_tts_if_needed(self) -> bool:
        """Resume Read-Aloud from exact paused position if it was paused for dictation.

        Returns True if an active Read-Aloud session took back control of the pill.
        """
        was_auto_paused = self._tts_paused_for_stt
        self._tts_paused_for_stt = False
        if not self.tts.is_active:
            return False
        if was_auto_paused:
            log.info("Resuming Read-Aloud where it left off")
            self.muter.ensure_unmuted()
            self.tts.resume()
            return True
        if self.tts.is_paused:
            self._handle_tts_state("paused")
            return True
        return False

    # --- Local Read-Aloud (Kokoro-82M TTS) ---

    def trigger_read_aloud(self) -> None:
        if self.tts.is_active:
            self.stop_read_aloud()
            return
        if self._state != "idle":
            return

        restore = self.config.restore_clipboard

        def _grab() -> None:
            try:
                text = capture_selected_text(restore_clipboard=restore)
            except Exception:
                log.exception("Failed capturing highlighted text")
                text = ""
            self._sig_tts_captured.emit(text)

        threading.Thread(target=_grab, daemon=True, name="CaptureSelectedText").start()

    def _handle_tts_captured(self, text: str) -> None:
        if not text:
            self.pill.show_toast("Highlight text first", duration_s=1.5)
            return
        self.speak_text(text)

    def speak_text(self, text: str) -> None:
        if self._state in ("ptt", "hands_free"):
            return
        self.muter.ensure_unmuted()
        self.pill.set_tts_speed(self.config.tts_speed)
        if not self.tts.speak(text, voice=self.config.tts_voice, speed=self.config.tts_speed):
            self.pill.show_toast("Nothing to read", duration_s=1.3)

    def stop_read_aloud(self) -> None:
        self._tts_paused_for_stt = False
        self.tts.stop()

    def _cycle_tts_speed(self) -> None:
        cur = self.config.tts_speed
        nxt = TTS_SPEED_STEPS[0]
        for s in TTS_SPEED_STEPS:
            if s > cur + 0.01:
                nxt = s
                break
        self.config.tts_speed = nxt
        self.config.save()
        self.tts.set_speed(nxt)
        self.pill.set_tts_speed(nxt)
        self.dashboard.sync_from_config()

    def _handle_tts_state(self, tts_state: str) -> None:
        if self._state in ("ptt", "hands_free", "transcribing"):
            return
        if tts_state == "loading":
            self.hotkeys.set_recording_state("loading")
            self.tray.update_state("loading", model_ready=self.stt.is_ready)
            self.pill.set_state("status", "Preparing voice…", spinner=True)
            self.dashboard.set_live_state("transcribing")
        elif tts_state == "reading":
            self.hotkeys.set_recording_state("reading")
            self.tray.update_state("reading", model_ready=self.stt.is_ready)
            self.pill.set_tts_speed(self.config.tts_speed)
            self.pill.set_state("reading")
            self.dashboard.set_live_state("reading")
        elif tts_state == "paused":
            self.hotkeys.set_recording_state("paused")
            self.tray.update_state("paused", model_ready=self.stt.is_ready)
            self.pill.set_state("paused")
            self.dashboard.set_live_state("paused")
        else:
            self.hotkeys.set_recording_state("idle")
            self.tray.update_state("idle", model_ready=self.stt.is_ready)
            self.pill.set_state("idle")
            self.dashboard.set_live_state("idle")

    def _handle_tts_levels(self, bars: list[float]) -> None:
        if self.tts.is_active and not self.tts.is_paused:
            self.pill.update_levels(bars)
            self.dashboard.update_live_levels(bars)

    def _handle_tts_status(self, message: str, busy: bool) -> None:
        if busy and self.tts.is_active:
            self.pill.set_state("status", message, spinner=True)
        self.dashboard.refresh_tts_status()

    def _handle_tts_error(self, error_msg: str) -> None:
        self.pill.show_toast("Read-aloud error", duration_s=1.8)
        log.error("TTS error: %s", error_msg)

    # --- Quick Actions & Settings Sync ---

    def _paste_last(self) -> None:
        if not self.config.last_transcript:
            self.pill.show_toast("No recent dictation", duration_s=1.2)
            return
        txt = self.config.last_transcript
        restore = self.config.restore_clipboard
        fg = get_foreground_hwnd()
        own = self._own_hwnds()
        target = fg if (fg and fg not in own) else self._target_hwnd

        def _do_paste() -> None:
            ok = paste_text(txt, restore, target_hwnd=target, own_hwnds=own)
            if ok:
                log.info("Re-pasted last dictation (%d chars)", len(txt))

        threading.Thread(target=_do_paste, daemon=True, name="PasteLast").start()
        self.pill.show_toast("Pasted last dictation", duration_s=1.1)

    def _copy_last(self) -> None:
        if not self.config.last_transcript:
            self.pill.show_toast("No recent dictation", duration_s=1.2)
            return
        if set_clipboard_text(self.config.last_transcript):
            self.pill.show_toast("Copied last dictation", duration_s=1.2)

    def _select_model(self, model_id: str) -> None:
        if model_id == self.config.model_id and self.stt.loaded_model_id == model_id:
            return
        self.config.model_id = model_id
        self.config.save()
        self.dashboard.sync_from_config()
        self._load_model_async(model_id)

    def _select_mic(self, mic_name: str) -> None:
        self.config.mic_device_name = mic_name
        self.config.save()
        self.recorder.invalidate_device_cache()
        self.dashboard.sync_from_config()

    def _set_hide_idle(self, hide: bool) -> None:
        self.config.hide_pill_when_idle = hide
        self.config.save()
        self._apply_pill_config()
        self.dashboard.sync_from_config()

    def _set_mute_audio(self, mute: bool) -> None:
        self.config.mute_system_audio = mute
        self.config.save()
        self.dashboard.sync_from_config()

    def _set_sounds(self, enabled: bool) -> None:
        self.config.enable_sounds = enabled
        self.config.save()
        self.dashboard.sync_from_config()

    def _apply_pill_config(self) -> None:
        self.pill.configure(
            hide_when_idle=self.config.hide_pill_when_idle,
            dock_edge=self.config.dock_edge,
            follow_active_monitor=self.config.follow_active_monitor,
            hotkey_label=self.config.ptt_label,
        )

    def _apply_config(self) -> None:
        self._apply_pill_config()
        self.recorder.invalidate_device_cache()
        self.hotkeys.update_hotkeys(
            ptt_vks=self.config.ptt_vks,
            hands_free_lock_vks=self.config.hands_free_lock_vks,
            paste_last_vks=self.config.paste_last_vks,
            copy_last_vks=self.config.copy_last_vks,
            tts_vks=self.config.tts_vks,
        )
        self.tts.set_speed(self.config.tts_speed)
        self.pill.set_tts_speed(self.config.tts_speed)
        set_startup_enabled(self.config.launch_at_startup)
        self.tray.update_state(self._state, model_ready=self.stt.is_ready)

        if self.config.model_id != self.stt.loaded_model_id:
            self._load_model_async(self.config.model_id)

    def shutdown(self) -> None:
        self._stt_worker_running = False
        self._stt_queue.put(None)
        self.edit_watcher.cancel()
        self.tts.stop()
        self._ipc.close()
        self.recorder.cancel()
        self.muter.restore()
        self.hotkeys.stop()
        self.pill.hide()
        self.dashboard.hide()
        self.tray.tray.hide()
        self.qt_app.quit()
