# PLAN.md – Lokaler Teleprompter mit Wortverfolgung

**Stand:** 2026-11-25 · **Status:** Entwicklungsplan v0.3 (Review eingearbeitet; Entscheidungen E1–E4 vom 2026-11-25), noch nicht umgesetzt · **Grundlage:** Tiefenrecherche in `research/00-quellen/` (78 Belegdateien QA/QB/QC, Befunde A–C). Quell-IDs in eckigen Klammern verweisen auf `research/00-quellen/belege/`. Bewertungen ohne Quell-ID sind Planungsentscheidungen.

## 1. Ziel und harte Anforderungen

Ein Teleprompter nach dem Vorbild von Textream (macOS, Swift) [QA18][QB01], aber in Python, plattformübergreifend und vollständig lokal. Textream selbst steht unter MIT [QA01].

| ID | Anforderung | Abnahmekriterium |
|---|---|---|
| H1 | **Vollständig lokal.** Keine Weitergabe von Audio, Text, Metadaten oder Nutzungsdaten an externe Dienste oder Anwendungen. Kein Update-Check, keine Telemetrie, keine Modell-Downloads zur Laufzeit, keine CDN-Assets, keine Cloud- oder Office-Konvertierung. | Egress-Test (§ 8) besteht mit gesperrtem Netz; Socket-Monitoring zeigt nur Loopback. **Einzige Ausnahme (E6):** eine bewusst gestartete LAN-Director-Sitzung zu einem eigenen Gerät; Zielgerät, IP, Token, Ablaufzeit und aktive Freigabe werden sichtbar protokolliert. Außerhalb einer aktiven Sitzung wertet der Egress-Test jeden LAN-Pfad als Verstoß. |
| H2 | **Formate entsprechen realen Szenarien** (Präsentation, Video/Schulung, Rede, Drehbuch, Transkript). | Formatstufen § 6 mit Fidelity-Testkorpus. |
| H3 | Deutsch und Englisch, CPU-only auf einem Business-Laptop ohne dedizierte GPU. | Messwerte aus Phase 0 erfüllen § 5.4. |
| H4 | Drei Betriebsarten wie Textream: Wortverfolgung, Classic (feste Geschwindigkeit), sprachaktiviert. | Funktionstests je Modus. |

**Bewusst ausgeschlossen:** Textreams Update-Check beim Start [QA01][QB06], Apple-Spracherkennung `SFSpeechRecognizer` (nicht plattformübergreifend; Netz-/Datenschutzsemantik nicht übertragbar) [QA18][QA01], Pflicht-Abhängigkeit von LibreOffice wie bei QPrompt [QC02].

## 2. Entscheidungen und Annahmen

Entschieden durch Andreas am 2026-11-25:

- **E1 Plattform:** Windows zuerst – verbindlich. macOS danach, Linux zuletzt. Begründung: Nur unter Windows ist das Ausblenden aus Bildschirmfreigaben dokumentiert machbar [QB02]; macOS hat dafür keinen tragfähigen Weg mehr [QB17], Linux keinen belegten [B-befunde § 3].
- **E2 Verteilung:** Das Tool wird **kostenfrei öffentlich zur Verfügung gestellt** (siehe § 9a). Damit gelten die Weitergabepflichten aller gebündelten Komponenten von Anfang an, nicht erst später.
- **E3 Sprache:** **Deutsch vorrangig.** Akzeptanztests, Zielwerte § 5.4, Normalisierungsregeln (Zahlen, Abkürzungen) und Testkorpus werden zuerst für Deutsch erfüllt; Englisch folgt mit eigener Abnahme, ohne Deutsch zu blockieren. UI-Texte zweisprachig, Standard Deutsch.
- **E5 Paketgröße:** so klein wie möglich, **nicht „riesig“, wenn vermeidbar**. Die konkrete Größe wird in Phase 0 gemessen und entschieden (§ 9b), nicht vorab festgelegt.
- **E6 Fernsteuerung im WLAN:** **gewünscht** (Andreas, 2026-11-25). Damit gilt die enge H1-Ausnahme: eine bewusst gestartete LAN-Director-Sitzung zu einem eigenen Gerät ist kein externer Dienst. Bedingungen nach § 7 (Standard aus, Einmal-Token, Ablaufzeit, Origin-Prüfung, sichtbarer Indikator, Protokoll von Zielgerät/IP/Token-Ablauf); der Egress-Test erlaubt ausschließlich diesen Listen-Port im lokalen Netz und nur während einer aktiven Sitzung.
- **E7 Veröffentlichung:** GitHub, **zunächst privates Repository**. Öffentlich erst nach Lizenzentscheidung (§ 12) und Release-Gate § 9a.
- **E4 Messgerät Phase 0:** Andreas’ **Honor MagicBook Pro 14 mit Intel Core Ultra 9 285H** (Angabe Andreas, 2026-11-25). RAM, Windows-Build und Mikrofon werden zu Beginn von Phase 0 am Gerät protokolliert.
  - **Folge:** Das Gerät ist voraussichtlich deutlich stärker als ein typischer Business-Laptop. Damit H3 (CPU-only auf Business-Laptop) nicht nur auf Spitzenhardware belegt wird, misst Phase 0 zusätzlich mit gedrosseltem Profil: ASR auf 2 bzw. 4 Threads begrenzt, Windows-Energiesparmodus, Akkubetrieb. Abnahme gilt erst, wenn § 5.4 auch im gedrosselten Profil erfüllt ist.
  - NPU/iGPU-Beschleunigung bleibt außerhalb des Umfangs (H3 = CPU-only); allenfalls spätere, optionale Spur nach eigener Recherche.

