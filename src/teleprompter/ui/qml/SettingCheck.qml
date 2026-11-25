import QtQuick
import QtQuick.Controls

CheckBox {
    id: box
    property string name
    property string label
    text: label
    checked: backend.settings[name]
    onToggled: backend.setSetting(name, checked)
    contentItem: Text {
        text: box.text
        wrapMode: Text.Wrap
        color: box.palette.windowText
        font: box.font
        verticalAlignment: Text.AlignVCenter
        leftPadding: box.indicator.width + box.spacing
    }
}
