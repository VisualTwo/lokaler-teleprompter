# Befunde A – lokale Echtzeit-Spracherkennung und Skript-Abgleich

Stand: 2026-11-25. Quellen-ID referenziert die lokalen Snapshots unter `00-quellen/belege/`.

## 1. Textream: tatsächliches Word Tracking

Textream setzt `SFSpeechRecognizer` mit der eingestellten Locale ein und fordert Teilergebnisse an (`shouldReportPartialResults = true`) [QA18]. Es ist daher kein Forced Alignment auf Wortzeitstempeln, sondern ein fortlaufender Textabgleich gegen jeweils die beste Teiltranskription.

* Der Quelltext faltet das Skript auf durch Leerzeichen getrennte Wörter zusammen, behält jedoch einen Zeichen-Cursor (`matchStartOffset`/`recognizedCharCount`). `matchCharacters` führt Zeichen- und Wortabgleich aus, nimmt das größere Ergebnis und erhöht den Fortschritt nur; Rücksprünge aus später korrigierten ASR-Teilergebnissen sind ausgeschlossen (Datei `Textream/Textream/SpeechRecognizer.swift`, Zeilen 391–407) [QA18].
* Zeichenabgleich: Normalisierung in Kleinbuchstaben, Behalten nur von Buchstaben/Ziffern/Leerraum; Interpunktion wird beim Vergleich übersprungen. Bei Fehlern sieht der Code bis zu drei Zeichen im Erkannten und bis zu drei Zeichen im Skript voraus und überspringt sie; sonst ersetzt er Zeichen paarweise (Zeilen 409–476, 603–606) [QA18].
* Wortabgleich: Bracket-Anmerkungen und emoji-/nichtalphanumerische Wörter werden automatisch übersprungen. Bei Nichttreffer werden bis zu drei erkannte Wörter als Halluzination oder bis zu drei Skriptwörter als ASR-Auslassung überbrückt (Zeilen 485–566) [QA18]. Das erklärt den Umgang mit Versprechern/Überspringen: Es gibt kein spezielles Disfluency-Modell, nur beschränktes Resynchronisieren.
* Fuzzy-Worttreffer akzeptieren Gleichheit, Präfix, Teilstring, ≥60 % gemeinsamen Präfix des kürzeren Wortes oder Levenshtein-Distanzen 1 (kurz), 2 (bis acht Zeichen) bzw. ein Drittel (länger) (Zeilen 569–600) [QA18]. Das kann bei Wiederholungen/ähnlichen Funktionswörtern zu falschem Vorwärtssprung führen; der Code enthält keinen globalen Fensterscore, keine Konfidenzschwelle und keine Rückwärtskorrektur. [eigene Einordnung]
* Bei Gerätewechsel/ungültigem Audioformat wird die Engine mit verzögertem Retry neu gestartet (Zeilen 292–313, 371–389) [QA18]. Der README beansprucht lokal/offline, nennt aber zugleich einen GitHub-Release-Updatecheck beim Start – für die harte Offline-Anforderung darf dieser nicht übernommen werden [QA01].

## 2. Lokale Streaming-ASR-Engines

**Vosk (Kaldi):** echte Streaming-API mit `PartialResult()` und finalem `Result()`; Python-Binding und Wort-/Phrasenliste sind belegt [QA02] [QA03] [QA12]. Deutsch und Englisch sind als Modelle verfügbar. Besonders klar ist die Lizenzlage für ausgewählte Modelle: small-de-0.15 (45 MB, Apache-2.0) und de-0.21 (1,9 GB, Apache-2.0), englisch small-en-us-0.15 (40 MB, Apache-2.0) [QA13]. Die offizielle Seite nennt kleine Modelle für Desktop und etwa 300 MB Laufzeit-RAM [QA13]. Deutsch-WER ist veröffentlicht, aber korpusabhängig: small-de 13,75 (Tuda-de) bzw. 30,67 (Podcast); de-0.21 9,83 bzw. 24,00 [QA13]. Laufzeitnetzwerk wird nicht für die lokale `Model`/`KaldiRecognizer`-Nutzung beschrieben; die separate Autodownload-API existiert jedoch, daher Laufzeit strikt auf lokale Modellpfade beschränken [QA21].

