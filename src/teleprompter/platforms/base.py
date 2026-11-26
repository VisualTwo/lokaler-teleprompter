"""Plattformabhängige Fähigkeiten hinter einer Schnittstelle (PLAN § 3, § 4)."""

from __future__ import annotations

from dataclasses import dataclass

CONFIRMED = "confirmed"  # Ausblendung gesetzt und vom System zurückgemeldet
REQUESTED = "requested"  # gesetzt, aber ohne belastbare Rückmeldung
UNAVAILABLE = "unavailable"
OFF = "off"


@dataclass(frozen=True)
class CaptureStatus:
    state: str
    message_key: str


class PlatformAdapter:
    name = "generic"
    capture_exclusion_supported = False

    def set_capture_exclusion(self, window_id: int, enabled: bool) -> CaptureStatus:
        if not enabled:
            return CaptureStatus(OFF, "capture.off")
        return CaptureStatus(UNAVAILABLE, "capture.unavailable.linux")

    def camera_anchor(self, screen_x: int, screen_y: int, screen_width: int,
                      window_width: int) -> tuple[int, int]:
        """Linke obere Ecke für das Overlay: oben mittig (Kamera nicht erkennbar)."""
        return screen_x + (screen_width - window_width) // 2, screen_y

    def microphone_access(self) -> str:
        """„allowed“, „denied“ oder „unknown“."""
        return "unknown"

    def open_microphone_settings(self) -> bool:
        return False

    def keep_awake(self, active: bool) -> None:
        """Bildschirm und Rechner wach halten, solange der Prompter läuft."""


def get_adapter(platform: str) -> PlatformAdapter:
    if platform == "win32":
        from .windows import WindowsAdapter

        return WindowsAdapter()
    if platform == "darwin":
        from .macos import MacAdapter

        return MacAdapter()
    return PlatformAdapter()