Weiterhin Annahme:

- **A3 Modelle** werden mit dem Installer ausgeliefert oder per bewusster, manueller Modellpaket-Installation (Datei vom Nutzer) eingespielt – nie automatisch aus dem Internet.

## 3. Architektur

```
┌──────────────────────── Prozess (Python 3.12/3.13) ────────────────────────┐
│ UI: PySide6 + Qt Quick/QML  ── Overlay / schwebend / Vollbild / Spiegel      │
│        ▲ Zustand (Cursor, Tempo, Modus)                                      │
│ Kern: Dokumentmodell · Session-Steuerung · Einstellungen (lokal, JSON)       │
│        ▲ Tokens + Offsets                ▲ Kommandos                          │
│ Tracking: Normalisierung · Fenster-Matcher (RapidFuzz)   Director (optional) │
│        ▲ Teil-/Endergebnisse                              FastAPI/WebSocket   │
│ ASR-Adapter: Vosk (primär) | whisper.cpp (Spur B)        127.0.0.1 Standard   │
│        ▲ 16 kHz mono PCM                                                      │
│ Audio: sounddevice/PortAudio → Resampling → VAD (Silero ONNX / webrtcvad)    │
│ Import: Parser je Format → gemeinsames Dokumentmodell (sandboxed Limits)     │
│ Plattformadapter: Windows (WDA, ctypes) · macOS (PyObjC Safe Area)           │
└──────────────────────────────────────────────────────────────────────────────┘
```

Kernprinzip: **Alle Komponenten hinter Schnittstellen** (`AsrEngine`, `Importer`, `PlatformAdapter`), damit Engines und Plattformen getauscht werden können, ohne Tracking oder UI anzufassen.

### 3.1 Dokumentmodell (kanonisch)

Semantische Blöcke `heading`, `paragraph`, `cue` (Regieanweisung), `pause`, `slide_break`, `marker` sowie Inline-Spans `bold`, `italic`, `underline`, `color`, `highlight` [C-befunde § 4, QC04, QC08]. Jedes Token behält Original-Zeichenoffset, damit Tracking-Cursor und Anzeige deckungsgleich sind [QA18]. Cues werden beim Tracking übersprungen, wie Textream Klammer-Anmerkungen überspringt [QA18].

Speicherformat: versioniertes Projekt-JSON (`.tprompt.json`, Schema-Version im Kopf), Export als Markdown und TXT [C-befunde § 5]. Kein Rückschreiben nach PPTX.

**Cue-Konvention (Vorschlag):** `[Regieanweisung]` in eckigen Klammern (Textream-Praxis [QC01]), `>>>` als Sprung-/Markerzeichen (Teleprompter-Pro-Praxis [QC04]), `//pause` bzw. `[Pause]` als Pause. Fountain-Klammeranweisungen werden auf `cue` gemappt [QC08].

## 4. Benutzeroberfläche und Plattform

