# Messbericht Phase 0

**Datum:** 2026-11-25/26 · **Gerät:** Honor MagicBook Pro 14 (Messgerät nach E4)

> **Einschränkung, die alle Erkennungswerte betrifft:** Als Tonquelle diente die
> lokale Windows-Sprachausgabe (Hedda, Zira), nicht eine echte Stimme über das
> Mikrofon. Es gibt keinen Raumhall, keine Störgeräusche, keinen Akzent. Die
> Werte belegen, dass Verfolgung und Rechenlast funktionieren – **nicht**, dass
> die Zielwerte mit deiner Stimme erreicht werden. Diese Abnahme steht aus.

## 1. Ergebnis und Entscheidung

| Frage | Ergebnis |
|---|---|
| Offline-Gate | bestanden (Abschnitt 3), mit der dort genannten Einschränkung |
| Erkennungsspur | **Spur A (Vosk small)**. Spur B (whisper.cpp) verfehlt die Zielwerte für Deutsch in jedem Profil und wird in der Anwendung nicht angeboten |
| Vosk-Grammatik (§ 5.3 Nr. 7) | **verworfen**: rund 25 falsche Sprünge je 10 Minuten (Deutsch); aus der Oberfläche entfernt |
| Zielwerte § 5.4 | mit synthetischer Stimme erfüllt; Bestätigung mit echter Stimme offen |
| Go/No-Go | **Go unter Vorbehalt** der Messung mit echter Stimme und Mikrofon |

## 2. Gerätesteckbrief

| | |
|---|---|
| Modell | HONOR FMB-P (MagicBook Pro 14) |
| Prozessor | Intel Core Ultra 9 285H, 16 Kerne/16 Threads (6 Leistungs-, 8 sparsame, 2 Stromspar-Kerne) |
| Arbeitsspeicher | 31,5 GB |
| System | Windows 11 Home, Build 26300 |
| Mikrofon | Mikrofonfeld (Intel Smart Sound, digitale Mikrofone); Freigabe für Desktop-Apps: erlaubt |
| Strom | Netzbetrieb (99 %), Energieschema „Ausbalanciert“ |
| Software | Python 3.13.17, Vosk 0.3.45, pywhispercpp 1.5.1, PySide6 6.12.0 |

Ein Headset wurde nicht geprüft.

## 3. Offline-Gate (H1)

| Prüfung | Ergebnis |
|---|---|
| Netzwächter (Audit-Hook) in allen Tests, dazu `pytest-socket` | 127 Tests bestanden, nur Loopback erlaubt |
| 10-Minuten-Szenario der echten Anwendung: 6 Importe, Wortverfolgung mit Audiodatei, gekoppeltes Fernsteuergerät (80 Befehle) | 1.850 Stichproben auf Betriebssystemebene, 9 Sockets, **alle Loopback**, 0 vom Wächter gesperrte Zugriffe |
| Gebautes Paket (`check_package.py`, mit und ohne sichtbare Fenster) | 3 Sockets, alle Loopback; Importe, Erkennung, Fernsteuerung bestanden |
| Statisch: Quelltext, Paketdateien, Modulliste des Programmarchivs | keine Funde |
| `/docs`, `/redoc`, `/openapi.json` der Fernsteuerung | 404 |

**Nicht geprüft:** Ein Lauf mit *gesperrtem* Netz (Firewall) – dafür hätten
Systemeinstellungen geändert werden müssen. Der Linux-Lauf in einem
netzlosen Namensraum ist als CI-Job vorbereitet, aber noch nie gelaufen. Eine
Freigabe im echten WLAN wurde nicht gestartet.

**Fund während der Prüfung:** FastAPI 0.165 zieht zwingend `opentelemetry-api`
nach. Die Fernsteuerung nutzt deshalb Starlette direkt.

## 4. Erkennung und Wortverfolgung

### Testkorpus

Vier deutsche und zwei englische Skripte (`testskripte/`), vorgelesen je
5,2 bis 6,5 Minuten, mit fest eingebauten Abweichungen: ausgelassene und
wiederholte Sätze, Einschübe, verschluckte und ersetzte Wörter, Zahlen,
Abkürzungen, Eigennamen. Je Wort ist der Sprechzeitpunkt bekannt.

