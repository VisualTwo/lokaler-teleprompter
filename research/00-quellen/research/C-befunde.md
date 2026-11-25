# C – Realistische Skriptformate, Einsatzszenarien und Referenzprojekte

**Stand der Recherche:** 2026-11-25. Alle belegten Tatsachen tragen Quell-IDs. Empfehlungen sind ausdrücklich als **[eigene Einordnung]** markiert.

## 1. Referenz-Tools: tatsächlich dokumentierte Formate

| Referenz-Tool | Dokumentierter Import / Dateiumgang | Erhalt / Grenzen | Einordnung für lokale Anwendung |
|---|---|---|---|
| Textream | `.pptx`: extrahiert Presenter Notes seitenweise; Keynote und Google Slides sollen vorher nach PowerPoint exportiert werden. Speichert Skripte als `.textream`. [QC01] | Klammer-Regieanweisungen haben eine eigene `cueColor`. [QC01] | Relevanter Maßstab für M365-Präsentationen: **PPTX-Notizen direkt**, Keynote/Google Slides über einen lokalen PPTX-Export. |
| QPrompt | Editierbar: HTML und TXT. Lesend: MD, ODT, ABW, DOCX/DOC, Pages, RTF. [QC02] | Nicht-HTML/TXT ist read-only; für ODT/DOC(X)/Pages/RTF verlangt QPrompt LibreOffice und kann sie nur öffnen, wenn LibreOffice nicht belegt ist. [QC02] Importverluste bei Rändern, Standardschrift, rechtsbündigem Text und Absatzabständen sind in einem Projekt-Issue dokumentiert. [QC29] | Breite Office-Kompatibilität kann externe Desktop-Office-Abhängigkeit erzeugen; widerspricht dem Ziel, dass eine externe Installation keine Pflicht sein darf. |
| Teleprompter Pro | DOCX (nur iPhone/iPad), TXT, RTF, PDF. Google Docs soll in kompatibles Format exportiert werden. [QC03] | PDF benötigt wirklich extrahierbaren Text; RTF kann Farben u. a. Rich-Text-Formatierung erhalten. [QC03][QC04] | DOCX/TXT/RTF/PDF sind ein klar belegter Praxis-Kern. |
| Imaginary Teleprompter (Dokumentation 2.3.x) | Nur von Imaginary exportiertes „Teleprompter HTML“; andere Formate sollten künftig folgen. [QC34] | Fremdes HTML kann fehlschlagen; nicht unterstützte Dateien werden nicht geöffnet. [QC34] | Ein Gegenbeispiel zur Annahme, jeder Teleprompter brauche Office-Import: eigenes HTML kann den ganzen Austauschpfad sein. |
| PromptSmart iCast | Word, RTF, „scanned PDF“ sowie DOC/TXT über Dateiauswahl oder Drag-and-drop. [QC35] | Die Doku weist auf Überschreiben von Schrift-/Farb-/Hintergrundprofilen durch Web/PC-Profile hin. [QC35] | Belegt den Praxisbedarf für Word/RTF/TXT/PDF, aber für diese iCast-Variante, nicht pauschal für alle aktuellen PromptSmart-Produkte. |
| Autocue QStart | DOC, RTF, TXT. [QC05] | Das Handbuch ist nur über eine Dritt-Kopie zugänglich; aktueller Status offen. [QC05] | Ältere professionelle Praxis bestätigt DOC/RTF/TXT, ist aber kein Grund, binäre Altformate im MVP zu bauen. |

**Zwischenbefund:** Die Schnittmenge etablierter Tools ist TXT/RTF/Word-artiger Import; aktuelle Anwendungen ergänzen PDF, Markdown/ODT und PPTX-Notizen. [QC01][QC02][QC03][QC05]

## 2. Szenarien und Quelldokumente

- **Präsentation oder Online-Meeting:** PPTX-Notizen sind unmittelbar belegt; bei Keynote/Google Slides empfiehlt Textream einen Export nach PowerPoint. [QC01]
- **Video- oder Schulungsaufnahme:** DOCX, TXT und RTF sind in kommerzieller Teleprompter-Praxis dokumentiert; ein Google-Docs-Dokument wird als DOCX/kompatibles Format exportiert. [QC03]
- **Rede/Event:** Die historische Profi-Tool-Linie DOC/RTF/TXT und heutige DOCX/TXT/RTF/PDF-Abdeckung macht Word- und Text-Skripte realistisch. [QC03][QC05]
- **Film/Drehbuch:** Fountain bildet Szenenüberschriften, Figuren, Dialog, Klammeranweisungen, Transitionen und Hervorhebungen als Textsyntax ab. [QC08]
- **Transkript/Untertitel:** WebVTT ist für zeitlich an Audio/Video gebundene Untertitel, Kapitel und Metadaten ausgelegt; die Zeitinformationen können für Navigationsmarken erhalten werden. [QC07]

## 3. Format × Szenario × Parser × Lizenz × Grenzen