- **Toolkit:** PySide6 mit Qt Quick/QML. Fensterflags `Qt.Tool`, `FramelessWindowHint`, `WindowStaysOnTopHint`, `WindowTransparentForInput` sind dokumentiert [QB21]; QML liefert `opacity`, `scale`, `transform` für flüssiges Scrollen und Spiegelung [QB04]. Lizenz: LGPLv3 nur bei Einhaltung der Bedingungen; GPL-only-Module meiden; Qt-SBOM (SPDX, ab Qt 6.8) nutzen [QB08].
- **Anzeigemodi:** (1) Overlay oben mittig nahe Kamera, (2) schwebendes Fenster, (3) Vollbild auf wählbarem Monitor mit Spiegelung (horizontal, für Teleprompter-Glas).
- **Kameranähe:** macOS über PyObjC `NSScreen.safeAreaInsets`/`auxiliaryTopLeftArea`/`auxiliaryTopRightArea` statt fester Notch-Maße [QB09][QB11]. Windows: kein Standard für Kameraposition belegt → obere Mitte plus speicherbarer Nutzer-Versatz.
- **Ausblenden aus Bildschirmfreigaben:**
  - Windows: `SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE=0x11)` per `ctypes` über `winId()`; ab Windows 10 2004, darunter Verhalten wie `WDA_MONITOR`; laut Microsoft kein DRM-/Sicherheitsschutz [QB02]. UI zeigt Status „angefordert / bestätigt / nicht verfügbar“.
  - macOS: `NSWindow.sharingType = .none` laut Apple Legacy und nicht zum Verbergen geeignet [QB17] → **keine Zusage**; Nutzerhinweis „Overlay kann in Freigaben sichtbar sein; nur Fenster/App statt Bildschirm freigeben“.
  - Linux: kein belegter Mechanismus → keine Zusage.
- **Steuerung:** Tastaturkürzel (Start/Pause, Tempo ±, Sprung zu Marker, Zurück), Mausrad, optional Presenter-Fernbedienung (sendet Tastendrücke).
- **Lesbarkeit:** Schriftgröße, Zeilenbreite, Kontrast, Lesemarke frei einstellbar. OpenDyslexic erst nach Lizenzprüfung bündeln (Lücke B § 8).

## 5. Spracherkennung und Wortverfolgung

### 5.1 Audio

`python-sounddevice` (PortAudio, MIT, Win/macOS/Linux, Callback-Streams, Over-/Underflow-Flags) [QA11]. Eingang deterministisch auf 16 kHz mono 16-bit resamplen [QA10]. Gerätewechsel und Reconnect mit verzögertem Neustart behandeln (Textream-Muster) [QA18]. Bluetooth-Headsets (HFP) gesondert testen – Problemlage unbelegt [A-befunde § 5].

VAD: Silero VAD (MIT, ONNX-CPU, laut Projekt <1 ms je ≥30-ms-Chunk, keine Telemetrie) [QA09]; Alternative `webrtcvad` (Modi 0–3, 10/20/30-ms-Frames) nach Lizenzprüfung [QA10]. VAD steuert den sprachaktivierten Modus und spart ASR-Last in Sprechpausen.

### 5.2 Engines

| Spur | Engine | Begründung | Risiko |
|---|---|---|---|
| **A (primär)** | **Vosk** mit `vosk-model-small-de-0.15` (45 MB) und `small-en-us-0.15` (40 MB), Apache-2.0 [QA13] | Echtes Streaming mit `PartialResult()` [QA02][QA12]; Python-Binding [QA03]; Wortliste/Grammatik zur Laufzeit per `SetGrammar` [QA12]; ca. 300 MB RAM [QA13] | DE-WER small 13,75 % (Tuda) bzw. 30,67 % (Podcast) [QA13] – für Tracking evtl. ausreichend, für Transkription nicht. Code-Lizenz separat prüfen. Autodownload-API nie verwenden, nur lokale Modellpfade [QA21]. |
| **B (Qualität)** | **whisper.cpp** + mehrsprachiges Whisper `small` (466 MiB) oder `base` (142 MiB), Code und Gewichte MIT [QA04][QA19][QA20] | Höhere Erkennungsqualität erwartbar, CPU-only auf allen drei OS [QA04] | Kein natives Streaming (30-s-Fenster) [QA19] → eigene Commit-Schicht nach LocalAgreement-Prinzip nötig; Referenzlatenz 3,3 s nicht übertragbar [QA06]. Downloadskript nie in der App [QA20]. |
| C (Beobachtung) | sherpa-onnx (Apache-2.0, Streaming, kein Internet bei ASR) [QA14][QA15]; Moonshine (MIT, Streaming, DE gelistet; nichtkommerzielle Lizenz bei Legacy-Nicht-Englisch-Modellen!) [QA08][QA22] | Potenziell bessere Streaming-Qualität | Kein deutsches Modellartefakt mit Lizenz/Größe/WER verifiziert → erst nach Nachrecherche. |
| verworfen | faster-whisper als Laufzeitdefault | lädt bei Modellnamen automatisch vom Hugging-Face-Hub [QA05] | Nur mit explizitem lokalem Pfad und `HF_HUB_OFFLINE=1` vor Import zulässig [QB16]. |
| verworfen | NVIDIA Parakeet/Canary | DE-Modell, Lizenz, CPU-Tauglichkeit nicht belegt [QA16] | – |

### 5.3 Abgleich-Algorithmus (Tracker)

Abgeleitet aus Textreams Cursor-Ansatz [QA18], aber ohne dessen ungebremste Vorwärtssprünge:

