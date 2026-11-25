# Befunde B – Desktop-UI, Bildschirmfreigabe, lokale Fernsteuerung, Packaging und Offline-Garantie

**Stand:** 2026-11-25 · **Evidenzleiter:** überwiegend Tier 1. Jede Faktenaussage trägt `[QBxx]`; Bewertungen sind als `[eigene Einordnung]` gekennzeichnet.

## 1. Textream-Architektur als Referenz

Der vollständige Textream-Git-Tree zeigt eine native macOS-/Swift-Anwendung mit getrennten Dateien für Browser-/Director-Server, Sprachverarbeitung, Overlay, externes Display, Entitlements und Updater.[QB01] `TextreamService` hält getrennte `NotchOverlayController`-/`ExternalDisplayController`-Objekte und verbindet `DirectorServer`-Callbacks mit Skript, Fortschritt und Stopp.[QB07]

Das Browser-Frontend wird im Prozess per HTTP ausgeliefert, die Zustandsdaten laufen über einen separaten WebSocket-Port (`httpPort + 1`) und werden als JSON im 100-ms-Takt gesendet.[QB05] Director Mode verwendet dasselbe Grundmuster; eingehende JSON-Kommandos `setText`, `updateText`, `stop` werden direkt an Callbacks gegeben.[QB10] Im abgerufenen Director-Code gibt es keine sichtbare Loopback-Bindung, TLS, Origin-Prüfung oder Token-/Pairing-Authentifizierung.[QB10] Textreams Notch-Overlay verwendet `NSPanel`, Display-ID-/Mausmonitor-Auswahl, Modi pinned/floating/fullscreen und aktualisiert Cursor-Folgen mit 60 Hz; die Notchmaße sind dort jedoch ausdrücklich nur näherungsweise.[QB11]

Wichtig für die Anforderung: Textream ruft beim Start einen stillen Update-Check auf. Das Referenzprojekt ist deshalb **kein** Vorlage für die Offline-Garantie.[QB06]

## 2. GUI-Toolkit-Wahl

Qt/PySide6 bringt dokumentierte Window-Flags für diese Klasse von Oberflächen mit: `Qt.Tool`, `FramelessWindowHint`, `WindowStaysOnTopHint` und `WindowTransparentForInput`.[QB21] Ein Tool-Fenster kann mit Frameless kombiniert werden; bei Elternfenster liegt es darüber, ohne Elternfenster verweist die Qt-Doku auf `WindowStaysOnTopHint`.[QB21] Qt Quick `Item` besitzt `opacity`, `scale`, `smooth` und `transform`; Rendering in eine Offscreen-Textur und glatte lineare Skalierung sind dokumentiert.[QB04]

**Empfehlung:** [eigene Einordnung] PySide6 + Qt Quick/QML als Primärweg. QML eignet sich für kontinuierliches Scrollen, Animation und eine Text-Spiegelung per negativem X-Scale/Transform; Python hält Zustand, lokale API und Plattformadapter. Für eine Widget-Variante sind die Qt-Flags trotzdem nutzbar, aber QML reduziert Eigenaufwand für Animation. Vor allem auf X11/Wayland müssen Flag-Kombinationen im Prototyp getestet werden.

**Alternativen:** [eigene Einordnung] Tkinter: verfügbar und klein, aber für modernes transparentes/klickdurchlässiges Mehrmonitor-Overlay nicht erste Wahl. Kivy und Dear PyGui sind für eigenständige UIs möglich, aber im Quellenstand ohne gleich starke Nachweise für natives Fenster-/Capture-Verhalten. pywebview braucht zusätzlich eine lokale Web-Engine und bietet keinen klaren Vorteil gegenüber Qt Quick für die sensiblen nativen Fensterpfade.

Qt ist kommerziell oder LGPLv3 verfügbar; LGPLv3 ist nur bei Einhaltung ihrer Bedingungen geeignet und einzelne Qt-Module sind GPL-only. Das Lizenz-/Modul-Screening gehört in den Releaseprozess.[QB08]

## 3. Ausblenden aus Bildschirmaufnahme/-freigabe

### Windows

`SetWindowDisplayAffinity` akzeptiert ein Top-Level-HWND des eigenen Prozesses. `WDA_EXCLUDEFROMCAPTURE` (`0x11`) wurde in Windows 10 Version 2004 eingeführt; auf älteren Versionen verhält es sich wie `WDA_MONITOR`.[QB02] Microsoft beschreibt die Funktion als DWM-abhängig und warnt: kein strikter Sicherheits-/DRM-Schutz.[QB02]