**Whisper über whisper.cpp:** MIT-Code, CPU-only und Windows/macOS/Linux werden explizit unterstützt [QA04]. Die mehrsprachigen Modelle (Namen ohne `.en`) decken Deutsch und Englisch ab; OpenAI setzt Code **und Gewichte** unter MIT [QA19]. whisper.cpp-Größen: tiny 75 MiB, base 142 MiB, small 466 MiB, medium 1,5 GiB; large-v3-turbo-q5_0 547 MiB [QA20]. Whisper selbst arbeitet dateibasiert in gleitenden 30-Sekunden-Fenstern, also nicht nativ mit stabilen Streaming-Teilergebnissen [QA19]. Für Live-Betrieb muss ein online-layer Wiederholungsdekodierung/Commit-Policy implementieren. Das Downloadskript lädt Modelle aktiv; der Produktstart darf nur vorinstallierte lokale Dateien annehmen [QA04] [QA20].

**faster-whisper / WhisperStreaming / WhisperLive:** faster-whisper ist MIT, Python-basiert und kann CPU-int8 ausführen; lädt bei Modellnamen allerdings automatisch vom Hugging-Face-Hub, lokale Verzeichnisse sind dokumentiert [QA05]. Der Herstellerbenchmark auf einem i7-12700K (8 Threads, englisches 13-Minuten-Audio) zeigt für small/int8 1:42 min und 1.477 MB; das ist kein deutschsprachiger Live-Latenzbeleg [QA05]. WhisperStreaming macht Whisper durch LocalAgreement aus aufeinanderfolgenden Wiederholungen streamingfähig; berichtet 3,3 s Latenz, nennt sich aber 2025 selbst überholt und verweist auf SimulStreaming [QA06]. Sein Modellcache kann downloaden und die optionale Segmentierung kann ein Modell beim Erstgebrauch laden – nur `--offline`, lokales Modell und Segmentmodus ohne Zusatzmodell erfüllen die harte Regel [QA06]. WhisperLive ist MIT und bietet nahe Live-Transkription, Wortzeitstempel und Custom Vocabulary/Hotwords; CPU-Lauf ist möglich, aber sein Server-Stack ist für den ersten schlanken Prototyp mehr als nötig [QA07].

**sherpa-onnx:** Apache-2.0-Code, Python API sowie Windows/macOS/Linux; ASR ist laut Projekt streaming und non-streaming und benötigt während Erkennung kein Internet [QA14] [QA15]. Es gibt Streaming-Zipformer und auch Streaming-Paraformer-Beispiele im Release [QA14] [QA16]. Hotwords/Contextual Biasing sind in der Doku-Navigation und Release-Historie (u. a. `EncodeHotwords`) sichtbar, aber eine belastbare, konkrete API-Syntax wurde bei den zwei Zielseiten nicht abgerufen (404): als Prototyp-Hypothese behandeln, nicht einplanen [QA14] [QA16]. **Lücke:** In dieser Runde kein eindeutig lizenzierter deutscher *Streaming*-Zipformer-/Paraformer-Modellartefakt samt Größe/WER verifiziert; Modelllizenz ist unabhängig vom Code zu prüfen.

**Moonshine Voice:** behauptet On-device ohne Account/API-Key, optimiert für Live-Streaming, Python sowie Windows/macOS/Linux; Deutsch und Englisch stehen in der STT-Sprachliste [QA08]. Code und Standardmodelle sind laut README MIT; legacy nicht-streaming Modelle in Nicht-Englisch sind ausgenommen und stehen unter einer nichtkommerziellen Community License [QA08]. Das ist bei deutschem Modell zwingend artefaktscharf zu prüfen. Die veröffentlichte Untergrenze „tiny 1 MB“ belegt nicht die Größe oder Güte eines deutschen Modells. Aktueller Release v0.1.6 ist vom 2026-11-06 [QA22].

**NVIDIA Parakeet/Canary über ONNX:** sherpa-onnx nennt NeMo/Parakeet/Canary im Projekt-/Releasekontext und führt buffered Streaming für NeMo Parakeet Unified auf [QA14] [QA16]. **Lücke:** In dieser Recherche wurde keine belastbare Primärquelle für ein deutsches Modell, dessen Modelllizenz, Größe, CPU-Realzeitfähigkeit und lokale ONNX-Paketierung gesichert. Deshalb nicht als primäre Kandidatur werten.

