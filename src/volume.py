"""Safe Windows system audio mute/unmute while dictating (matching Wispr Flow)."""

from __future__ import annotations

import atexit
import threading


class SystemAudioMuter:
    """Mutes default playback device during dictation and restores previous state safely."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._muted_by_us = False
        atexit.register(self.restore)

    def _get_volume_interface(self):
        import comtypes
        from pycaw.pycaw import AudioUtilities

        comtypes.CoInitialize()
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

    def mute(self) -> None:
        with self._lock:
            if self._muted_by_us:
                return
            try:
                import comtypes

                vol = self._get_volume_interface()
                if vol is None:
                    return
                already_muted = bool(vol.GetMute())
                if not already_muted:
                    vol.SetMute(1, None)
                    self._muted_by_us = True
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
            except Exception:
                # Never fail dictation if audio endpoint is unavailable
                pass

    def restore(self) -> None:
        with self._lock:
            if not self._muted_by_us:
                return
            try:
                import comtypes

                vol = self._get_volume_interface()
                if vol is not None:
                    vol.SetMute(0, None)
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
            except Exception:
                pass
            finally:
                self._muted_by_us = False
