# Suchprotokoll A – lokale Echtzeit-ASR und Skript-Abgleich

Stand: 2026-11-25T16:49:00+01:00

| Datum | Anfrage/Abruf | Trefferzahl | Übernommene Quellen |
|---|---|---:|---|
| 2026-11-25 | GitHub API `f/textream` Baum, danach README | 2 | QA01; Quellpfade für QA18 identifiziert |
| 2026-11-25 | Textream-Rohdateien: `SpeechRecognizer.swift`, `DictationManager.swift`, `MarqueeTextView.swift` | 3 | QA18 (SpeechRecognizer); andere zwei nur Kontext, nicht als Kernquelle übernommen |
| 2026-11-25 | Vosk offizielle Start-/Python-/Modelldokumentation | 4 | QA02, QA03, QA12, QA13 |
| 2026-11-25 | whisper.cpp, faster-whisper, WhisperStreaming, WhisperLive | 4 | QA04–QA07 |
| 2026-11-25 | Moonshine, Silero VAD, py-webrtcvad, sounddevice | 4 | QA08–QA11 |
| 2026-11-25 | sherpa-onnx Doku, Repository, Releases | 5 (2 Ziel-URLs 404) | QA14–QA16; 404-URLs nicht verwendet |
| 2026-11-25 | RapidFuzz; QPrompt; Phonetik-Projekt | 5 (QPrompt/Phonetik 404) | QA17; 404-URLs nicht verwendet |
| 2026-11-25 | NVIDIA NeMo/Parakeet/Canary via Repository und Model Card | 4 | Kein belastbarer Beleg in dieser Teilrecherche übernommen: Ergebnisarchiv unvollständig bzw. Modellkarte nicht als deutsche, CPU-taugliche lokale Streaming-Option nachgewiesen. Lücke dokumentiert. |

Abrufregel eingehalten: zunächst `web_extract`; die lineare Quellcode-Lokalisierung für QA18 wurde anschließend per `curl -sL` mit Browser-User-Agent vorgenommen. Keine Quelle wurde nach drei Versuchen wiederholt.