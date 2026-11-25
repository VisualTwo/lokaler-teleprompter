# Unabhängiger Review von `PLAN.md`

**Prüfdatum:** 2026-11-25  
**Gegenstand:** Zitatstichprobe, Lizenz-/API-Nachrecherche sowie Konsistenz mit H1 „vollständig lokal“.  
**Methode:** Eine Aussage gilt nur dann als „bestätigt“, wenn der angegebene lokale Beleg die konkrete Aussage trägt. „Nicht im Beleg“ heißt nicht zwingend sachlich falsch; die Quellenbindung im Plan reicht dann jedoch nicht aus.

## Stichprobe zitierter Faktenaussagen

| Plan-Stelle | Quell-ID | Urteil | Notiz |
|---|---|---|---|
| Z. 7: Textream sei macOS, Swift und MIT-lizenziert | [QA18][QB01] | nicht im Beleg | [QB01] belegt macOS/Swift anhand des Quellbaums, [QA18] Swift-Quellcode. Keiner der **zitierten** Belege nennt MIT. [QA01] würde MIT belegen, ist hier aber nicht zitiert; die GitHub-API bestätigt dies zusätzlich. |
| Z. 16: Textreams Update-Check beim Start sei ausgeschlossen | [QA01][QB06] | bestätigt | [QA01] nennt den Update-Check beim Start; [QB06] zeigt den konkreten Aufruf `checkForUpdates(silent: true)`. |
| Z. 20: Windows-WDA sei dokumentiert machbar; macOS habe keinen tragfähigen Weg | [QB02][QB17] | bestätigt | [QB02] dokumentiert WDA, [QB17] bezeichnet `sharingType.none` als Legacy und verbietet dessen Verwendung zum Ausblenden aus Capture. Die Linux-Aussage ist ausdrücklich als Lücke aus B gekennzeichnet. |
| Z. 54: die vier Qt-Fensterflags seien dokumentiert | [QB21] | bestätigt | [QB21] trägt `Qt.Tool`, `FramelessWindowHint`, `WindowStaysOnTopHint` und `WindowTransparentForInput`. |
| Z. 54: QML liefere `opacity`, `scale`, `transform` | [QB04] | bestätigt | [QB04] dokumentiert die genannten Eigenschaften. |
| Z. 54: Qt sei LGPLv3/kommerziell, einzelne Module GPL-only, SPDX-SBOM ab 6.8 | [QB08] | bestätigt | [QB08] trägt alle drei Teile. |
| Z. 58: `WDA_EXCLUDEFROMCAPTURE=0x11`, ab Windows 10 2004, davor wie `WDA_MONITOR`, kein DRM | [QB02] | bestätigt | [QB02] nennt Wert, Versionsgrenze, Fallback-Verhalten und Sicherheitsgrenze. |
| Z. 59: `NSWindow.sharingType = .none` sei Legacy und nicht als Capture-Schutz geeignet | [QB17] | bestätigt | Der Beleg enthält beide Aussagen ausdrücklich. |
| Z. 68: `python-sounddevice`/PortAudio: MIT, Windows/macOS/Linux, Callback-Streams und Over-/Underflow | [QA11] | bestätigt | [QA11] trägt Plattformen, MIT, Stream-/Geräte-API und Flags. |
| Z. 70: Silero VAD: MIT, ONNX-CPU, < 1 ms je ≥ 30 ms, keine Telemetrie | [QA09] | bestätigt | [QA09] trägt dies als Projektangabe; die Leistungszahl bleibt Herstellerangabe und ist daher zu messen. |
| Z. 70: `webrtcvad` unterstütze Modi 0–3 sowie 10/20/30-ms-Frames | [QA10] | bestätigt | [QA10] nennt Modi sowie feste Framegrößen; die Formulierung „nach Lizenzprüfung“ ist korrekt vorsichtig. |
| Z. 76: Vosk-small-DE 45 MB und small-en-US 40 MB, jeweils Apache-2.0 | [QA13] | bestätigt | [QA13] nennt Modellnamen, Größen und Modelllizenzen. |
| Z. 76: Vosk-Modelle bräuchten ca. 300 MB RAM; DE-WER 13,75 %/30,67 % | [QA13] | bestätigt | [QA13] nennt „about 300Mb runtime“ für kleine Modelle sowie beide korpusgebundenen WER-Werte. |
| Z. 76: große Vosk-Modelle hätten keine dynamische Vokabularänderung | [QA13] | bestätigt | [QA13]: „Most small model allow dynamic vocabulary reconfiguration. Big models are static.“ |
| Z. 77: whisper.cpp `base` 142 MiB, `small` 466 MiB, mehrsprachig | [QA20] | bestätigt | [QA20] nennt die Größen und erklärt Modelle ohne `.en` als mehrsprachig. |
| Z. 77: Whisper-Code und -Gewichte stünden unter MIT | [QA19] | bestätigt | [QA19] sagt dies ausdrücklich. |
| Z. 77: whisper.cpp unterstütze CPU-only auf Windows, macOS und Linux | [QA04] | bestätigt | [QA04] nennt CPU-only und alle drei Plattformen. |
| Z. 77: Standard-Whisper habe kein natives Streaming und arbeite mit 30-s-Fenstern | [QA19] | bestätigt | [QA19] beschreibt `transcribe()` mit gleitendem 30-Sekunden-Fenster; die Folgerung zur fehlenden Streaming-API ist gedeckt. |
| Z. 79: faster-whisper lade bei Modellnamen automatisch vom Hugging-Face-Hub | [QA05] | bestätigt | [QA05] sagt dies ausdrücklich und nennt das Laden aus lokalem Verzeichnis als Alternative. |
| Z. 117: `python-docx` sei MIT-lizenziert | [QC11] | bestätigt | [QC11] nennt MIT. |
| Z. 117: `python-docx` übernehme Fett/Kursiv/Unterstreichen/Farbe/Hervorhebung | [QC11][QC06] | nicht im Beleg | [QC11] belegt nur Paketmetadaten/MIT; [QC06] nur OOXML-Paketierung. Keiner belegt diese konkrete Importtreue oder die Behandlung von Tabellen, Textfeldern, Fußnoten, Kommentaren und Änderungsverfolgung. |
| Z. 118: `python-pptx` sei MIT-lizenziert | [QC12] | bestätigt | [QC12] nennt MIT und die Lese-/Schreibfunktion für PPTX. |
| Z. 118: PPTX-Notizen und lokaler PPTX-Export aus Keynote/Google Slides seien reale Szenarien | [QC01] | bestätigt | [QC01] beschreibt genau diesen Import- und Exportweg bei Textream. |
| Z. 119: `striprtf` sei BSD-3-Clause | [QC18][QC28] | bestätigt | [QC18] identifiziert das Paket; [QC28] liefert die maßgebliche BSD-3-Clause-LICENSE. |
| Z. 120: PyMuPDF sei AGPL oder kommerziell lizenziert | [QC17] | bestätigt | [QC17] nennt die duale Lizenz ausdrücklich. |
| Z. 122: `pysrt` sei GPLv3 und seit 2020 ohne Release | [QC19] | bestätigt | [QC19] nennt GPLv3 und den Upload vom 2020-01-20. |
| Z. 123: Fountain-Klammeranweisungen könnten auf `cue` abgebildet werden | [QC08] | bestätigt | [QC08] definiert Parentheticals in Klammern; das Mapping auf `cue` ist eine klar als Designentscheidung erkennbare Ableitung. |
| Z. 135: Textream liefere HTTP, WebSocket-Zustand im 100-ms-Takt und im geprüften Code keine sichtbare Authentifizierung/Origin-Prüfung | [QB05][QB10] | bestätigt | Die Belege tragen HTTP/WebSocket/100 ms sowie die beschriebene sichtbare Sicherheitsgrenze des geprüften Codes. |
| Z. 139: FastAPI unterstütze WebSockets und ein prozesslokales In-Memory-Broadcast-Muster | [QB13] | bestätigt | [QB13] belegt WebSockets sowie die Begrenzung auf einen Prozess. |
| Z. 147: die drei `HF_HUB_*`-Variablen existierten und würden beim Import gelesen | [QB16] | bestätigt | [QB16] nennt alle drei Variablen und den Importzeitpunkt. |
| Z. 155: Windows 11 24H2+ könne signierte Win32-Apps über unternehmensweite Mikrofon-Policies gezielt adressieren | [QB20] | bestätigt | [QB20] nennt 24H2+, die gültige Signatur und die Einschränkung für unsignierte Apps. |
| Z. 156: `NSMicrophoneUsageDescription` sei erforderlich und Audio-Input-Hardened-Runtime-Entitlement sei dokumentiert | [QB18][QB19] | bestätigt | [QB19] trägt die Pflicht des Usage-Strings; [QB18] das Entitlement und den Hardened-Runtime-Weg. |