**Empfehlung:** [eigene Einordnung] Nach `winId()` per `ctypes` `SetWindowDisplayAffinity(hwnd, 0x11)` aufrufen, Bool/GetLastError protokollieren und einen UI-Status „Ausblendung angefordert / nicht verfügbar“ zeigen. Teams, Zoom und OBS müssen in einer Testmatrix gegen reale Versionen geprüft werden; der API-Erfolg beweist deren Verhalten nicht.

### macOS

Apple dokumentiert `NSWindow.SharingType.none` inzwischen als Legacy-Konstante, die macOS nicht mehr verwendet, und sagt ausdrücklich, sie dürfe nicht zum Verbergen vor Capture verwendet werden.[QB17] Damit ist `sharingType = .none` **keine tragfähige** Umsetzung der Anforderung, auch nicht als zugesicherter ScreenCaptureKit-/macOS-15-Mechanismus.[QB17]

### Linux (X11/Wayland)

Für eine verlässliche pro-Fenster-Ausblendung unter X11 oder Wayland liegt im abgerufenen Primärquellensatz kein Mechanismus vor. **Lücke:** [eigene Einordnung] Kein „unsichtbar bei Freigabe“-Versprechen für Linux machen, bis ein Prototyp je Compositor und Capture-Client getestet und eine maßgebliche Spezifikation/Dokumentation gesichert ist.

## 4. Notch-/Kamera-Position

`NSScreen.safeAreaInsets` (macOS 12+) liefert Randabstände der nicht verdeckten Bildfläche; Apple nennt die Kamerahousing-Abdeckung ausdrücklich. Für eigenes Vollbild soll die Safe Area auf den Bildschirmrahmen angewandt werden; außerdem existieren `auxiliaryTopLeftArea` und `auxiliaryTopRightArea`.[QB09]

**Empfehlung:** [eigene Einordnung] macOS über PyObjC adaptieren: Safe-Area/auxiliary area auslesen und darin positionieren, nicht über hart kodierte Notchmaße wie Textream.[QB11] Für Windows gibt es im Quellenbestand keinen nachgewiesenen Standard, der die physische Laptop-Kamera relativ zur Display-Geometrie mitteilt: obere Mittellage plus Nutzer-Offset statt Kameraversprechen.

## 5. Director Mode: lokal und sicher

FastAPI unterstützt WebSockets und einen prozesslokalen In-Memory-Broadcast-Manager; dessen Referenzmuster gilt nur während des Prozesses und für einen Prozess.[QB13] Das ist passend für die Anwendung, aber kein Authentifizierungsmechanismus.

**Empfehlung:** [eigene Einordnung] Standard: nur `127.0.0.1`, keine Firewallfreigabe. „Director im LAN“ ist eine bewusst aktivierte Sitzung: zufälliger kryptografischer Einmal-Token im QR-Link, Ablaufzeit, serverseitige Token-Prüfung vor HTTP/WebSocket, Bindung an private LAN-IP, strikte Origin-/Host-Prüfung und Stopp bei Ablauf. `python-qrcode` ist BSD-3-Clause-artig und erlaubt Binärweitergabe unter Lizenzhinweis.[QB14] Web-UI lokal bündeln; keine CDN-Skripte, -Fonts oder -Analytics. Selbstsigniertes TLS erhöht die Transportvertraulichkeit, erzeugt aber auf Mobilbrowsern Vertrauenswarnungen: als optionaler Expertenmodus, nicht als Standard.

## 6. Packaging, Rechte und Verteilung

PyInstaller bündelt Python-Interpreter und Abhängigkeiten als Ordner oder Einzeldatei; Zielartefakte sind an OS, Python-Version und Wortbreite der Build-Umgebung gebunden. PySide/PyQt werden als unterstützte GUI-Pakete genannt; der onedir-Modus ist laut Doku einfacher zu debuggen.[QB12]

**Empfehlung:** [eigene Einordnung] Für den ersten konzernfähigen Windows-Piloten: signierter **onedir**-Build statt onefile, da transparente Artefaktstruktur und Fehlersuche wichtiger sind als eine Datei. Nuitka und Briefcase bleiben Vergleichskandidaten; belastbare Primärbelege zu Lizenz, PySide6-Größe und Antivirus-Fehlalarmen fehlen noch. Installation ohne Adminrechte als per-user Installer/ZIP verproben; Code-Signing früh einplanen.

macOS: `NSMicrophoneUsageDescription` ist bei Mikrofon-APIs erforderlich.[QB19] Für den passenden signierten/Hardened-Runtime-Pfad dokumentiert Apple `com.apple.security.device.audio-input` und die Aktivierung über Hardened Runtime → Audio Input.[QB18] Windows 11 24H2+ kann nicht paketierte Win32-Anwendungen per Unternehmenspolicy granular zulassen/sperren; app-spezifische Regeln setzen eine gültig signierte App voraus, unsignierte Apps sind nicht individuell adressierbar.[QB20]

