"""Gemeinsame Angaben für Paketbau und Lizenzbericht (PLAN § 9, § 9a, § 9b)."""

from __future__ import annotations

# Wird nie ausgeliefert. Das Python-Paket „vosk“ samt Download-Abhängigkeiten
# bleibt draußen: Geladen wird nur die Bibliothek (teleprompter/asr/vosk_engine.py).
EXCLUDED_DISTRIBUTIONS = {
    "vosk", "requests", "urllib3", "certifi", "idna", "tqdm", "srt",
    "numpy", "pywhispercpp",  # Spur B ist ein getrenntes Zusatzpaket
    "xlsxwriter",  # nur für PowerPoint-Diagramme beim Schreiben
}
EXCLUDED_MODULES = sorted(
    {"vosk", "requests", "urllib3", "certifi", "idna", "tqdm", "srt", "numpy", "pywhispercpp",
     "xlsxwriter", "_pywhispercpp", "tkinter", "unittest", "pytest", "_pytest", "pydoc_data",
     "ftplib", "smtplib", "poplib", "imaplib", "nntplib", "xmlrpc",
     "PySide6.QtWidgets", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
     "PySide6.QtHelp", "PySide6.QtPrintSupport", "PySide6.QtSvgWidgets", "PySide6.QtUiTools",
     "PySide6.QtOpenGLWidgets", "PySide6.QtQuickWidgets", "PySide6.QtDBus", "PySide6.QtConcurrent"}
)

# Dateien (kleingeschriebener Pfad im Paket), die PyInstaller einsammelt, die
# App aber nicht braucht. Wirkung siehe docs/MESSBERICHT_PHASE0.md.
QT_REMOVE = (
    "opengl32sw.dll",  # Software-OpenGL; Qt Quick nutzt unter Windows Direct3D
    "pyside6/translations/",
    "pyside6/qml/qtquick/controls/material/", "pyside6/qml/qtquick/controls/universal/",
    "pyside6/qml/qtquick/controls/imagine/", "pyside6/qml/qtquick/controls/fluentwinui3/",
    "pyside6/qml/qtquick/controls/windows/", "pyside6/qml/qtquick/nativestyle/",
    "qt6quickcontrols2material", "qt6quickcontrols2universal", "qt6quickcontrols2imagine",
    "qt6quickcontrols2fluentwinui3", "qt6quickcontrols2windows",
    "qt6quick3d", "qt6quicktest", "qt6quickparticles", "qt6quicktimeline", "qt6quickvectorimage",
    "qt6lottie", "qt6quickeffects", "qt6quickshapesdesignhelpers", "qt6labsstylekit",
    "qt6labslottie", "qt6labswavefrontmesh", "qt6sql", "qt6test", "qt6designer", "qt6help",
    "qt6printsupport", "qt6widgets", "qt6opengLwidgets".lower(), "qt6quickwidgets", "qt6uitools",
    "qt6svgwidgets", "qt6dbus", "qt6concurrent",
    "pyside6/qml/qttest/", "pyside6/qml/qtquick3d/", "pyside6/qml/qtquick/timeline/",
    "pyside6/qml/qtquick/particles/", "pyside6/qml/qtquick/vectorimage/",
    "pyside6/qml/qt/labs/lottieqt/", "pyside6/qml/qt/labs/stylekit/",
    "pyside6/qml/qt/labs/wavefrontmesh/", "pyside6/qml/qtquick/effects/",
    "pyside6/qml/qtquick/localstorage/", "pyside6/qml/qtwebsockets/", "pyside6/qml/qtwebview/",
    "pyside6/plugins/sqldrivers/", "pyside6/plugins/designer/", "pyside6/plugins/printsupport/",
    "pyside6/plugins/qmltooling/", "pyside6/plugins/tls/", "pyside6/plugins/networkinformation/",
    "pyside6/plugins/styles/",
    # Netzfunktionen, die niemand braucht.
    "pyside6/plugins/generic/", "pyside6/qml/qtnetwork/", "assetdownloader",
    "libssl-3-x64", "libcrypto-3-x64",
    # Betriebssystembestandteile: Windows 10 und neuer bringt sie selbst mit.
    "api-ms-win-", "ucrtbase.dll",
    # Nicht benutzte Zusätze.
    "qt6quicknativestyle", "qt6quickcontrols2native", "pyside6/qml/qtquick/controls/native/",
    "pyside6/qml/qtquick/tooling/", "pyside6/qml/qtquick/shapes/designhelpers/",
    "pyside6/qml/qtqml/designsupport/", "pyside6/qml/qtqml/xmllistmodel/",
    "qt6qmlxmllistmodel", "qt6qmllocalstorage", "qt6qmldesignsupport",
    "platforms/qdirect2d.dll", "platforms/qminimal.dll",
    "imageformats/qtiff", "imageformats/qicns", "imageformats/qtga", "imageformats/qwbmp",
    "imageformats/qwebp", "imageformats/qgif", "imageformats/qjpeg",
    "pil/_avif", "pil/_webp", "pil/_imagingft", "pil/_imagingcms", "pil/_imagingtk",
    # ASIO unterliegt der Steinberg-Lizenz und wird nicht weitergegeben.
    "-asio.dll", "libportaudio32bit", "libportaudioarm64", "libportaudio.dylib",
)


# Darf in *keiner* Variante ausgeliefert werden (Lizenz oder H1).
FORBIDDEN = (
    "virtualkeyboard", "qtvkb",  # Qt Virtual Keyboard: nur GPL oder kommerziell
    "-asio.dll", "assetdownloader", "libssl-3-x64", "libcrypto-3-x64", "webengine",
    "pyside6/plugins/tls/", "pyside6/plugins/generic/",
)


def allowed(destination: str) -> bool:
    path = destination.replace("\\", "/").lower()
    return not any(pattern in path for pattern in FORBIDDEN)


def keep(destination: str) -> bool:
    path = destination.replace("\\", "/").lower()
    return not any(pattern in path for pattern in QT_REMOVE)