1. Skript tokenisieren: Original-Offset + Vergleichsform (Unicode NFKC, Kleinschreibung, Satzzeichen entfernt). Zahlen- und Abkürzungsnormalisierung (z. B. „2026“ ↔ „zweitausendsechsundzwanzig“, „z. B.“) als eigene, getestete Regeltabelle je Sprache. RapidFuzz normalisiert seit v3 nicht implizit [QA17].
2. Suche nur in einem **Cursorfenster** (Startwert 10 Tokens zurück, 40 voraus; in Phase 0 kalibrieren).
3. Bewertung reihenfolgesensitiv (Levenshtein-/`ratio`-basiert über Tokenfolgen, RapidFuzz MIT [QA17]); `token_set_ratio` nicht als Hauptscore.
4. **Commit-Regel:** Vorwärtsbewegung nur bei Mindestscore **und** ≥2 konsistenten Folgetokens; Einwort-Treffer mit strengerer Schwelle. Unter Schwelle: nicht springen, weiter zuhören.
5. Auslassungen/Einfügungen bis 3 Tokens überbrücken (wie Textream [QA18]); größere Sprünge nur, wenn ein späteres Fenster eindeutig besser passt (Abstandsschwelle zum zweitbesten Kandidaten).
6. Rückwärtssprung (Sprecher wiederholt einen Satz) nur bei sehr eindeutigem Treffer und mit Verzögerung; manuell jederzeit per Taste.
7. Optional (Spur A): Vosk-Grammatik aus dem aktuellen Fenster plus `[unk]` [QA12] – A/B-Test gegen freie Erkennung.
8. Phonetik (Kölner Phonetik) nur als späteres Experiment; keine belegte Python-Implementierung geprüft [A-befunde § 4].

Anzeige: gesprochene Wörter dimmen, aktuelle Zeile an der Lesemarke halten, Scrollen interpoliert (QML-Animation), nie ruckartig.

### 5.4 Zielwerte (in Phase 0 zu bestätigen oder anzupassen)

| Messgröße | Ziel |
|---|---|
| Latenz Sprache → Cursorbewegung (Median) | ≤ 700 ms Spur A, ≤ 2 s Spur B |
| Falsche Vorwärtssprünge > 1 Satz | ≤ 1 je 10 Minuten Skript |
| „Stelle verloren“ ohne Selbstheilung innerhalb 3 s | ≤ 1 je 10 Minuten |
| CPU-Last gesamt | ≤ 35 % auf 4-Kern-Laptop, kein Lüfterdauerlauf |
| RAM | ≤ 800 MB Spur A |

Diese Werte sind **Abnahmeschwellen, keine belegten Eigenschaften** der Engines. Jeder Messwert wird je Hardware, OS, Engine-/Modellversion, Skript, Audioquelle und Messmethode protokolliert; Median und Fehlerraten werden aus Rohereignissen berechnet.

## 6. Formatunterstützung

Alle Parser lokal in Python, ohne LibreOffice, Office-Automation oder Cloud [C-befunde Empfehlung].