| Format | Reales Szenario | Lokaler Python-Parser / Kandidat | Lizenz / Wartungsstand | Wichtige Grenzen |
|---|---|---|---|---|
| `.txt` | universelles Skript, Exportziel | stdlib + `charset-normalizer`; `chardet` nur Alternative | `charset-normalizer` 3.5.3, MIT, Upload 2026-11-23; aktiv gepflegt laut Paketbeschreibung. [QC23] `chardet` 7.7.0, Upload 2026-10-18, Lizenzfeld leer. [QC31] | Encoding muss erkannt/gewählt werden; für sehr kurze oder mehrsprachige Texte Erkennung nicht als Gewissheit behandeln. |
| `.docx` | Word, Google-Docs-Export | `python-docx` | 1.2.0, MIT, Upload 2025-06-16. [QC11] | OOXML-Paket; `.doc` ist nicht gleich `.docx`. Tabellen, Textfelder, Fußnoten, Kommentare und Änderungsverfolgung nur nach separaten Fidelity-Tests. [QC06] |
| `.pptx` | PowerPoint-Sprechernotizen | `python-pptx` | 1.0.2, MIT, Upload 2024-08-07. [QC12] | OOXML-Paket; API für `notes_slide.notes_text_frame` vor Festlegung in einem Test-PPTX verifizieren. Folienreihenfolge, ausgeblendete Folien und leere Notizen sind Produktentscheidungen. [QC01][QC06] |
| `.rtf` | Rich-Text-Skript, Farbhinweise | `striprtf` | 0.0.35, BSD-3-Clause, Upload 2026-10-24. [QC18][QC28] | Paket wandelt nach Text; wenn Farben/Hervorhebungen erhalten bleiben sollen, reicht ein Text-Stripper nicht. [QC04] |
| `.pdf` | Reden, freigegebene Drehbücher | `pypdf`, `pdfminer.six` oder `pdfplumber`; PyMuPDF nur nach Lizenzentscheidung | `pypdf` 7.1.1, BSD-3-Clause, Upload 2026-11-18. [QC15][QC26] `pdfminer.six` 20260107, MIT, Upload 2026-01-07. [QC16][QC27] `pdfplumber` 0.11.11, Upload 2026-11-21, Lizenzfeld leer. [QC30] PyMuPDF 2.1: AGPL-3.0 oder kommerziell. [QC17] | Bild-PDF, verschlüsselte oder absichtlich nicht extrahierbare PDFs sind keine zuverlässige Importquelle. Keine OCR-Zusage im MVP. [QC03] |
| `.md` | technische / Video-Skripte | `markdown-it-py` oder `mistune` | `markdown-it-py` 4.3.0 (Lizenz im PyPI-Feld leer), Upload 2026-11-10. [QC21] `mistune` 3.4.0, BSD-3-Clause, Upload 2026-10-19. [QC22] | HTML im Markdown und nicht benötigte Erweiterungen restriktiv behandeln; QPrompt unterstützt MD nur lesend. [QC02] |
| `.odt` | LibreOffice Writer | bevorzugt `odfdo`, alternativ `odfpy` | `odfdo` 3.27.3, Apache-2.0, Upload 2026-10-24. [QC14][QC25] `odfpy` 1.4.1, Upload 2020-01-18; Lizenz im PyPI-Feld leer. [QC13] | Keine LibreOffice-Abhängigkeit nötig, wenn ein Python-Parser genügt; Tabellen, eingebettete Objekte und Stiltreue begrenzen. [QC02] |
| `.fountain` | Drehbuch | `screenplain` als jüngerer Kandidat oder enger eigener Parser; altes Paket `fountain` nur als Referenz | `screenplain` 0.12.0, Upload 2026-04-28, Lizenzfeld leer. [QC33] `fountain` 0.1.3, MIT, Upload 2016-01-11. [QC32] | Struktur- und Hervorhebungssemantik erhalten, nicht nur Text flatten; API und Lizenz vor Auswahl prüfen. [QC08] |
| `.srt` | Transkript/Untertitel | `pysrt` | 1.1.2, GPLv3, Upload 2020-01-20. [QC19] | GPL kann für die Verteilungsstrategie relevant sein; Zeitcodes und Reihenfolge konservieren. |
| `.vtt` | Untertitel/Transkript | `webvtt-py` | 0.8.0, Upload 2026-11-08; Lizenzfeld in PyPI leer. [QC20] | Cue-Zeitdaten und `NOTE` separat konservieren. [QC07] |

## 4. Erhaltenswerte Formatierung und Cues

- Teleprompter Pro dokumentiert Farbe, Highlight, Fett, Kursiv, Unterstreichen und Ausrichtung; Rich-Text-Import mit Farberhalt verlangt RTF. [QC04]
- QPrompt kennt Marker und Tastenzuordnung für Sprünge während des Promptings. [QC02]
- Teleprompter Pro verwendet als konkrete Cue-Konvention `>>>` an beliebiger Textstelle. [QC04]
- Textream unterscheidet Klammer-Regieanweisungen durch eine Cue-Farbe. [QC01]
- Fountain hat standardisierte Klammeranweisungen, Leerzeilen, Szenen/Übergänge sowie **fett**, *kursiv* und _unterstrichen_. [QC08]