**Ergebnis der Stichprobe:** 32 geprüfte zitierte Faktenaussagen, 30 bestätigt, 0 abweichend, 2 nicht im Beleg.

## Nachrecherchen

| Gegenstand | Ergebnis | URL |
|---|---|---|
| Vosk-Code-Lizenz | Im Repository heißt die maßgebliche Datei `COPYING`, nicht `LICENSE`; sie beginnt mit „Apache License, Version 2.0“. Die GitHub-Repository-Metadaten führen ebenfalls Apache-2.0. | https://raw.githubusercontent.com/alphacep/vosk-api/master/COPYING · https://api.github.com/repos/alphacep/vosk-api |
| `py-webrtcvad` / eingebettetes WebRTC | Der Python-Wrapper ist MIT. Für `cbits/webrtc/` enthält dieselbe Datei zusätzlich eine BSD-3-Clause-artige WebRTC-Lizenz mit Erhaltungs- und Namensnennungsklauseln. | https://raw.githubusercontent.com/wiseman/py-webrtcvad/master/LICENSE |
| `webvtt-py` | MIT. | https://raw.githubusercontent.com/glut23/webvtt-py/master/LICENSE |
| `markdown-it-py` | MIT. | https://raw.githubusercontent.com/executablebooks/markdown-it-py/master/LICENSE |
| `python-pptx`-Notizen-API | Im aktuellen Quellcode existieren `Slide.has_notes_slide`, `Slide.notes_slide` und `NotesSlide.notes_text_frame`. Wichtig: Der Zugriff auf `notes_slide` **erzeugt** eine Notes-Folie, falls keine existiert; vor einem reinen Import muss deshalb erst `has_notes_slide` geprüft werden. `notes_text_frame` kann `None` liefern. | https://raw.githubusercontent.com/scanny/python-pptx/master/src/pptx/slide.py |
| `python-pptx`-Lizenz/PowerPoint-Abhängigkeit | PyPI führt MIT und beschreibt die Bibliothek als plattformfähig ohne installierte oder lizenzierte PowerPoint-Anwendung. | https://pypi.org/pypi/python-pptx/json |
| Windows Capture-Affinity | Primärquelle bestätigt WDA-Wert, Windows-10-2004-Grenze, Altsystem-Fallback und die fehlende DRM-Garantie. | https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity |
| Apple `sharingType` | Der vom Auftrag genannte JSON-Endpunkt lieferte beim Abruf 404. Der vorhandene Apple-Beleg [QB17] enthält jedoch die maßgebliche Aussage zu `.none`; die Planformulierung bleibt deshalb gestützt. | https://developer.apple.com/tutorials/data/documentation/appkit/nswindow/sharingtype.json · https://developer.apple.com/documentation/appkit/nswindow/sharingtype-swift.enum/none |
| FastAPI-Standarddokumentation | FastAPIs Quellcode setzt für Swagger UI standardmäßig jsDelivr-URLs für `swagger-ui-bundle.js` und `swagger-ui.css`; ReDoc verweist standardmäßig ebenfalls auf ein externes Bundle. Ohne Abschalten oder Self-Hosting verletzt ein aufrufbarer `/docs`-/`/redoc`-Endpunkt H1. | https://raw.githubusercontent.com/fastapi/fastapi/master/fastapi/openapi/docs.py · https://fastapi.tiangolo.com/how-to/custom-docs-ui-static-assets/ |

