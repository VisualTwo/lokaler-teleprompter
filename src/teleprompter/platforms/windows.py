"""Windows: Ausblenden aus Bildschirmaufnahmen, Mikrofonfreigabe, Tastenkürzel.

``SetWindowDisplayAffinity`` ist laut Microsoft kein Kopier- oder
Sicherheitsschutz; es wirkt ab Windows 10 Version 2004 [QB02].
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

from .base import CONFIRMED, OFF, REQUESTED, UNAVAILABLE, CaptureStatus, PlatformAdapter

WDA_NONE = 0x00
WDA_EXCLUDEFROMCAPTURE = 0x11
MIN_BUILD = 19041  # Windows 10, Version 2004
ES_SYSTEM_REQUIRED, ES_DISPLAY_REQUIRED, ES_CONTINUOUS = 0x1, 0x2, 0x80000000

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
# Globale Kürzel (optional): Strg+Alt+Taste.
HOTKEYS: dict[int, tuple[int, str]] = {
    1: (0x20, "toggle"),  # Leertaste
    2: (0x26, "faster"),  # Pfeil hoch
    3: (0x28, "slower"),  # Pfeil runter
    4: (0x25, "back"),  # Pfeil links
    5: (0x27, "forward"),  # Pfeil rechts
    6: (0x21, "previous_marker"),  # Bild auf
    7: (0x22, "next_marker"),  # Bild ab
    8: (0x54, "click_through"),  # T
}
_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


def windows_build() -> int:
    return sys.getwindowsversion().build


class WindowsAdapter(PlatformAdapter):
    name = "windows"

    def __init__(self, user32=None, build: int | None = None, kernel32=None) -> None:
        if kernel32 is None:
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
            kernel32.SetThreadExecutionState.restype = wintypes.DWORD
        self.kernel32 = kernel32
        self.build = windows_build() if build is None else build
        if user32 is None:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
            user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
            user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
            user32.RegisterHotKey.restype = wintypes.BOOL
            user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self.user32 = user32
        self.capture_exclusion_supported = self.build >= MIN_BUILD
        self._registered: list[int] = []

    # ----- Bildschirmaufnahme ----------------------------------------------

    def set_capture_exclusion(self, window_id: int, enabled: bool) -> CaptureStatus:
        if not self.capture_exclusion_supported:
            if not enabled:
                return CaptureStatus(OFF, "capture.off")
            # Ältere Systeme zeigten ein schwarzes Rechteck – lieber nichts zusagen.
            return CaptureStatus(UNAVAILABLE, "capture.unavailable.windows_old")
        wanted = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
        ok = bool(self.user32.SetWindowDisplayAffinity(window_id, wanted))
        current = wintypes.DWORD(0)
        readable = bool(self.user32.GetWindowDisplayAffinity(window_id, ctypes.byref(current)))
        if not enabled:
            if readable and current.value != WDA_NONE:
                return CaptureStatus(REQUESTED, "capture.still_hidden")
            return CaptureStatus(OFF, "capture.off")
        if not ok:
            return CaptureStatus(UNAVAILABLE, "capture.unavailable.failed")
        if readable and current.value == WDA_EXCLUDEFROMCAPTURE:
            return CaptureStatus(CONFIRMED, "capture.confirmed")
        return CaptureStatus(REQUESTED, "capture.requested")

    # ----- Wach bleiben ------------------------------------------------------

    def keep_awake(self, active: bool) -> None:
        """Beim Vorlesen tippt niemand – ohne dies ginge der Bildschirm aus.

        Gilt nur für diesen Prozess und ändert keine Energieeinstellungen. Muss
        immer aus demselben Thread aufgerufen werden.
        """
        flags = ES_CONTINUOUS
        if active:
            flags |= ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
        self.kernel32.SetThreadExecutionState(flags)

    # ----- Mikrofon ---------------------------------------------------------

    def microphone_access(self) -> str:
        import winreg

        values = []
        for hive, key in (
            (winreg.HKEY_LOCAL_MACHINE, _CONSENT),
            (winreg.HKEY_CURRENT_USER, _CONSENT),
            (winreg.HKEY_CURRENT_USER, _CONSENT + r"\NonPackaged"),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    values.append(str(winreg.QueryValueEx(handle, "Value")[0]))
            except OSError:
                values.append("")
        if "Deny" in values:
            return "denied"
        return "allowed" if "Allow" in values else "unknown"

    def open_microphone_settings(self) -> bool:
        try:
            os.startfile("ms-settings:privacy-microphone")  # öffnet die Systemeinstellungen
        except OSError:
            return False
        return True

    # ----- Globale Tastenkürzel --------------------------------------------

    def register_hotkeys(self, window_id: int) -> list[str]:
        """Registriert die Kürzel; liefert die Namen der belegten."""
        self.unregister_hotkeys(window_id)
        failed = []
        for ident, (key, action) in HOTKEYS.items():
            if self.user32.RegisterHotKey(window_id, ident, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, key):
                self._registered.append(ident)
            else:
                failed.append(action)
        return failed

    def unregister_hotkeys(self, window_id: int) -> None:
        for ident in self._registered:
            self.user32.UnregisterHotKey(window_id, ident)
        self._registered.clear()

    @staticmethod
    def hotkey_action(message_address: int) -> str | None:
        """Aus einer nativen Fensternachricht die Aktion lesen."""
        message = wintypes.MSG.from_address(message_address)
        if message.message != WM_HOTKEY:
            return None
        entry = HOTKEYS.get(int(message.wParam))
        return entry[1] if entry else None
