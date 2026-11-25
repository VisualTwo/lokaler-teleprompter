"""macOS (Phase 8, auf keinem Mac erprobt).

Für das Ausblenden aus Bildschirmfreigaben gibt es keinen tragfähigen Weg
(``NSWindow.sharingType = .none`` ist laut Apple veraltet [QB17]) – deshalb
keine Zusage. Die Kameranähe nutzt die Safe Area des Bildschirms, wenn PyObjC
vorhanden ist [QB09][QB11].
"""

from __future__ import annotations

from .base import OFF, UNAVAILABLE, CaptureStatus, PlatformAdapter


class MacAdapter(PlatformAdapter):
    name = "macos"

    def set_capture_exclusion(self, window_id: int, enabled: bool) -> CaptureStatus:
        if not enabled:
            return CaptureStatus(OFF, "capture.off")
        return CaptureStatus(UNAVAILABLE, "capture.unavailable.macos")

    def camera_anchor(self, screen_x: int, screen_y: int, screen_width: int,
                      window_width: int) -> tuple[int, int]:
        x, y = super().camera_anchor(screen_x, screen_y, screen_width, window_width)
        try:
            from AppKit import NSScreen

            screen = NSScreen.mainScreen()
            y += int(screen.safeAreaInsets().top)
        except Exception:
            pass
        return x, y
