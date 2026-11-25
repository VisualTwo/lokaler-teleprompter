"""Selbsttest der Oberfläche und des Pakets: öffnen, abspielen, Bilder speichern.

Aufruf: ``teleprompter --smoke-test BERICHTSORDNER [DATEI]``. Das Ergebnis steht
in ``bericht.json``; Rückgabewert 0 bedeutet bestanden.
"""

from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer

from ..core.cues import apply_cues
from ..core.model import Document
from ..importers.text import paragraphs
from ..security.egress import policy

SAMPLE = (
    ">>> Begrüßung\n\nGuten Morgen zusammen und herzlich willkommen zur Vorführung. "
    "[in die Kamera schauen]\n\nIm Jahr 2026 zeigen wir, wie der Teleprompter dem Text folgt. "
    "Er läuft vollständig auf diesem Rechner. 🎉\n\n[Pause 1s]\n\nVielen Dank und bis bald. "
    + "Dieser Satz füllt das Fenster, damit sichtbar gescrollt werden kann. " * 12
)


def run_smoke_test(application, controller, window, warnings, folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    report: dict = {"schritte": {}, "fehler": []}

    def prompter_window():
        return next(
            (w for w in application.topLevelWindows() if w.objectName() == "prompterWindow"), None
        )

    def grab(target, name: str) -> None:
        image = target.grabWindow()
        if image.isNull() or not image.save(str(folder / f"{name}.png")):
            report["fehler"].append(f"Bild {name} fehlt")

    def check(name: str, value) -> None:
        report["schritte"][name] = value

    def steps():
        if controller.session.document.blocks == [] and not controller.busy:
            document = Document(blocks=apply_cues(paragraphs(SAMPLE)), title="Selbsttest",
                                source_format="txt")
            controller.set_document(document)
        yield 600
        while controller.busy:
            yield 200
        check("dokument", controller.documentTitle)
        grab(window, "01-steuerfenster")
        controller.setSetting("mode", "classic")
        controller.setSetting("speed_wps", 6.0)
        controller.setSetting("display_mode", "floating")
        controller.showPrompter()
        yield 900
        prompter = prompter_window()
        if prompter is None or not prompter.isVisible():
            report["fehler"].append("Prompterfenster nicht sichtbar")
            return
        check("ausblendung", controller.captureState)
        grab(prompter, "02-prompter-start")
        controller.play()
        yield 2500
        check("position_nach_2_5s", controller.session.token)
        grab(prompter, "03-prompter-laeuft")
        controller.pause()
        controller.setSetting("mirrored", True)
        yield 400
        grab(prompter, "04-gespiegelt")
        controller.setSetting("mirrored", False)
        controller.setSetting("display_mode", "overlay")
        yield 900
        prompter = prompter_window()
        check("overlay", [prompter.x(), prompter.y(), prompter.width(), prompter.height()])
        check("ausblendung_overlay", controller.captureState)
        grab(prompter, "05-overlay")
        controller.setSetting("display_mode", "floating")
        controller.setSetting("ui_language", "en")
        yield 700
        grab(window, "06-englisch")
        controller.setSetting("ui_language", "de")
        for index, name in enumerate(("sprache", "fernsteuerung", "allgemein"), start=1):
            window.setProperty("currentTab", index)
            yield 250
            grab(window, f"07-{name}")
        window.setProperty("currentTab", 2)
        controller.startDirector("127.0.0.1", 5)
        yield 900
        check("director_aktiv", bool(controller.director.get("active")))
        grab(window, "08-director")
        controller.stopDirector()
        yield 900
        check("director_beendet", not controller.director.get("active"))

    generator = steps()
    started = time.monotonic()

    def advance() -> None:
        try:
            delay = next(generator)
        except StopIteration:
            finish()
        except Exception:
            report["fehler"].append(traceback.format_exc())
            finish()
        else:
            QTimer.singleShot(delay, advance)

    def finish() -> None:
        controller.shutdown()
        report["qml_warnungen"] = list(warnings)
        report["gesperrte_netzzugriffe"] = [f"{v.event} {v.target}" for v in policy.violations]
        report["dauer_s"] = round(time.monotonic() - started, 1)
        report["bestanden"] = not (
            report["fehler"] or report["qml_warnungen"] or report["gesperrte_netzzugriffe"]
        )
        (folder / "bericht.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        application.exit(0 if report["bestanden"] else 1)

    QTimer.singleShot(300, advance)
    return application.exec()