| Stufe | Format | Szenario | Parser (Lizenz) | Bemerkung |
|---|---|---|---|---|
| **MVP** | `.txt` | universell | stdlib + `charset-normalizer` (MIT) [QC23] | UTF-8 zuerst, sonst Erkennung (Windows-1252, UTF-16) mit Anzeige und manuellem Override |
| MVP | `.md` | Video-/Technikskripte | `mistune` (BSD-3) [QC22] oder `markdown-it-py` nach LICENSE-Prüfung [QC21] | Roh-HTML deaktiviert |
| MVP | `.docx` | Word, Google-Docs-Export [QC03] | `python-docx` (MIT) [QC11] | MVP extrahiert Absatz-/Run-Text mit der im Testkorpus nachweisbar unterstützten Auszeichnung; Übernahme von Fett, Kursiv, Unterstreichen, Farbe, Hervorhebung sowie Behandlung von Tabellen, Textfeldern, Fußnoten, Kommentaren und Änderungsverfolgung wird im Phase-0-Fidelity-Spike je Testfall bestätigt oder als Verlust angezeigt [QC06] |
| MVP | `.pptx` | Präsentation/Online-Meeting: Sprechernotizen [QC01] | `python-pptx` (MIT) [QC12] | Je Folie `slide_break` + Notizen; Optionen: ausgeblendete Folien überspringen, Folien ohne Notizen markieren. Import prüft je Folie zuerst `has_notes_slide` und liest nur dann `notes_slide.notes_text_frame` – sonst würde python-pptx eine Notizfolie anlegen; fehlende Notizen → Folie als „keine Notizen“ markieren. Spike mit vorhandenen, fehlenden und gelöschten Notizplatzhaltern. Keynote/Google Slides → lokaler PPTX-Export durch Nutzer [QC01] |
| MVP | `.rtf` | Rich-Text-Skripte [QC03][QC04] | `striprtf` (BSD-3) [QC18][QC28] | Nur Text; Farberhalt erst Stufe 2 (eigener RTF-Tokenizer) |
| MVP | `.pdf` (Textlayer) | Reden, freigegebene Skripte [QC03] | `pypdf` (BSD-3) [QC15][QC26], Fallback `pdfminer.six` (MIT) [QC16][QC27] | Keine OCR; klare Meldung bei Bild-/verschlüsseltem PDF. **Kein PyMuPDF** (AGPL) [QC17] |
| **Stufe 2** | `.odt` | LibreOffice Writer | `odfdo` (Apache-2.0) [QC14][QC25] | |
| Stufe 2 | `.vtt` / `.srt` | Transkripte/Untertitel [QC07] | `webvtt-py` nach LICENSE-Prüfung [QC20]; SRT eigener kleiner Parser (pysrt ist GPLv3, seit 2020 ohne Release [QC19]) | Zeitcodes als Marker erhalten |
| Stufe 2 | `.fountain` | Drehbuch [QC08] | eigener schmaler Parser (Spezifikation fountain.io) oder `screenplain` nach Lizenzprüfung [QC33] | Figuren, Dialog, Klammeranweisungen → `cue` |
| Stufe 2 | RTF mit Farben | Profi-Praxis [QC04] | eigener Tokenizer | |
| **Stufe 3** | `.fdx`, `.odp`, `.key`, `.doc`, `.ppt`, Layouttreue, PPTX-Rückschreiben | Spezialfälle | je eigener Spike | Nur nach Bedarf und Fidelity-Test; nie per Laufzeitkonvertierung über LibreOffice/Cloud |

Weitere Eingaben: Einfügen aus Zwischenablage (Text/HTML → bereinigt) und Drag-and-drop.

### 6.1 Sicherer Import

Untrusted-Input-Regeln für OOXML/ODF/XML [QC06][QC09][QC10]: Größenlimit je Datei, Limits für ZIP-Mitgliederzahl, entpackte Gesamtgröße und Kompressionsverhältnis (ZIP-Bomben), Pfad-Traversal-Prüfung, keine externen Entities/Netzzugriffe (Einsatz von `defusedxml` prüfen), Makros werden nie ausgeführt, Expat-Version prüfen [QC10], Parsing in Hilfsprozess mit Timeout, verständliche Fehlermeldung bei Verschlüsselung oder fehlendem Text.

## 7. Director Mode (Fernsteuerung)

Textream liefert eine Web-Oberfläche per HTTP und Zustände per WebSocket (100-ms-Takt) – ohne erkennbare Loopback-Bindung, Origin-Prüfung oder Authentifizierung [QB05][QB10]. Unser Design:

- Standard **aus**. Wenn an: Bindung `127.0.0.1`/`::1` (kein Firewall-Dialog). Die folgende LAN-Freigabe ist Bestandteil des Produkts (E6).
- „Im WLAN freigeben“ ist eine bewusst gestartete Sitzung: Bindung nur an gewählte private LAN-Adresse, kryptografisch zufälliges Einmal-Token im QR-Link (`qrcode`, BSD-artig [QB14]), Ablaufzeit, Token-Prüfung vor HTTP **und** WebSocket, strenge Host-/Origin-Prüfung, sichtbarer Sitzungsindikator und Ein-Klick-Beenden.
- Framework: FastAPI/uvicorn mit In-Memory-Broadcast (genügt für einen Prozess) [QB13]. FastAPI lädt Swagger-UI/ReDoc standardmäßig von einem CDN → produktiv `docs_url=None`, `redoc_url=None`, `openapi_url=None`; falls Doku ausgeliefert wird, alle Assets versionsfixiert im Paket.
- Web-UI vollständig im Paket, keine CDN-Skripte/-Fonts.
- TLS mit selbstsigniertem Zertifikat nur als Expertenoption (Browserwarnungen).
- Funktionen: Skript ersetzen/bearbeiten, Start/Stopp, Tempo, Sprung zu Marker, Fortschrittsanzeige.

## 8. Offline-Garantie: erzwingen und nachweisen