### Messvorschrift

* **Latenz:** Ende des gesprochenen Worts bis zum Vorrücken des Cursors,
  einschließlich Rechenzeit und Rückstau. **Ohne** Puffer des Mikrofontreibers.
* **Falscher Sprung:** Cursor mehr als einen Satz vor der gesprochenen Stelle.
* **Stelle verloren:** länger als 3 s mehr als einen Satz daneben oder mehr als
  12 Wörter zurück.
* **CPU:** Rechenzeit je Audiosekunde, umgerechnet auf 4 Kerne; nur Erkennung
  und Verfolgung, **ohne** Oberfläche.
* Rohdaten: `messdaten/ergebnisse/` (nicht eingecheckt), neu erzeugbar mit
  `scripts/measure.py`.

### Gedrosselte Profile (E4)

„eco4“/„eco2“: Prozess auf 4 bzw. 2 sparsame Kerne (Nr. 2–5) beschränkt,
Windows-EcoQoS an. **Nicht gemessen:** Windows-Energiesparmodus und
Akkubetrieb.

Die Drosselung wirkt: Der Echtzeitfaktor von Vosk steigt von 0,10–0,13 auf
0,14–0,18.

### Verworfene Läufe

Offen benannt, weil es die Messung betraf:

* Die erste Messreihe lief versehentlich **doppelt**: Ein abgebrochenes Skript
  arbeitete im Hintergrund weiter. Alle Vosk-Werte und alle „small“-Werte
  stammen deshalb aus einer Wiederholung, die allein lief; die verunreinigten
  Werte sind verworfen. Die „base“-Werte unten stammen aus einem späteren,
  allein laufenden Durchgang.
* Zwei englische „small“-Läufe wurden vom **modernen Standby** unterbrochen
  (Ereignisprotokoll Kernel-Power 506/507) und sind verworfen. Für „small“
  Englisch liegt kein gültiger Wert vor.

### Spur A – Vosk small

| Profil | Sprache | Minuten | Latenz Median | Latenz 90 % | falsche Sprünge /10 min | verloren /10 min | Wörter nicht erreicht | CPU (4 Kerne) |
|---|---|---|---|---|---|---|---|---|
| normal | DE | 23,9 | 306 ms | 540 ms | 0 | 0 | 0,35 % | 2,4 % |
| eco4 | DE | 23,9 | 317 ms | 561 ms | 0 | 0 | 0,35 % | 3,4 % |
| eco2 | DE | 23,9 | 317 ms | 559 ms | 0 | 0 | 0,35 % | 3,3 % |
| normal | EN | 10,8 | 328 ms | 695 ms | 0 | 0 | 0 % | 3,1 % |
| eco4 | EN | 10,8 | 342 ms | 759 ms | 0 | 0 | 0 % | 4,2 % |
| eco2 | EN | 10,8 | 343 ms | 768 ms | 0 | 0 | 0 % | 4,1 % |

Modell laden: 0,2–1,9 s. Längster einzelner Verarbeitungsschritt: 0,6 s
(normal), 1,2 s (gedrosselt), jeweils beim ersten englischen Skript. RAM des
Messprozesses: rund 285 MB mit einem Modell, 504 MB, wenn deutsches und
englisches Modell geladen sind.

### Spur A mit Vosk-Grammatik (Vergleich)

| Sprache | Latenz Median | falsche Sprünge /10 min | verloren /10 min |
|---|---|---|---|
| DE | 99 ms | **24,7** | 2,9 |
| EN | 123 ms | 0 | 0 |

Die Grammatik zwingt Gesagtes auf Skriptwörter; Einschübe werden so zu
scheinbaren Treffern.

### Spur B – whisper.cpp

Die Teilmenge ist klein (90–120 s je Skript), das reicht für eine Absage, nicht
für eine Feinbewertung. Gemessen mit Commit-Schicht, Schritt 1 s, 6 Threads
(eco4: 4). Die Anbindung begrenzt die Encoder-Länge (`audio_ctx`) auf die
Pufferlänge; das ist im Einzelaufruf rund doppelt so schnell (base, 6 Threads:
0,47–0,51 s voll gegenüber 0,15–0,27 s begrenzt).