**Apple on-device nur zum Vergleich:** Textream nutzt Apples `SFSpeechRecognizer`, nicht eine Python-/plattformübergreifende Engine [QA18]. Obwohl Textream „on-device/offline“ behauptet, ist dieser Stack für die Zielplattformen nicht geeignet und dessen Netz-/Datenschutzsemantik darf nicht auf die neue Anwendung übertragen werden [QA01].

## 3. Wörterbuch- und Vokabularsteuerung

Vosk hat den klarsten belegten Weg: Beim Konstruktor kann eine JSON-Liste möglicher Wörter/Phrasen inklusive `[unk]` übergeben und per `SetGrammar` während eines Streams ersetzt werden [QA12]. Kleine Modelle erlauben typischerweise dynamische Vokabularänderung, große Modelle laut Modellseite nicht [QA13]. Für einen Teleprompter ist ein lokales Fenster (z. B. Cursor ± wenige Sätze) statt des Gesamtskripts zu testen; die Quelle belegt die API, nicht die optimale Fenstergröße. [eigene Einordnung]

WhisperStreaming verwendet einen `init prompt` im Online-Verfahren [QA06]. Das ist Prompting/Biasing, keine harte Grammatik; die Quelle belegt weder Skriptvokabular noch eine Restriktion auf erlaubte Wörter. faster-whisper lädt bei Namensmodell automatisch, daher Modellpfad und Tokenizerdateien vollständig bündeln [QA05]. WhisperLive nennt Custom Vocabulary/Hotwords [QA07], aber die Stärke und CPU-Auswirkung sind hier nicht verifiziert. sherpa-onnx führt Hotwords/Contextual Biasing und die EncodeHotwords-Releaseänderung, jedoch fehlt die erfolgreich abgerufene API-Seite [QA14] [QA16].

## 4. Abgleichalgorithmus für Python

RapidFuzz ist MIT, bietet Levenshtein-, Hamming- und Jaro-Winkler-Metriken und läuft per Wheels auf macOS, Linux x86_64 und Windows [QA17]. Es normalisiert seit Version 3 nicht implizit; die App muss deterministisch selbst normalisieren [QA17].

[eigene Einordnung] Empfehlenswerter konservativer Algorithmus, abgeleitet aus Textreams Cursoridee [QA18] und RapidFuzz-Fähigkeiten [QA17]:
1. Skript in Tokens mit originalen Zeichenoffsets und einer Vergleichsform tokenisieren. Vergleichsform: Unicode-NFKC, kleinschreiben, Satzzeichen entfernen; deutsche Zahl-/Abkürzungsnormalisierung als getrennte, testbare Regel. Keine stillschweigende Phonetik aktivieren.
2. Je finalem oder zweimal bestätigtem Teilergebnis nur in einem Cursorfenster suchen (z. B. 10 Wörter zurück, 40 vor). Kandidaten per Reihenfolge-sensitive Levenshtein-/token ratio bewerten; token-set ratio nicht als Hauptscore, weil sie Reihenfolge/Mehrfachwörter zu stark ignoriert [QA17].
3. Fortschritt nur bei Mindestscore **und** mindestens zwei konsistenten Folgetokens committen; für Einworttreffer strengere Schwelle. Bei Scores unter Schwelle nicht springen, sondern weiter zuhören.
4. Auslassungen und ASR-Zusätze als beschränkte Insert/Delete-Operationen behandeln; das entspricht Textreams bis-drei-Resynchronisierung, vermeidet aber dessen ungebremste Vorwärtssprünge [QA18].
5. Phonetische Schlüssel (Kölner Phonetik/Double Metaphone) nur als sekundäres Kandidatenmerkmal im DE-A/B-Test. In dieser Runde liegt kein tragfähiger Primärbeleg für eine geeignete Python-Implementierung/Qualität vor.

Für Needleman–Wunsch, `difflib`, Kölner Phonetik sowie dokumentierte Voice-Tracking-Ansätze von QPrompt/Promptr wurde in dieser Runde **kein** übernommener Beleg gefunden; die abgefragten QPrompt-/Phonetik-URLs waren 404 [siehe Suchprotokoll]. Das ist eine Recherchelücke, kein Negativnachweis.

## 5. Audioerfassung und lokale VAD

