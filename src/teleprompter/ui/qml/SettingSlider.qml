import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: row
    property string label
    property string name
    property real from: 0
    property real to: 1
    property real stepSize: 1
    property int decimals: 0
    property real factor: 1
    property string unit: ""

    Label { Layout.preferredWidth: 150; wrapMode: Text.Wrap; text: row.label }
    Slider {
        id: slider
        Layout.fillWidth: true
        from: row.from
        to: row.to
        stepSize: row.stepSize
        snapMode: Slider.SnapAlways
        value: backend.settings[row.name]
        onMoved: backend.setSetting(row.name, value)
        Accessible.name: row.label
    }
    Label {
        Layout.preferredWidth: 52
        horizontalAlignment: Text.AlignRight
        text: (backend.settings[row.name] * row.factor).toFixed(row.decimals) + row.unit
    }
}