| Modell | Profil | Sprache | Echtzeitfaktor | Latenz Median | nicht erreicht | verloren /10 min | RAM |
|---|---|---|---|---|---|---|---|
| base | normal | DE | 0,62–0,83 | 850 ms | 32 % | 12,5 | 530 MB |
| base | normal | EN | 0,37 | 734 ms | 1,7 % | 0 | |
| base | eco4 | DE | 1,20 | 1,3 s | 72 % | 15 | 335 MB |
| small (1 Skript, 2 Läufe) | normal | DE | 0,77–1,36 | 1,2–1,5 s | 34–64 % | 6,7 | 1,35 GB |

Für Deutsch reicht keine Variante: zu viele Wörter werden nicht erreicht und
die Stelle geht weit öfter verloren als erlaubt. „small“ sprengt zudem das
Speicherziel. Die Streuung zwischen den beiden „small“-Läufen ist groß. Eine
NPU/iGPU-Nutzung liegt außerhalb des Umfangs (H3).

### Verfolgung ohne Erkennung: Wie viel Erkennungsfehler verträgt sie?

Simulierte Wortfolge mit zufälligen Fehlern (`measure.py text`):

| Fehlerrate | verloren /10 min DE | verloren /10 min EN | falsche Sprünge |
|---|---|---|---|
| 0 % | 0 | 0 | 0 |
| 15 % | 0,64 | 1,05 | 0 |
| 30 % | 3,84 | 4,21 | 0 |

Das ist der wichtigste Vorbehalt: Das Modellblatt nennt für das kleine deutsche
Modell Wortfehlerraten von 13,75 % (Nachrichten) bis 30,67 % (Podcast). Bei
freiem, nahem Vorlesen sollte es im unteren Bereich liegen; im oberen Bereich
wäre das Ziel „≤ 1 verlorene Stelle je 10 Minuten“ **verfehlt**.

### Zielwerte § 5.4

| Messgröße | Ziel | gemessen (Spur A, schlechtestes Profil) | Stand |
|---|---|---|---|
| Latenz Median | ≤ 700 ms | 317 ms DE / 343 ms EN | erfüllt (synthetisch) |
| falsche Sprünge > 1 Satz | ≤ 1 / 10 min | 0 | erfüllt (synthetisch) |
| Stelle verloren | ≤ 1 / 10 min | 0 | erfüllt (synthetisch) |
| CPU gesamt | ≤ 35 % auf 4 Kernen | 4,2 % ohne Oberfläche | Oberfläche nicht gemessen |
| RAM | ≤ 800 MB | 502 MB gebautes Programm mit Fenstern und Modell | erfüllt |

Die sparsamen Kerne eines Core Ultra 9 sind schneller als viele Kerne älterer
Business-Laptops. Der große Abstand zum CPU-Ziel lässt Reserve, ersetzt aber
keine Messung auf schwächerer Hardware.

Die Zielwerte bleiben unverändert.

## 5. Ausblenden aus Bildschirmaufnahmen (c)

| Aufnahmeweg | Ergebnis |
|---|---|
| GDI (`BitBlt` mit `CAPTUREBLT`), eigenes Testfenster | ohne Ausblendung sichtbar, mit Ausblendung **nicht** in der Aufnahme, danach wieder sichtbar |
| Gebautes Programm, schwebendes Fenster und Overlay | Windows meldet „bestätigt“ |
| Microsoft Teams | **offen** |
| Zoom | **offen** |
| OBS (Fenster- und Bildschirmaufnahme) | **offen** |
| Snipping Tool (Bild und Video) | **offen** |

## 6. Formattreue (d, f)

Der Testkorpus wird bei jedem Testlauf neu erzeugt (`tests/corpus.py`).

### DOCX

| Merkmal | Verhalten | eigener Testfall |
|---|---|---|
| Überschriften, Fett, Kursiv, Unterstreichen, Textfarbe, Hervorhebung | übernommen | ja |
| Listen | als „•“; Nummern gehen verloren (Hinweis) | ja |
| Tabellen | Zelle für Zelle als Absätze (Hinweis) | ja |
| Änderungsverfolgung | Eingefügtes bleibt, Gelöschtes entfällt (Hinweis) | ja |
| externe Verknüpfungen, Makros | nie geöffnet/ausgeführt (Hinweis) | ja |
| Textfelder, Fuß- und Endnoten, Kommentare, Bilder, Objekte, Kopf-/Fußzeilen | **nicht übernommen**, Hinweis | **nein** |