`python-sounddevice` bindet PortAudio, ist MIT und für Linux/macOS/Windows verfügbar; dokumentiert Callback-/RawInput-Streams, Geräteabfrage sowie Over-/Underflow-Flags [QA11]. Für ASR sollte die App Eingabe deterministisch nach 16 kHz Mono PCM resamplen, weil WebRTC-VAD 16-bit mono PCM und 8/16/32/48 kHz erwartet [QA10]. Die im Prompt angesprochene konkrete Bluetooth-HFP-/PortAudio-Fehlerlage wurde **nicht** mit einer belastbaren Issue-/Dokumentationsquelle bestätigt. Textreams generischer Neustart bei Audio-Konfigurationswechsel ist kein Nachweis eines Bluetooth-Fixes [QA18].

Silero VAD ist MIT, als ONNX-CPU-Variante erhältlich, unterstützt 8/16 kHz und nennt <1 ms für ≥30-ms-Chunk auf einem CPU-Thread sowie ca. 2 MB JIT-Modell; das sind Herstellerangaben und müssen gemessen werden [QA09]. Die Quelle sagt außerdem ausdrücklich „no telemetry … no registration“ [QA09]. py-webrtcvad stellt die WebRTC-VAD für Python bereit, hat Modus 0–3 und feste 10/20/30-ms-Frames [QA10]; die genaue Upstream-/Wrapper-Lizenz ist vor Paketierung aus der LICENSE-Datei zu prüfen, weil die abgerufene README hier nur „Added WebRTC license“ nennt [QA10].

## Vergleichstabelle Engines

| Engine | Lizenz Code / Modell | echtes Streaming / DE-Modell + Größe | belegte WER/Latenz | Netzwerkverhalten / Offline-Schalter | Plattformen / letzter belegter Release |
|---|---|---|---|---|---|
| Vosk | Code: in dieser Runde nicht separat Lizenzdatei geprüft; ausgewählte DE/EN-Modelle Apache-2.0 [QA13] | Ja, PartialResult; DE small 45 MB, DE groß 1,9 GB [QA12] [QA13] | DE-WER korpusabhängig: 13,75/30,67 (small), 9,83/24,00 (groß); keine Latenz [QA13] | lokale API offline; Autodownload-API existiert → nur lokale Pfade [QA02] [QA21] | Bindings u. a. Python [QA03]; v0.3.50, 2026-04-22 [QA21] |
| whisper.cpp + Whisper | MIT / MIT [QA04] [QA19] | Kein nativer Stream; Online-Schicht nötig. Multilingual (also DE), base 142 MiB, small 466 MiB [QA19] [QA20] | keine DE-CPU-Latenz | Skript kann herunterladen → Modell vorinstallieren [QA04] [QA20] | Windows, macOS, Linux; Release nicht in dieser Runde geprüft [QA04] |
| faster-whisper | MIT / Whisper-Gewichte MIT [QA05] [QA19] | Batch-/Segmentgenerator, kein bestätigter stabiler Streaming-Commit. DE via mehrsprachigem Whisper, Größe abhängig von Modell [QA19] | Hersteller: small/int8, i7-12700K: 13 min in 1:42 [QA05] | Modellname lädt Hugging Face automatisch; lokales Verzeichnis nutzen [QA05] | Python; Release nicht in dieser Runde geprüft [QA05] |
| WhisperStreaming | MIT / Backendabhängig [QA06] [QA19] | Ja, LocalAgreement; DE via Whisper multilingual | 3,3 s (Projekt/Paper, nicht Zielhardware) [QA06] | `--offline`, aber Cache-/Segmenter-Downloadrisiko [QA06] | Python; Projekt nennt sich überholt [QA06] |
| sherpa-onnx | Apache-2.0 / pro Modell ungeklärt [QA14] [QA15] | Ja (Zipformer; Paraformer-Beispiel); DE-Modell+Größe nicht verifiziert | keine DE-WER/Latenz | laut Doku kein Internet bei ASR [QA14] | Windows/macOS/Linux, Python; v2.0.3, 2026-11-22 [QA15] [QA16] |
| Moonshine | MIT / standardmäßig MIT, DE-legacy Ausnahme prüfen [QA08] | Ja laut Projekt; DE genannt, Größe nicht verifiziert | keine DE-WER/Latenz | on-device, keine Accounts/API keys [QA08] | Python, Windows/macOS/Linux; v0.1.6, 2026-11-06 [QA08] [QA22] |
| NeMo Parakeet/Canary ONNX | nicht verifiziert / nicht verifiziert | Streaming-Kontext erwähnt, DE/Größe nicht verifiziert [QA16] | keine | keine belastbare Aussage | sherpa-onnx-Kontext; nicht als Kandidat freigeben [QA16] |