## 7. Offline-Garantie technisch erzwingen und nachweisen

Der Referenz-Updatecheck zeigt, dass Offline-Verhalten explizit implementiert und getestet werden muss.[QB06] Falls eine Abhängigkeit `huggingface_hub` verwendet, gibt es `HF_HUB_OFFLINE`, `HF_HUB_DISABLE_TELEMETRY` und `HF_HUB_DISABLE_UPDATE_CHECK`; Variablen werden beim Import gelesen, also vor dem Import setzen.[QB16] CycloneDX Python kann SBOMs aus Umgebung, Manifest/Lockfile oder Requirements erzeugen.[QB15] Qt stellt ab 6.8 Drittkomponenten-SBOMs in SPDX 2.3 bereit.[QB08]

**Empfehlung:** [eigene Einordnung] Kein Runtime-Update-Check und keine Telemetrie; alle HTML/CSS/JS/Fonts lokal im Paket. Abhängigkeits-Allowlist plus Lockfile. In CI: (1) statische Suche nach URLs/Telemetry-/Updater-Paketen, (2) Smoke-Test unter gesperrtem Netz, (3) Prozess-/Socket-Monitoring als Egress-Nachweis, (4) SBOM als Releaseartefakt. Der lokale Director-LAN-Port ist dabei ausdrücklich zulässiger lokaler Verkehr, kein externer Egress.

## 8. Barrierefreiheit/Lesbarkeit

Für OpenDyslexic (SIL OFL) und belastbare Teleprompter-Werte zu Schriftgröße/Zeilenlänge liegt in diesem Teil keine abgerufene Primärquelle vor. **Lücke:** vor Aufnahme in PLAN.md Lizenztext und konkrete Lesbarkeitsquellen beschaffen.

## Plattform-Matrix

| Plattform | Overlay/Klickdurchlässig | Screen-Share-Ausblendung | Mikrofonrecht | Packaging |
|---|---|---|---|---|
| Windows | Qt-Flags belegt, reale WM-/Treiberprobe nötig [QB21] | WDA 0x11 ab Win 10 2004; kein DRM [QB02] | Unternehmenspolicy für signierte Win32-Apps ab Win 11 24H2 belegt [QB20] | PyInstaller OS-gebunden; Signierung dringend [QB12] |
| macOS | Safe-Area-/Notch-API belegt [QB09] | `sharingType.none` ausdrücklich ungeeignet [QB17] | Usage Description + Audio-Input-Entitlement [QB18][QB19] | Notarisierung/Codesigning noch vertiefen |
| Linux X11 | Qt-Flags nur als Hint, WM-Test offen [QB21] | kein Beleg/keine Zusage | offen | AppImage/Flatpak offen |
| Linux Wayland | Compositor-Test offen | kein Beleg/keine Zusage | offen | Flatpak-Portalpfad offen |

## Empfehlung

[eigene Einordnung] Architektur auf PySide6/Qt Quick, Betrieb komplett lokal, Director standardmäßig loopback-only. Windows zuerst, mit `WDA_EXCLUDEFROMCAPTURE` als **best effort** und sichtbarer Statusdiagnose. macOS-Capture-Ausblendung und Linux nicht als Produktversprechen aufnehmen, solange keine belastbare und reproduzierbare Capture-Matrix existiert. Offline als CI-Abnahmekriterium, nicht als Marketingbehauptung.

## Lücken/offene Prüfpunkte für den Prototyp

1. Windows: Teams/Zoom/OBS und `WDA_EXCLUDEFROMCAPTURE` auf unterstützten/nicht unterstützten Windows-Versionen testen.
2. macOS: pyobjc-Brücke für Safe Area und Capture-Matrix mit ScreenCaptureKit, QuickTime, Teams/Zoom; `sharingType.none` nicht verwenden.
3. Linux X11/Wayland: pro Compositor und Captureweg testen; keine Ausblendungszusage vor Ergebnis.
4. Qt Quick: negative X-Skalierung/QTransform für lesbare Spiegelung, Flags und Klickdurchlässigkeit auf allen Zielplattformen testen.
5. Director: QR-Pairing, Token-Ablauf, LAN-Firewalldialog und optionales TLS pen-testen.
6. Packaging: Nuitka/Briefcase, AppImage/Flatpak, Codesigning/Notarisierung, AV-Verhalten, Größenmessung und Konzern-Installationsweg nachrecherchieren.
7. Offline: Egress-Test mit tatsächlichem Paket, SBOM/Lizenzreport und Abhängigkeitsaudit durchführen.
8. OpenDyslexic-Lizenz sowie typografische Teleprompter-Empfehlungen belegen.
