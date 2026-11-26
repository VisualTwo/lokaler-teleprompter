# Umsetzungsstand gegenüber PLAN.md

**Stand:** 2026-11-26 · ✅ gebaut und geprüft · ◐ gebaut, Abnahme oder Teil
offen · ☐ nicht begonnen

## Anforderungen

| ID | Stand | Was fehlt |
|---|---|---|
| H1 vollständig lokal | ✅ mit Einschränkung | Lauf bei gesperrter Firewall; echte WLAN-Sitzung mit Egress-Messung |
| H2 Formate | ✅ MVP und Stufe 2 | Prüfung mit echten Dateien aus Word, PowerPoint, Google Docs |
| H3 CPU-only, DE und EN | ◐ | Messung mit echter Stimme, Akku/Energiesparmodus, schwächere Hardware |
| H4 drei Betriebsarten | ✅ | Erprobung mit Mikrofon (Wortverfolgung, sprachaktiviert) |

## Phasen

| Phase | Stand | Anmerkung |
|---|---|---|
| 0 Spikes und Messung | ◐ | [Messbericht](MESSBERICHT_PHASE0.md): Spur A gewählt; **Go unter Vorbehalt** der Messung mit echter Stimme |
| 1 Kern und Import | ✅ | |
| 2 Anzeige und Classic | ✅ | Spiegelung und Vollbild mit zweitem Monitor/Prompterglas nicht von Hand erprobt |
| 3 Wortverfolgung | ◐ | Zielwerte nur mit synthetischer Stimme belegt |
| 4 Windows | ◐ | Capture-Matrix (Teams, Zoom, OBS, Snipping Tool) offen; globale Kürzel und Presenter-Fernbedienung nicht an echter Hardware erprobt |
| 5 Offline-Nachweis und Paket | ◐ | Paket und per-Benutzer-Skripte vorhanden, **nicht signiert**; `install.ps1` nicht ausgeführt; CI nie gelaufen |
| 6 Director | ◐ | Sicherheitstests auf Loopback grün; Kopplung mit einem Handy im WLAN offen |
| 7 Pilot/Beta | ☐ | braucht Testpersonen |
| 8 Stufe 2 und macOS | ◐ | ODT, VTT/SRT, Fountain, RTF-Farben fertig; macOS nur Gerüst, ungetestet |
| 9 Linux, Stufe 3 | ☐ | |

## Abweichungen vom Plan

| Plan | Umgesetzt | Grund |
|---|---|---|
| FastAPI (§ 7) | Starlette | FastAPI 0.165 verlangt `opentelemetry-api` (H1); Doku-Routen entfallen ganz |
| `vosk`-Python-Paket | eigene `ctypes`-Anbindung an `libvosk` | Paket enthält Autodownload und zieht `requests` u. a. nach |
| Silero VAD | `webrtcvad` | kein ONNX-Laufzeitpaket, kein weiteres Modell (E5) |
| `striprtf` | eigener RTF-Leser | Stufe 2 verlangt ihn ohnehin für Farben |
| `pdfminer.six` als Rückfall | weggelassen | zieht `cryptography` nach; kein Testfall braucht ihn (E5) |
| `odfdo`, `webvtt-py`, `screenplain` | eigene schmale Leser | weniger Abhängigkeiten (E5) |
| `cyclonedx-bom` | eigener SBOM-Erzeuger | eine Abhängigkeit weniger |
| Vosk-Grammatik (§ 5.3 Nr. 7) | nicht wählbar | A/B-Test: rund 25 falsche Sprünge je 10 min |
| Spur B als optionales Zusatzpaket (§ 5.2, § 9b) | in der Anwendung nicht wählbar; Code bleibt für Messungen | verfehlt die Zielwerte für Deutsch (Entscheidung 2026-11-26) |
| Token „vor HTTP“ | Token im Link, Einlösen erst per Knopfdruck | Link-Vorschauen auf Handys verbrauchen das Einmal-Token sonst |

Eigene Festlegungen, die der Plan offenließ: Überschriften werden standardmäßig
nicht mitgesprochen; das Basispaket enthält nur Deutsch; Modellpakete werden
gegen eine SHA-256-Liste geprüft (die Vosk-Summen stammen vom ersten eigenen
Download, Alpha Cephei veröffentlicht keine; die Whisper-Dateien stimmen mit
den veröffentlichten SHA-1-Werten überein).

## Nur du kannst prüfen oder entscheiden

1. **Echte Stimme** (wichtigster Punkt): ein deutsches Skript mit dem internen
   Mikrofon und mit einem Headset lesen, auch absichtlich auslassen und
   wiederholen. Verliert die Anzeige öfter als einmal in 10 Minuten die Stelle,
   gilt Phase 0 nicht als bestanden.
2. Bluetooth-Headset (HFP) und Gerätewechsel während der Aufnahme.
3. Akkubetrieb und Windows-Energiesparmodus.
4. Capture-Matrix mit Teams, Zoom, OBS, Snipping Tool.
5. WLAN-Fernsteuerung mit dem Handy (Windows fragt nach einer Firewall-Freigabe).
6. Lizenz des eigenen Quellcodes (§ 12 Nr. 3) – vor einer Veröffentlichung.
7. Code-Signing-Zertifikat (§ 9a).

## Bekannte technische Grenzen

* Der Netzwächter sieht nur Python-Aufrufe; nativer Code wird durch die
  Beobachtung auf Betriebssystemebene abgedeckt, nicht zur Laufzeit blockiert.
* Die Fernsteuerung im WLAN ist unverschlüsselt (HTTP); TLS als
  Expertenoption fehlt. Wer im selben Netz mitliest, kann Skript und Sitzung
  sehen.
* CPU-Last der Oberfläche beim Scrollen ist nicht gemessen.
* Während der Wiedergabe bittet die App Windows, Bildschirm und Rechner wach zu
  halten. Die Wirkung ist am Gerät nicht geprüft; beim Messen verhinderte die
  reine Systemsperre den modernen Standby nicht. Vor einem Auftritt testen.
* macOS- und Linux-Pfade sind nie ausgeführt worden.
