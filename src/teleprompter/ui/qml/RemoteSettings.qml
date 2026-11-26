import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    spacing: 8
    readonly property bool active: backend.director.active === true

    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: backend.t["remote.intro"] }

    ColumnLayout {
        Layout.fillWidth: true
        visible: !active
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.preferredWidth: 150; text: backend.t["remote.address"] }
            ComboBox {
                id: scope
                Layout.fillWidth: true
                readonly property var hosts: ["127.0.0.1"].concat(backend.lanAddresses)
                model: [backend.t["remote.local"]].concat(backend.lanAddresses.map(a => backend.t["remote.lan"] + a))
                // Adressen neu lesen, sobald die Seite sichtbar wird.
                onVisibleChanged: if (visible) backend.refreshDevices()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.preferredWidth: 150; text: backend.t["remote.minutes"] }
            SpinBox { id: minutes; from: 5; to: 480; stepSize: 5; value: 60; editable: true }
        }
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.75; visible: scope.currentIndex > 0; text: backend.t["remote.firewall"] }
        Button { text: backend.t["remote.start"]; onClicked: backend.startDirector(scope.hosts[scope.currentIndex], minutes.value) }
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: active
        Canvas {
            id: qr
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 240
            Layout.preferredHeight: 240
            visible: active && !backend.director.connected
            property var matrix: backend.director.matrix || []
            property string drawn: ""
            onMatrixChanged: { const key = matrix.join(""); if (key !== drawn) { drawn = key; requestPaint() } }
            onPaint: {
                const ctx = getContext("2d")
                ctx.fillStyle = "#ffffff"
                ctx.fillRect(0, 0, width, height)
                if (!matrix.length) return
                const cell = Math.floor(width / matrix.length)
                const offset = Math.floor((width - cell * matrix.length) / 2)
                ctx.fillStyle = "#000000"
                for (let y = 0; y < matrix.length; y++)
                    for (let x = 0; x < matrix.length; x++)
                        if (matrix[y][x] === "1") ctx.fillRect(offset + x * cell, offset + y * cell, cell, cell)
            }
        }
        TextEdit {
            Layout.fillWidth: true
            visible: !backend.director.connected
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.WrapAnywhere
            color: palette.windowText
            textFormat: TextEdit.PlainText
            text: backend.director.link || ""
        }
        Button { visible: !backend.director.connected; text: backend.t["remote.copy"]; onClicked: backend.copyDirectorLink() }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            font.bold: true
            text: backend.director.connected ? backend.t["remote.connected"] + backend.director.device : backend.t["remote.waiting"]
        }
        Label { text: backend.t["remote.expires"] + (backend.director.remaining || "") }
        Button { text: backend.t["remote.stop"]; highlighted: true; onClicked: backend.stopDirector() }
    }

    Label { visible: (backend.director.log || []).length > 0; text: backend.t["remote.log"]; font.bold: true }
    Repeater {
        model: backend.director.log || []
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 11; textFormat: Text.PlainText; text: modelData }
    }
}
