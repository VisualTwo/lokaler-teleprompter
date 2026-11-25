import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ScrollView {
    id: page
    default property alias content: holder.data
    contentWidth: availableWidth
    clip: true

    ColumnLayout {
        id: holder
        width: page.availableWidth - 10
    }
}