**[eigene Einordnung]** Internes Modell sollte daher semantische Blöcke (`paragraph`, `cue`, `pause`, `slide_break`, `heading`) und Inline-Spans (bold/italic/underline/color/highlight) vorsehen. Original-Markup für Round-Trip separat aufbewahren; keine behauptete 1:1-Wiedergabe aller Office-Layouts.

## 5. Export und Austausch

- Textream zeigt die Praxis eines eigenen Script-Dateityps (`.textream`). [QC01]
- QPrompt macht HTML zum Default, TXT zum editierbaren Austauschformat; andere Formate sind nur lesend. [QC02]

**[eigene Einordnung]** Lokal ein versioniertes Projekt-JSON als kanonisches Format speichern, plus verlustarmen Markdown-/TXT-Export. Ein Rückschreiben nach PPTX sollte nicht in MVP/Stufe 2 zugesagt werden: Referenzbelege zeigen Import, aber keinen belastbaren Interoperabilitätsbeleg für Notizen-Round-Trip.

## 6. Sicherer lokaler Import

- OOXML ist standardisiert als Dokumentrepräsentation **und Paketierung**. [QC06]
- Bei XML aus nicht vertrauenswürdigen Dateien sind XXE, lokale Datei-/Netzwerkzugriffe und DoS zu beachten. [QC09][QC10]
- Python dokumentiert ZIP-/Dekompressionsbomben sowie Expat-Versionrisiken; der Parser sollte die Expat-Version prüfen und Paketgrößen/Entpackverhältnis begrenzen. [QC10]

**[eigene Einordnung]** Vor dem Parsen: Dateigrößen- und ZIP-Mitglieder-Limits, keine Makroausführung, Pfad-Traversal-Prüfung, keine externen XML-Entities/Netzwerkzugriffe und klare Fehlermeldung bei Verschlüsselung oder fehlendem Text. Für XML in Drittbibliotheken `defusedxml` evaluieren; dessen konkrete Einsatzempfehlung ist noch separat zu belegen.

## Empfehlung

### MVP – ohne externe Office-Installation

**[eigene Einordnung]** TXT (UTF-8 zuerst, Erkennung mit Anzeige/Override), Markdown, DOCX, PPTX-Notizen, RTF-Basisimport sowie PDF-Textimport. Das deckt Word-/Google-Docs-Exports, Schulungs-/Videoskripte, Präsentationsnotizen, klassische Reden und verbreitete Rich-Text-/PDF-Quellen ab. Der Fokus auf PPTX-Notizen folgt der expliziten Textream-Praxis. [QC01][QC03]

### Stufe 2 – struktur- und mediennah

**[eigene Einordnung]** ODT, WebVTT/SRT, Fountain und robuste Cue-/Marker-UI. WebVTT liefert zeitlich gebundene Cues; Fountain trägt filmische Struktur; beide sind für besondere Szenarien wertvoll, aber nicht Kern jedes Konzernskripts. [QC07][QC08]

### Stufe 3 – nur nach belastbaren Tests

**[eigene Einordnung]** FDX, ODP, Keynote-Originalformat, binäres DOC/PPT, Kommentierung/Änderungsverfolgung, komplexe Tabellen/Textfelder, optische Layouttreue und PPTX-Rückschreiben. Diese brauchen je Format eigene Parser-/Fidelity-Tests und dürfen nicht durch LibreOffice- oder Cloud-Konvertierung zur Laufzeit ersetzt werden.

## Lücken

1. BIGVU/Teleprompter Premium: offizielle Support-URL war für den Abrufweg technisch blockiert; kein Suchsnippet als Beleg übernommen. Damit fehlt ein belastbarer aktueller Beleg für diese Produktfamilie.
2. Für `markdown-it-py`, `webvtt-py`, `odfpy`, `pdfplumber`, `chardet` und `screenplain` fehlt noch ein separater LICENSE-Datei-Abruf; die PyPI-Lizenzfelder sind leer. Für einen produktiven Dependency-Entscheid ist das nachzuziehen.
3. Final-Draft-FDX wurde nicht belastbar als konkreter Python-Parser mit Lizenz/Wartungsstand verifiziert.
4. Die konkrete `python-pptx`-Notizfolien-API (`notes_slide.notes_text_frame`) ist in einer lokalen Testdatei gegen die aktuelle Paketversion zu testen; der Dokumentationspfad lieferte 404.
5. `pysrt` hat seit 2020 kein Release laut PyPI; für Stufe 2 alternative, permissiv lizenzierte SRT-Parser gezielt prüfen.
6. Finale Abnahme braucht noch einen separaten, unabhängigen Gegencheck zentraler Aussagen gegen die QC-Belege.