## Empfehlung

[eigene Einordnung] **Primär für einen ersten CPU-only-Prototyp: Vosk small-de-0.15 + small-en-us-0.15 mit einem cursor- und fensterbasierten Abgleich; optional Vosk-Grammatik nur aus einem begrenzten Skriptfenster.** Dies ist die am besten belegte Kombination aus echten Teilergebnissen, Python, kleinem DE/EN-Modell, klaren Modelllizenzen und harter lokaler Wortlistensteuerung [QA03] [QA12] [QA13]. Die erwartbare DE-Podcast-WER des kleinen Modells ist aber hoch; daher ist dies eine Latenz-/UX-Baseline, nicht automatisch die Qualitätsentscheidung.

[eigene Einordnung] **Fallback/Qualitätskandidat: whisper.cpp mit vorinstalliertem mehrsprachigem Whisper-small (466 MiB) und einer lokalen Streaming-Commit-Schicht nach dem LocalAgreement-Prinzip.** Die Lizenz-/Plattform-/CPU-Lage ist klar [QA04] [QA19] [QA20]; gegenüber Vosk fehlen aber harte Wortlistensteuerung und ein für Zielhardware belegter Streaming-Latenznachweis. Wenn Python-Integration wichtiger als kleiner Footprint ist, stellt faster-whisper mit explizitem lokalem Modellpfad eine Alternativimplementierung dar [QA05].

Moonshine und sherpa-onnx sind besonders interessante zweite Prototyp-Spuren, aber erst nach Verifikation eines deutschen Modellartefakts (Lizenz, Hash, Größe, Offlinepaket) [QA08] [QA14]. NVIDIA-Modelle jetzt nicht priorisieren.

## Lücken/offene Messfragen

1. Repräsentativer DE- und EN-Skriptsatz: WER **und** Tracker-Fortschrittsfehler (falscher Vorwärtssprung, verlorene Stelle, Zeit bis stabiler Commit) pro Engine; veröffentlichte ASR-WER genügt nicht [QA13].
2. E2E-Latenz ab Mikrofonsample bis Cursorcommit, Interim-Text-Frequenz, CPU-Auslastung/RAM/Temperatur auf mindestens einem typischen Business-Laptop je Windows/macOS/Linux messen.
3. Vosk-Grammatikfenstergrößen und `[unk]` gegen freie Erkennung vergleichen: Anteil korrekter Eigennamen versus Fehlbindung an falsche Skriptstelle [QA12].
4. Whisper-small vs. base und Wiederholungsfenster/LocalAgreement-Parameter auf Deutsch messen; die 3,3-s-Angabe ist nicht direkt übertragbar [QA06].
5. Offline-Integritätstest: Anwendung mit Netzwerkblock starten; beweisen, dass keine Modell-/Tokenizer-/Segmenter-/Update-Anfrage erfolgt. Das ist besonders für faster-whisper, WhisperStreaming, Vosk-Autodownload und Textream-artige Updatechecker nötig [QA01] [QA05] [QA06] [QA21].
6. Bluetooth-HFP/USB/integriertes Mikrofon: 16-kHz-Resampling, Gerätewechsel und Reconnect pro Ziel-OS testen. Eine bekannte PortAudio-HFP-Ursache ist in dieser Runde unbelegt [QA11] [QA18].
7. Deutsches Moonshine- und sherpa-onnx-Modell: konkrete Modellkarte/Lizenz, Größe, Download-/Paketweg und CPU-RTF vor Einsatz nachrecherchieren [QA08] [QA14].
8. Lizenz-/Wartungsabnahme vor Implementierung: Vosk-Code-Lizenz, py-webrtcvad/zugrundeliegende WebRTC-Lizenz sowie jede tatsächlich gebündelte Modellgewicht-Lizenz separat aus den Lizenzdateien auditieren [QA10] [QA13].
