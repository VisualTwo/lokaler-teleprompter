import QtQuick

// Skripttext mit Lesemarke. Gescrollt wird immer weich auf die Zeile des Cursors.
Item {
    id: root
    readonly property real readingY: height * backend.settings.reading_line
    // ``contentY == y`` setzt die Zeile mit Oberkante ``y`` genau auf die Lesemarke.
    property real target: 0
    property real lineHeight: backend.settings.font_size * 1.2

    function lineOffset(position) {
        const r = edit.positionToRectangle(position)
        // Anteil in der Zeile mitzählen, damit der Classic-Modus gleichmäßig läuft.
        return r.y + r.height * ((edit.width > 0 ? r.x / edit.width : 0) - 0.5)
    }

    function update() {
        const fraction = backend.cursorFraction
        const here = edit.positionToRectangle(backend.cursorStart)
        lineHeight = here.height
        if (backend.settings.mode === "word") {
            target = here.y
            return
        }
        const a = lineOffset(backend.cursorStart)
        const b = lineOffset(backend.cursorNext)
        target = a + (b - a) * fraction
    }

    function jump() {
        update()
        flick.contentY = target
    }

    function seekAt(source, x, y) {
        const point = edit.mapFromItem(source, x, y)
        if (point.y < 0 || point.y > edit.height) return
        backend.seekCharacter(edit.positionAt(point.x, point.y))
    }

    transform: Scale { origin.x: root.width / 2; xScale: backend.settings.mirrored ? -1 : 1 }

    Connections {
        target: backend
        function onCursorChanged() { root.update() }
        function onDocumentChanged() { Qt.callLater(root.jump) }
    }
    onWidthChanged: Qt.callLater(jump)
    onHeightChanged: Qt.callLater(jump)

    Flickable {
        id: flick
        anchors.fill: parent
        interactive: false
        contentWidth: width
        contentHeight: edit.height + root.height

        TextEdit {
            id: edit
            x: (flick.width - width) / 2
            y: root.readingY
            width: Math.max(100, flick.width * backend.settings.line_width - 24)
            readOnly: true
            activeFocusOnPress: false
            selectByMouse: false
            textFormat: TextEdit.RichText
            wrapMode: TextEdit.Wrap
            color: backend.settings.text_color
            font.pixelSize: backend.settings.font_size
            font.family: backend.settings.font_family || Qt.application.font.family
            onContentHeightChanged: Qt.callLater(root.jump)
            Component.onCompleted: backend.attachView(edit.textDocument)
        }
    }

    // Weiches Nachführen; läuft nur, solange es etwas zu bewegen gibt.
    FrameAnimation {
        running: root.visible && Math.abs(root.target - flick.contentY) > 0.2
        onTriggered: {
            const tau = backend.settings.mode === "word" ? 0.22 : 0.12
            const step = (root.target - flick.contentY) * (1 - Math.exp(-Math.min(frameTime, 0.1) / tau))
            flick.contentY = Math.abs(root.target - flick.contentY - step) < 0.25 ? root.target : flick.contentY + step
        }
    }

    // Lesemarke
    Repeater {
        model: 2
        Rectangle {
            width: 14; height: 14
            rotation: 45
            color: backend.settings.marker_color
            x: index === 0 ? -7 : root.width - 7
            y: root.readingY + root.lineHeight / 2 - 7
        }
    }
}