## Korrekturvorschläge

### Muss

1. **H1 und Director Mode widerspruchsfrei festlegen.** Der LAN-Director übermittelt Skript und Steuerdaten an eine andere Anwendung/ein anderes Gerät; das ist mit „keine Weitergabe … an externe … Anwendungen“ nicht vereinbar, sofern diese Formulierung absolut gilt. Ersetze in § 7 die LAN-Option entweder durch:  
   > „Director Mode ist ausschließlich Loopback (`127.0.0.1`/`::1`); eine Freigabe an LAN-Geräte ist nicht Teil dieses Produkts.“  
   Oder ändere H1 ausdrücklich und eng:  
   > „Ausnahme nur nach bewusster Nutzerfreigabe: eine lokale, vertrauenswürdige LAN-Director-Sitzung. Sie ist kein externer Dienst; Zielgerät, IP, Token, Ablaufzeit und aktive Freigabe werden sichtbar protokolliert.“  
   Ohne diese Produktentscheidung darf der Egress-Test keinen LAN-Pfad als H1-konform werten.

2. **FastAPI-Dokumentation netzlos machen.** Ergänze in § 7 und § 8:  
   > „Produktiv werden `docs_url=None` und `redoc_url=None` gesetzt. Falls API-Dokumentation ausgeliefert wird, liegen Swagger-UI-, ReDoc-, CSS- und Font-Dateien versionsfixiert im Paket; der Netzlos-Smoke-Test ruft `/docs`, `/redoc` und alle ausgelieferten UI-Routen auf.“  
   Das schließt die durch FastAPI-Standard-CDN-URLs belegte H1-Lücke.