Mit synthetischen Dokumenten aus `python-docx` geprüft. Echte Dateien aus Word
und Google Docs sollten ergänzt werden.

### PPTX

| Fall | Verhalten | Testfall |
|---|---|---|
| Notizen vorhanden, mit Formatierung | übernommen | ja |
| keine Notizfolie | Folie als „keine Notizen“ markiert, **keine Notizfolie erzeugt** | ja |
| leere Notizen, gelöschter Notizplatzhalter | „keine Notizen“ | ja |
| ausgeblendete Folie | wahlweise übersprungen oder markiert | ja |
| Quelldatei | bleibt unverändert | ja |

### Weitere Fälle

Leere Datei, UTF-8/UTF-16/Windows-1252 samt manueller Vorgabe, 20.000-Wörter-
Absatz, alle Cue-Schreibweisen, ZIP-Bombe, Pfad-Ausbruch, zu viele
Archiveinträge, XML-Entitäten, verschlüsseltes Office/PDF, Bild-PDF,
SRT/VTT mit Zeitcodes und `NOTE`, Zeitüberschreitung und Absturz des
Hilfsprozesses, 480 zufällig beschädigte Dateien.

## 7. Paketgröße (e, § 9b)

| Variante | installiert | gepackt (ZIP) |
|---|---|---|
| Basis: Deutsch, verschlankt | **268,7 MB** | **108,4 MB** |
| Deutsch, ohne Qt-Verschlankung | 347,4 MB | 139,1 MB |
| Deutsch + Englisch, verschlankt | 339,6 MB | 149,6 MB |

| Bestandteil (Basis) | installiert |
|---|---|
| Sprachmodell Deutsch | 95,8 MB |
| Qt/PySide6 | 75,7 MB |
| Vosk-Bibliothek | 54,0 MB (davon `libstdc++` mit Debugsymbolen 26,6 MB) |
| Python und übrige Pakete | 33,3 MB |
| lxml, Pillow | 9,6 MB |
| Lizenzen | 0,2 MB |

Die beiden Vergleichsvarianten wurden kurz vor den letzten kleinen
Oberflächenänderungen gebaut.

**Entscheidungen nach der Regel aus § 9b:** Englisch kommt als Zusatzpaket
(+71 MB installiert, +41 MB gepackt). Whisper bleibt draußen (kein gemessener
Nutzen). Zielwert für § 5.4: **Basisinstaller ≤ 120 MB gepackt, ≤ 300 MB
installiert.**

**Offen:** `libstdc++` ohne Debugsymbole (geschätzt 20 MB weniger, verändert
eine fremde Datei, daher erst prüfen); Gegenprobe mit Nuitka; Virenscanner-
Verhalten.

**Funde beim Paketbau, behoben und jetzt automatisch geprüft:** PyInstaller
hatte DLLs aus dem Suchpfad eingesammelt (HONOR PCManager, OpenSSL aus Git),
außerdem lagen die Qt-Bildschirmtastatur (nur GPL/kommerziell), ein
Qt-Download-Modul und die ASIO-Fassung von PortAudio im Paket.

## 8. Lizenzen (e2)

`scripts/license_report.py` erzeugt `THIRD_PARTY_NOTICES.txt` und eine
CycloneDX-SBOM und bricht bei unbekannter, AGPL-, GPL- (ohne Ausnahme) oder
nichtkommerzieller Lizenz ab. Stand heute: bestanden. Verwendet werden MIT,
BSD, Apache-2.0, PSF, LGPL-3.0 (Qt) sowie GPL mit Ausnahme für die
GCC-Laufzeit und den PyInstaller-Startlader.

**Offen:** Qts eigene SPDX-SBOM liegt dem PySide6-Paket nicht bei; Abgleich mit
der Qt-Lizenz-FAQ (§ 9a); Lizenz der in `libvosk` eingebundenen
Rechenbibliotheken im Einzelnen.