1. **Abhängigkeits-Allowlist + Lockfile** (Hashes); keine Pakete mit Updater/Telemetrie.
2. Falls irgendeine Abhängigkeit `huggingface_hub` zieht: `HF_HUB_OFFLINE=1`, `HF_HUB_DISABLE_TELEMETRY=1`, `HF_HUB_DISABLE_UPDATE_CHECK=1` vor dem Import setzen [QB16] – besser: Abhängigkeit vermeiden.
3. **Laufzeitwächter:** Beim Start wird ein Socket-Guard installiert, der ausgehende Verbindungen außer Loopback und (bei aktiver Director-Sitzung) dem eigenen LAN-Listen-Port blockiert und protokolliert.
4. **CI-Tests** (erste Fassung bereits in Phase 0, siehe § 10): (a) statische Suche nach URLs/Updater/Telemetrie im Code und Paket; (b) Testsuite und Paket-Smoke-Test in netzlosem Namespace (Linux `unshare -n`) bzw. `pytest-socket`; (c) Socket-Monitoring während eines 10-Minuten-Sitzungsszenarios; (d) Prüfung, dass kein Modell-/Tokenizer-/Segmenter-Download versucht wird [QA05][QA06][QA21]; (e) Aufruf aller ausgelieferten Web-Routen (inkl. ggf. `/docs`, `/redoc`) im Netzlos-Test.
5. **SBOM** (CycloneDX Python [QB15] + Qt-SPDX [QB08]) und Lizenzbericht als Release-Artefakt.
6. Lokale Daten: Skripte und Einstellungen nur im Benutzerprofil; keine Audioaufzeichnung standardmäßig; optionales Debug-Log enthält keine Transkripte, außer der Nutzer aktiviert es ausdrücklich.

## 9. Packaging und Betrieb

- **Windows (zuerst, E1):** PyInstaller **onedir** (einfacher zu debuggen, transparenter) [QB12]; per-user-Installation ohne Adminrechte; **Code-Signing früh, für öffentliche Weitergabe zwingend (§ 9a)**, weil Windows 11 24H2+ Mikrofon-Policies nur signierte Win32-Apps gezielt adressieren kann [QB20]. Mikrofon-Datenschutzeinstellung im Ersteinrichtungsdialog erklären.
- **macOS:** `NSMicrophoneUsageDescription` [QB19], Hardened Runtime mit Entitlement `com.apple.security.device.audio-input` [QB18], Signierung und Notarisierung (Details offen).
- **Linux:** AppImage oder Flatpak – offen, Flatpak-Mikrofonportal prüfen.
- Vergleich Nuitka/Briefcase sowie Antivirus-Verhalten im Packaging-Spike (offene Lücke).
- Modellpakete getrennt versioniert, mit SHA-256 geprüft, Lizenzdateien beigelegt.

## 9a. Öffentliche kostenfreie Weitergabe (aus E2)

Kostenfrei heißt nicht pflichtenfrei. Vor dem ersten öffentlichen Release gilt:

- **Qt/PySide6 (LGPLv3):** dynamisch gelinkt lassen (PyInstaller-onedir erfüllt das praktisch), Nutzern den Austausch der Qt-/PySide6-Bibliotheken ermöglichen, LGPL-Text und Hinweis auf die Bezugsquelle des Qt-Quellcodes beilegen, keine GPL-only-Qt-Module [QB08]. Vor Release mit Qt-Lizenz-FAQ gegenprüfen.
- **Weitere Komponenten:** Lizenztexte und Copyright-Vermerke aller gebündelten Pakete und Modelle in `THIRD_PARTY_NOTICES` (aus SBOM generiert, § 8). Vosk-Modelle und Vosk-Code Apache-2.0 [QA13][review-plan.md], Whisper-Gewichte und whisper.cpp MIT [QA19][QA20]. **Ausgeschlossen:** Komponenten mit nichtkommerziellen, AGPL- oder unklaren Lizenzen (Moonshine-Legacy-Nicht-Englisch-Modelle [QA08], PyMuPDF [QC17], pysrt [QC19]) – auch bei kostenfreier Weitergabe, weil Nutzer das Tool beruflich einsetzen können.
- **Eigene Lizenz:** offen (§ 12 Nr. 3). Vorschlag Apache-2.0 oder MIT, damit Konzerne es ohne Rechtsprüfungsaufwand einsetzen können; GPL wäre möglich, erschwert aber Unternehmenseinsatz.
- **Code-Signing:** Für öffentliche Windows-Downloads zwingend einplanen (SmartScreen-Warnungen, Mikrofon-Policies ab Windows 11 24H2 [QB20]). Kostenfreie oder günstige Optionen für Open-Source-Projekte vor Phase 5 recherchieren – nicht belegt.
- **Updates:** Kein In-App-Update-Check (H1). Neue Versionen nur über manuell aufgerufene Release-Seite; In-App-Hinweis höchstens „Version x.y, Release-Seite: …“ als Text.
- **Transparenz:** Datenschutzhinweis im Installer/README: „verarbeitet Mikrofonaudio ausschließlich lokal, keine Netzwerkverbindungen“; Egress-Testbericht und SBOM je Release veröffentlichen, damit Dritte H1 nachprüfen können.
- **Haftungsausschluss** in der Lizenz; keine Zusage, dass das Overlay in Bildschirmfreigaben unsichtbar bleibt (§ 4).

