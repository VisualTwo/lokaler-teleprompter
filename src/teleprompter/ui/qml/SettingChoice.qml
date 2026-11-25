import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: row
    property string label
    property string name
    property var keys: []
    property var labels: []

    Label { Layout.preferredWidth: 150; wrapMode: Text.Wrap; text: row.label }
    ComboBox {
        Layout.fillWidth: true
        model: row.labels
        currentIndex: Math.max(0, row.keys.indexOf(backend.settings[row.name]))
        onActivated: (index) => backend.setSetting(row.name, row.keys[index])
        Accessible.name: row.label
    }
}