3. **Lizenz-Gate vor Phase 1 schließen und konkretisieren.** Ersetze in § 13 den offenen Punkt „Vosk-Code-Lizenz und webrtcvad-Lizenz“ durch:  
   > „Verifiziert: Vosk-Code Apache-2.0 (`COPYING`); py-webrtcvad-Wrapper MIT plus eingebettete WebRTC-BSD-3-Clause-Pflichten; webvtt-py MIT; markdown-it-py MIT. Vor dem Bundle erzeugt der Lizenzbericht je Artefakt Lizenztext, Copyright-Hinweise und SPDX-Kennung; Qt-Module und Modellgewichte bleiben artefaktscharf zu prüfen.“  
   Die beauftragte LICENSE-Prüfung ist damit nicht mehr offen, ihre Distributionspflichten bleiben kontrollierbar.

4. **PPTX-Importer gegen Seiteneffekte und Leerfälle absichern.** Ersetze den Notizen-Satz in § 6 durch:  
   > „Der Import prüft je Folie zuerst `has_notes_slide`; nur dann liest er `notes_slide.notes_text_frame`. Fehlt die Notes-Folie oder ihr Textframe, wird keine Folie erzeugt und die Folie als ,keine Notizen‘ markiert. Der Spike prüft dies mit vorhandenen, fehlenden und gelöschten Notizplatzhaltern.“