## 9b. Paketgröße minimieren (aus E5)

Belegte Modellgrößen: Vosk small DE 45 MB, small EN 40 MB [QA13]; Whisper base 142 MiB, small 466 MiB [QA19][QA20]. Die Größe von PySide6/Qt Quick im PyInstaller-Bundle ist **nicht belegt** und wird gemessen.

Prüfauftrag in Phase 0 (Messung jeweils gepackt und installiert):

1. Minimalbasis: App + Qt Quick + Vosk small DE – Referenzgröße.
2. Englisches Modell im Basispaket oder als Zusatzpaket (E3: Deutsch hat Vorrang)?
3. Qt-Verschlankung: nur benötigte Qt-Module/Plugins/Übersetzungen bündeln, ungenutzte (z. B. WebEngine, 3D, Multimedia, sofern nicht nötig) ausschließen; Wirkung messen.
4. Spur B nur, wenn sie auf dem MagicBook einen messbaren Tracking-Gewinn bringt; dann kleinstes ausreichendes Modell (base vor small) und Prüfung quantisierter whisper.cpp-Modelle (Größe/Lizenz/Qualität noch nicht belegt) – immer als optionales, manuell eingespieltes Zusatzpaket (A3), nie im Basisinstaller, nie Auto-Download.
5. Gegenprobe Packager: PyInstaller onedir vs. Nuitka (Größe, Startzeit, AV-Fehlalarme).

Entscheidungsregel: Basisinstaller enthält nur, was für Deutsch-Wortverfolgung mit Spur A nötig ist. Jede weitere Komponente braucht einen gemessenen Nutzen. Ergebnis als Größen-Tabelle im Phase-0-Messbericht; Zielwert wird danach in § 5.4 ergänzt.

## 10. Umsetzungsphasen

Jede Phase endet mit einem prüfbaren Ergebnis; Phase 0 ist ein **Go/No-Go-Gate**.

| Phase | Inhalt | Ergebnis / Gate |
|---|---|---|
| **0 – Spikes & Messung** | (0) **Zuerst Offline-Gate:** Netzlos-Smoke-Test (Linux `unshare -n` bzw. gesperrte Firewall) inkl. Import aller Abhängigkeiten und Start/Ende; jeder festgestellte Egress ist No-Go, bevor weitere Spikes laufen; (a) Gerätesteckbrief Honor MagicBook Pro 14 (Generation, CPU, RAM, Windows-Build, internes Mikrofon + ein Headset) protokollieren; Vosk-small-DE (zuerst) und -EN sowie whisper.cpp-small/base auf diesem Gerät, jeweils normal und im gedrosselten Profil (E4): Latenz, CPU, RAM; (b) Tracker-Prototyp gegen Testkorpus (≥ 4 deutsche + 2 englische Skripte, je ≥ 5 Min., mit Versprechern, Auslassungen, Wiederholungen, Zahlen, Eigennamen); (c) WDA-Test gegen Teams, Zoom, OBS, Snipping Tool; (d) python-pptx-Notizen- und python-docx-Formatierungs-Spike; (e) Paketgrößen-Prüfung nach § 9b; (e2) Lizenzbericht je Artefakt (Lizenztext, Copyright, SPDX) für Qt-Module und Modellgewichte; (f) Fidelity-Korpus je Format: leere Datei, nicht-UTF-8, lange Absätze, mehrere Cues, gemischte Auszeichnung, leere PPTX-Notizen, ausgeblendete Folien, OOXML mit externen Beziehungen, ZIP-Bombe, verschlüsseltes und bildbasiertes PDF, VTT/SRT mit Zeitcode und `NOTE` | Messbericht; Entscheidung Spur A/B; Zielwerte § 5.4 bestätigt oder angepasst |
| **1 – Kern & Import MVP** | Dokumentmodell, Projekt-JSON, Importer TXT/MD/DOCX/PPTX/RTF/PDF mit Sicherheitslimits, Fidelity-Testkorpus | Importtests grün; Fuzz-/Bombentests |
| **2 – Anzeige & Classic** | Qt-Quick-Prompter, drei Anzeigemodi, Spiegelung, Classic-Scroll 0,5–8 Wörter/s (wie Textream), Tastatursteuerung, Einstellungen | Bedienbarer Teleprompter ohne Sprache |
| **3 – Wortverfolgung** | Audio, VAD, ASR-Adapter (Spur aus Phase 0), Tracker § 5.3, Dimmen/Lesemarke, sprachaktivierter Modus | Zielwerte § 5.4 auf Testkorpus |
| **4 – Plattform Windows** | WDA-Ausblendung mit Statusanzeige, Kamera-Versatz, Mehrmonitor, Mikrofonrechte-Dialog | Capture-Matrix dokumentiert |
| **5 – Offline-Nachweis & Packaging Windows** | Socket-Guard, CI-Egress-Tests, SBOM, signierter onedir-Installer per-user | Pilot-Build; Egress-Test grün |
| **6 – Director Mode** | Loopback-Standard, LAN-Sitzung mit Token/QR, lokale Web-UI | Sicherheitstest (Token, Ablauf, Origin) |
| **7 – Pilot / öffentliche Beta** | 3–5 Nutzer, danach öffentliche Beta mit THIRD_PARTY_NOTICES, SBOM und Egress-Bericht (§ 9a), reale Aufnahmen/Meetings; Fehlerliste | Pilotbericht |
| **8 – Stufe-2-Formate & macOS** | ODT, VTT/SRT, Fountain, RTF-Farben; macOS-Build mit Safe-Area, Notarisierung | |
| 9 – Linux, Stufe 3 | nach Bedarf | |

