"""Race-free Windows system audio mute/unmute while dictating (matching Wispr Flow).

Uses a single serialized background worker thread with its own COM apartment and
desired-state reconciliation so:
1. A delayed mute() can NEVER mute speakers after restore() has already been called.
2. COM is never initialized/uninitialized on the Qt main GUI thread.
3. restore() can synchronize briefly so speakers are unmuted before chimes or Read-Aloud play.
4. ensure_unmuted() guarantees Read-Aloud never plays silently into a muted endpoint.
"""

from __future__ import annotations

import atexit
import logging
import threading

log = logging.getLogger("orate.volume")


class SystemAudioMuter:
    """Serialized, race-free Windows default playback device muter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._synced = threading.Event()
        self._synced.set()

        self._desired_muted = False
        self._force_unmute = False
        self._muted_by_us = False
        self._running = True

        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="AudioMuteWorker")
        self._worker.start()
        atexit.register(self.shutdown)

    @staticmethod
    def _get_volume_interface():
        from pycaw.pycaw import AudioUtilities

        devices = AudioUtilities.GetSpeakers()
        if devices is None:
            return None
        # pycaw >= 2025 exposes EndpointVolume directly on AudioDevice; older uses Activate
        if hasattr(devices, "EndpointVolume") and devices.EndpointVolume is not None:
            return devices.EndpointVolume
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IAudioEndpointVolume

        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))

    def _worker_loop(self) -> None:
        com_ok = False
        try:
            import comtypes

            comtypes.CoInitialize()
            com_ok = True
        except Exception:
            log.exception("Failed to initialize COM on AudioMuteWorker")

        try:
            while True:
                with self._cond:
                    while (
                        self._running
                        and not self._force_unmute
                        and self._desired_muted == self._muted_by_us
                    ):
                        self._synced.set()
                        self._cond.wait(timeout=1.0)

                    if not self._running and not self._muted_by_us:
                        self._synced.set()
                        break

                    want_mute = self._desired_muted and self._running
                    force_unmute = self._force_unmute
                    self._force_unmute = False

                try:
                    vol = self._get_volume_interface()
                    if vol is not None:
                        if force_unmute:
                            if bool(vol.GetMute()):
                                vol.SetMute(0, None)
                                log.info("Unmuted default playback device for Read-Aloud")
                            with self._lock:
                                self._muted_by_us = False
                        elif want_mute:
                            # Re-check under lock right before muting so a racing restore() always wins!
                            with self._lock:
                                still_want = self._desired_muted and self._running and not self._force_unmute
                            if still_want:
                                if not bool(vol.GetMute()):
                                    vol.SetMute(1, None)
                                    with self._lock:
                                        self._muted_by_us = True
                                    log.debug("Muted default playback device for dictation")
                        else:
                            if self._muted_by_us:
                                vol.SetMute(0, None)
                                log.debug("Restored default playback device mute state")
                            with self._lock:
                                self._muted_by_us = False
                except Exception:
                    log.exception("Audio endpoint mute/unmute failed")
                    if not want_mute:
                        with self._lock:
                            self._muted_by_us = False

                with self._lock:
                    if not self._force_unmute and self._desired_muted == self._muted_by_us:
                        self._synced.set()
                    if not self._running and not self._muted_by_us:
                        break
        finally:
            if com_ok:
                try:
                    import comtypes

                    comtypes.CoUninitialize()
                except Exception:
                    pass

    def mute(self) -> None:
        """Request muting system speakers during dictation (non-blocking, race-free)."""
        with self._cond:
            self._desired_muted = True
            self._force_unmute = False
            self._synced.clear()
            self._cond.notify_all()

    def restore(self, wait_s: float = 0.20) -> None:
        """Restore speakers if muted by us (and cancel any in-flight mute request)."""
        with self._cond:
            self._desired_muted = False
            if self._muted_by_us:
                self._synced.clear()
            self._cond.notify_all()
        if wait_s > 0:
            self._synced.wait(timeout=wait_s)

    def ensure_unmuted(self, wait_s: float = 0.25) -> None:
        """Guarantee default speakers are unmuted (used right before Read-Aloud speaks)."""
        with self._cond:
            self._desired_muted = False
            self._force_unmute = True
            self._synced.clear()
            self._cond.notify_all()
        if wait_s > 0:
            self._synced.wait(timeout=wait_s)

    def shutdown(self) -> None:
        with self._cond:
            self._desired_muted = False
            self._running = False
            self._cond.notify_all()
        if self._worker.is_alive():
            self._worker.join(timeout=0.4)
