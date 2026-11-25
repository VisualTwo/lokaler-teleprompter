import QtQuick
import QtQuick.Window
import QtQuick.Controls

Window {
    id: win
    objectName: "prompterWindow"
    visible: false
    title: backend.t["app.title"] + " – Prompter"
    color: backend.settings.background_color
    opacity: backend.settings.opacity

    readonly property string mode: backend.settings.display_mode
    // Änderungen an diesen Werten verlangen ein neu aufgebautes Fenster.
    readonly property string layoutKey: [mode, backend.settings.screen, backend.settings.click_through,
        backend.settings.overlay_offset_x, backend.settings.overlay_offset_y].join("|")
    readonly property string sizeKey: [backend.settings.overlay_width, backend.settings.overlay_height].join("|")
    property bool rebuilding: false

    function windowFlags() {
        if (mode === "overlay") {
            let flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            if (backend.settings.click_through) flags |= Qt.WindowTransparentForInput
            return flags
        }
        if (mode === "fullscreen") return Qt.Window | Qt.FramelessWindowHint
        return Qt.Window | Qt.WindowStaysOnTopHint
    }

    function place() {
        const wanted = backend.settings.screen
        const target = Qt.application.screens.find(s => s.name === wanted)
        if (target) win.screen = target
        const g = backend.prompterGeometry(wanted)
        win.x = g.x; win.y = g.y; win.width = g.width; win.height = g.height
    }

    function present() {
        if (!visible) {
            flags = windowFlags()
            place()
            if (mode === "fullscreen") showFullScreen()
            else show()
        }
        raise()
        requestActivate()
        backend.setPrompterVisible(true)
        Qt.callLater(backend.applyWindow, win)
        Qt.callLater(view.jump)
    }

    function rebuild() {
        if (!visible) return
        rebuilding = true
        hide()
        present()
        rebuilding = false
    }

    onLayoutKeyChanged: Qt.callLater(rebuild)
    onSizeKeyChanged: if (visible && mode === "overlay") Qt.callLater(place)
    onVisibleChanged: if (!visible && !rebuilding) backend.setPrompterVisible(false)
    onClosing: {
        if (mode === "floating") backend.rememberGeometry(x, y, width, height)
        if (backend.playing) backend.pause()
    }

    Connections {
        target: backend
        function onSettingsChanged() { if (win.visible) Qt.callLater(backend.applyWindow, win) }
    }

    Shortcuts { enabled: win.active; prompter: win }

    PrompterView {
        id: view
        anchors.fill: parent
    }

    // Maus: Klick springt zum Wort, Ziehen verschiebt das rahmenlose Fenster.
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        property point origin
        property bool moved: false
        onPressed: (event) => { origin = Qt.point(event.x, event.y); moved = false }
        onPositionChanged: (event) => {
            if (pressed && !moved && Math.abs(event.x - origin.x) + Math.abs(event.y - origin.y) > 8) {
                moved = true
                if (win.mode !== "fullscreen") win.startSystemMove()
            }
        }
        onClicked: (event) => { if (!moved) view.seekAt(mouse, event.x, event.y) }
        onWheel: (event) => backend.stepWords(event.angleDelta.y > 0 ? -3 : 3)
    }

    // Bedienleiste (nie gespiegelt), nur beim Überfahren sichtbar.
    HoverHandler { id: hover }
    Rectangle {
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 8
        width: buttons.implicitWidth + 12
        height: buttons.implicitHeight + 8
        radius: 8
        color: "#cc202326"
        visible: hover.hovered
        Row {
            id: buttons
            anchors.centerIn: parent
            spacing: 4
            component Control: ToolButton { palette.buttonText: "#ffffff"; focusPolicy: Qt.NoFocus }
            Control { text: backend.playing ? "⏸" : "▶"; onClicked: backend.toggle() }
            Control { text: "◀"; onClicked: backend.action("back") }
            Control { text: "▶▶"; onClicked: backend.action("forward") }
            Control { text: "A−"; onClicked: backend.action("smaller") }
            Control { text: "A+"; onClicked: backend.action("bigger") }
            Control { text: "✕"; onClicked: win.close() }
            Control {
                visible: win.mode === "overlay"
                text: "⤡"
                onPressed: win.startSystemResize(Qt.RightEdge | Qt.BottomEdge)
                onReleased: backend.rememberGeometry(win.x, win.y, win.width, win.height)
            }
        }
    }

    // Anzeigen: aktive Fernsteuerung und Mikrofon.
    Row {
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.margins: 6
        spacing: 8
        Text {
            visible: backend.director.active === true
            color: "#ff6b5a"
            font.pixelSize: 13
            font.bold: true
            text: backend.director.lan ? "● LAN" : "● 127.0.0.1"
        }
        Rectangle {
            visible: backend.playing && backend.settings.mode !== "classic"
            width: 10; height: 10; radius: 5
            anchors.verticalCenter: parent.verticalCenter
            color: backend.speaking ? "#4fd1a5" : "#5a6468"
        }
    }
}