## 11. Risiken

| Risiko | Wirkung | Gegenmaßnahme |
|---|---|---|
| Deutsche Erkennung des kleinen Vosk-Modells zu schwach (Podcast-WER 30,67 % [QA13]) | Tracker verliert Stelle | Fenster-Grammatik testen, Spur B, großes Modell (1,9 GB, aber laut Modellseite ohne dynamische Vokabularänderung [QA13]) |
| Whisper-Streaming zu träge | spürbare Verzögerung | base-Modell, kurze Fenster, Hybrid: Vosk für Cursor, Whisper nur zur Korrektur |
| WDA greift in einzelnen Meeting-Tools nicht | Overlay sichtbar | Capture-Matrix, ehrliche Statusanzeige, Empfehlung „Fenster statt Bildschirm teilen“ |
| Konzern-IT blockiert unsignierte App oder Mikrofon | kein Pilot | Signierung früh, Freigabe mit IT abstimmen [QB20] |
| Lizenzkonflikte (Qt LGPL, GPL-Parser, AGPL PyMuPDF, nichtkommerzielle Moonshine-Modelle) | Verteilungsverbot | Lizenz-Gate in Phase 0 und SBOM je Release [QB08][QC17][QC19][QA08] |
| Bösartige Dokumente | Absturz/DoS | § 6.1, Hilfsprozess mit Timeout |
| Ein-Entwickler-Abhängigkeit wie bei Textream | Wartungsstau | klare Modulgrenzen, Tests, Doku |

## 12. Entscheidungen

Entschieden (2026-11-25): Windows zuerst (E1), kostenfreie öffentliche Weitergabe (E2), Deutsch vorrangig (E3), Messung auf Honor MagicBook Pro 14 / Core Ultra 9 285H (E4), Paket so klein wie möglich (E5), WLAN-Fernsteuerung (E6), GitHub zunächst privat (E7).

Noch offen:

1. RAM und Windows-Build des MagicBook Pro 14 – werden zu Beginn von Phase 0 am Gerät abgelesen.
2. Paketgröße: Grundsatz entschieden (E5, klein halten); konkrete Zusammensetzung nach Messung in Phase 0 (§ 9b).
3. Lizenz des eigenen Quellcodes (§ 9a) – spätestens vor dem Wechsel des Repositorys auf öffentlich.

## 13. Bekannte Recherchelücken (vor Umsetzung schließen)

- Deutsches Streaming-Modell für sherpa-onnx/Moonshine mit Lizenz, Größe, WER [A § Lücken 7].
- Bluetooth-HFP-Verhalten von PortAudio [A § 5].
- Linux-Mechanismus für Capture-Ausblendung (vermutlich keiner) [B § 3].
- Nuitka/Briefcase, AV-Fehlalarme, Notarisierung, AppImage/Flatpak [B § 6].
- OpenDyslexic-Lizenz, belastbare Lesbarkeitswerte für Teleprompter [B § 8].
- FDX-Parser; LICENSE-Abgleich weiterer Parser mit leerem PyPI-Lizenzfeld (screenplain) [C § Lücken].
- **Im Review verifiziert (2026-11-25):** Vosk-Code Apache-2.0 (`COPYING`); py-webrtcvad MIT plus eingebettete WebRTC-BSD-3-Clause; webvtt-py MIT; markdown-it-py MIT; python-pptx `has_notes_slide`/`notes_slide` [review-plan.md].
- BIGVU/Teleprompter Premium-Formatumfang nicht belegt [C § Lücken 1].