5. **Offline-Gate zeitlich vorziehen.** Ergänze Phase 0 als erstes Teilziel:  
   > „Vor jedem Engine-, Import- oder UI-Spike: Paket-Smoke-Test im gesperrten Netz einschließlich Import aller Abhängigkeiten und Start/Ende der Anwendung; ein festgestellter Egress ist Go/No-Go.“  
   Socket-Guard und CI erst in Phase 5 zu bauen lässt vorherige Spikes die harte Anforderung unkontrolliert verletzen.

### Soll

1. **Quellenbindung von Z. 7 reparieren.** Ersetze `[QA18][QB01]` durch `[QA01][QA18][QB01]` oder streiche „MIT“ aus dieser Zeile. [QA01] ist der vorhandene lokale MIT-Beleg.

2. **DOCX-Formattreue als Annahme statt Eigenschaft formulieren.** Ersetze in § 6:  
   > „Der MVP extrahiert zunächst Absatz- und Run-Text einschließlich der im Testkorpus nachweisbar unterstützten Auszeichnung. Übernahme von Fett, Kursiv, Unterstreichen, Farbe und Hervorhebung sowie die Behandlung von Tabellen, Textfeldern, Fußnoten, Kommentaren und Änderungsverfolgung werden im Phase-0-Fidelity-Spike pro Testfall bestätigt oder als Verlust angezeigt.“  
   Damit wird die nicht durch [QC11][QC06] belegte Importtreue nicht vorweggenommen.

3. **Abnahme des Formatkorpus konkretisieren.** Ergänze Phase 0/1:  
   > „Der Fidelity-Korpus enthält je Format mindestens: leere Datei, nicht-UTF-8-Text, lange Absätze, mehrere Cues, gemischte Auszeichnung, leere PPTX-Notizen, ausgeblendete PPTX-Folien, OOXML mit externen Beziehungen, ZIP-Bombe, verschlüsseltes und bildbasiertes PDF sowie VTT/SRT mit Zeitcode und `NOTE`.“  
   Das deckt die im Plan genannten realen Formate und die Importgrenzen reproduzierbar ab.

4. **Zielwerte maschinenprüfbar operationalisieren.** Ergänze unter § 5.4:  
   > „Jeder Zielwert wird je Hardware, OS, Engine/Modellversion, Skript, Audioquelle und Messmethode protokolliert; Median und Fehlerrate werden aus Rohereignissen berechnet. Ein Zielwert ist eine Abnahmeschwelle, keine Produkteigenschaft.“  
   Der letzte Satz entspricht bereits Z. 107; die Messdefinition fehlt noch.

### Kann

1. **FastAPI vermeiden, wenn Director ausschließlich lokal bleibt.** Ein minimaler lokaler HTTP-/WebSocket-Server ohne OpenAPI-Dokumentationsrouten verringert Angriffs- und CDN-Prüfumfang; FastAPI bleibt zulässig, wenn die Muss-Korrektur zu `/docs` und `/redoc` umgesetzt wird.

2. **Formatstufe 3 mit Nachfrageindikator verbinden.** Ergänze je ausgeschlossenem Binär- oder Spezialformat (`.doc`, `.ppt`, `.key`, `.fdx`, `.odp`) einen anonymitätsfreien lokalen „nicht unterstützt“-Dialog und zähle nur lokal vom Nutzer exportierte Diagnosen. So entscheidet reale Nachfrage über weitere Parser, ohne Telemetrie zu erzeugen.

## Grenzen des Reviews

Die zwei „nicht im Beleg“-Befunde betreffen die Quellenbindung, nicht einen nachgewiesenen Sachfehler: Textreams MIT-Lizenz und die konkrete `python-docx`-Formattreue wurden unterschiedlich bewertet, weil erstere in einem **anderen vorhandenen** Beleg steht und letztere weiterhin einen Phase-0-Fidelity-Test benötigt. Aussagen, die der Plan ausdrücklich als Ziel, Spike, Annahme oder eigene Planungsentscheidung markiert, wurden nicht als unbelegte Produktfakten umklassifiziert.
