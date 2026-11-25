# C – Suchprotokoll

| Zeit (ISO 8601) | Abruf/Suche | Ergebnis | Übernommen |
|---|---|---|---|
| 2026-11-25T16:46:25+01:00 | `web_search`: Textream README / PPTX notes | GitHub-README und Quellcode-Kandidaten | QC01 (README) |
| 2026-11-25T16:46:25+01:00 | `web_search`: QPrompt file formats | offizielle CodiMD-Handbuchseite, GitHub-Issue | QC02 (Handbuch); Issue als möglicher Grenzbeleg vorgemerkt |
| 2026-11-25T16:46:25+01:00 | `web_search`: Imaginary Teleprompter formats | offizielle PDF-Dokumentation gefunden | noch abzurufen |
| 2026-11-25T16:46:25+01:00 | `web_search`: PromptSmart imports | Support-/Handbuchkandidaten | noch gezielt abzurufen |
| 2026-11-25T16:46:25+01:00 | `web_search`: Teleprompter Pro formats | offizielle Import- und Formatierungsdokumentation | QC03, QC04 |
| 2026-11-25T16:46:25+01:00 | `web_search`: Autocue QStart imports | Handbuchkopie und Fachpresse | QC05 (sekundäre Handbuchkopie) |
| 2026-11-25T16:46:25+01:00 | `web_search`: Python Parser PyPI | PyPI-Kandidaten | noch gezielt per PyPI-JSON abrufen |
| 2026-11-25T16:46:25+01:00 | `web_search`: ECMA-376 / WebVTT / Fountain / XML Sicherheit | Norm-/Spezifikationskandidaten | noch gezielt abzurufen |

| 2026-11-25T16:49:15+01:00 | PyPI-JSON-Abfrage via `urllib`: 14 Parser-/Hilfspakete | Version, Uploaddatum, Paketbeschreibung; wo vorhanden Lizenzfeld | QC11–QC24 |
| 2026-11-25T16:49:15+01:00 | Roh-LICENSE in offiziellen GitHub-Repositories | odfdo Apache-2.0, pypdf BSD-3-Clause, pdfminer.six MIT, striprtf BSD-3-Clause | QC25–QC28 |
| 2026-11-25T16:49:15+01:00 | `web_extract`: QPrompt Issue #290 | konkrete beobachtete Formatierungsverluste und Maintainer-Einordnung | QC29 |
| 2026-11-25T16:49:15+01:00 | PyPI-JSON-Abfrage via `urllib`: PDF-/Encoding-/Fountain-Ergänzungen | Version, Uploaddatum, Paketbeschreibung und soweit deklarierte Lizenz | QC30–QC33 |
| 2026-11-25T16:54:16+01:00 | PDF-Fallback: `curl -sL` mit Browser-User-Agent + `pdftotext -layout` für Imaginary und PromptSmart | semantischer Text statt Roh-PDF; Formataussagen aus offiziellen Handbüchern | QC34, QC35 |
| 2026-11-25T16:49:15+01:00 | `web_extract`: Imaginary-Teleprompter-/PromptSmart-PDFs, BIGVU-Support, python-pptx-Doku | beide PDFs nur Binär-/Rohdaten; BIGVU technisch blockiert; python-pptx-Doku-URL 404 | PDF-Ergebnis durch QC34/QC35 ersetzt; BIGVU/Python-PPTX als Lücken |

## Verworfen bzw. nicht als Primärbeleg genutzt

- Suchtreffer-Snippets: nicht als Beleg verwendet, solange der Seiteninhalt nicht abgerufen wurde.
