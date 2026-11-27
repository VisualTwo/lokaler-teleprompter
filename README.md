# Lokaler Teleprompter mit Wortverfolgung

Ein Teleprompter, der dem gesprochenen Text folgt – vollständig lokal: kein
Netz, keine Telemetrie, kein Update-Check, keine Modell-Downloads zur Laufzeit.
Windows zuerst, Deutsch vorrangig. Grundlage ist [PLAN.md](PLAN.md).

**Stand:** Entwicklungsfassung. Was fertig, was offen und was nur auf dem
eigenen Gerät prüfbar ist, steht in
[docs/UMSETZUNGSSTAND.md](docs/UMSETZUNGSSTAND.md); Messwerte in
[docs/MESSBERICHT_PHASE0.md](docs/MESSBERICHT_PHASE0.md).

## Einrichten (Entwicklung)

Python 3.12 oder 3.13.

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock
```

Sprachmodelle liegen unter `models\vosk\<Name>` und kommen nie automatisch aus
dem Netz. Die erwarteten Pakete samt SHA-256 und Herkunft stehen in
[model_catalog.json](src/teleprompter/asr/model_catalog.json). Eine selbst
geladene Paketdatei lässt sich auch in der App einspielen
(Sprache › Modellpaket installieren).

## Starten

```powershell
$env:PYTHONPATH = "src"; .venv\Scripts\python.exe -m teleprompter
```

## Bedienung

| Taste | Wirkung |
|---|---|
| Leertaste, B, `.` | Start / Pause |
| ↑ / ↓ | Tempo |
| ← / → | Satz zurück / vor |
| Bild auf / ab | vorige / nächste Marke (Presenter-Fernbedienung) |
| Pos1 | Anfang |
| M | spiegeln |
| Strg + / − | Schriftgröße |
| Esc | Prompter schließen |

Klick auf ein Wort springt dorthin, das Mausrad blättert. Optional gibt es
globale Kürzel mit Strg+Alt.

Cue-Schreibweise im Skript: `[Regieanweisung]`, `>>> Marke`, `[Pause 3s]` oder
`//pause`. Regieanweisungen werden angezeigt, aber nicht mitverfolgt.

Formate: TXT, Markdown, DOCX, PPTX (Sprechernotizen), RTF, PDF mit Textebene,
ODT, SRT, VTT, Fountain, Zwischenablage, Projektdatei `.tprompt.json`.

## Prüfen

```powershell
.venv\Scripts\python.exe -X utf8 -m pytest
```

```powershell
.venv\Scripts\python.exe -X utf8 scripts\egress_check.py static
```

```powershell
.venv\Scripts\python.exe -X utf8 scripts\egress_check.py session --minutes 10
```

```powershell
.venv\Scripts\python.exe -X utf8 scripts\wda_check.py
```

Gebautes Paket prüfen (Selbsttest und Netzbeobachtung; `--visible` zeigt echte
Fenster):

```powershell
.venv\Scripts\python.exe -X utf8 scripts\check_package.py
```

Messung der Erkennung (nutzt die lokale Windows-Sprachausgabe als Tonquelle):

```powershell
.venv\Scripts\python.exe -X utf8 scripts\measure.py audio
```

```powershell
.venv\Scripts\python.exe -X utf8 scripts\measure.py run --engine vosk
```

```powershell
.venv\Scripts\python.exe -X utf8 scripts\measure.py report
```

## Programmsymbol

Vorlagen: `src/teleprompter/assets/icon*.svg` (eigene Fassung für 16 und für
20–40 Pixel). Nach Änderungen `icon.ico` neu erzeugen:

```powershell
.venv\Scripts\python.exe -X utf8 scripts\make_icon.py
```

## Paket bauen

```powershell
.venv\Scripts\python.exe -X utf8 scripts\build.py
```

Ergebnis: `dist\LokalerTeleprompter\` (mit `install.ps1`, Lizenzen und SBOM) und
ein ZIP daneben. Das Paket ist **nicht signiert**.

## Aufbau

```
src/teleprompter/
  core/        Dokumentmodell, Cues, Projektdatei, Einstellungen, Session
  importers/   je Format ein Parser, Sicherheitsgrenzen, Hilfsprozess
  tracking/    Normalisierung (Zahlen, Abkürzungen) und Wortverfolgung
  asr/ audio/  Vosk (whisper.cpp nur für Messungen), Mikrofon, Sprachtor
  platforms/   Windows (Aufnahmeschutz, Kürzel), macOS-Gerüst
  director/    Fernsteuerung (Starlette), Standard aus
  security/    Netzwächter
  ui/          Qt Quick
```

## Lizenz

Die Lizenz des eigenen Quellcodes ist noch nicht entschieden (PLAN § 12 Nr. 3);
bis dahin bleibt das Repository privat. Lizenzen der verwendeten Komponenten
erzeugt `scripts/license_report.py`.
