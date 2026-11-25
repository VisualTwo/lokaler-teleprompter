import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    spacing: 8
    SettingChoice {
        Layout.fillWidth: true
        label: backend.t["ui.language"]
        name: "ui_language"
        keys: ["de", "en"]
        labels: ["Deutsch", "English"]
    }
    SettingCheck { Layout.fillWidth: true; name: "debug_log"; label: backend.t["debug.log"] }
    SettingCheck { Layout.fillWidth: true; name: "debug_log_transcripts"; label: backend.t["debug.transcripts"]; enabled: backend.settings.debug_log }
    MenuSeparator { Layout.fillWidth: true }
    Label { text: backend.t["privacy.title"]; font.bold: true }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: backend.t["privacy"] }
    MenuSeparator { Layout.fillWidth: true }
    Label { text: backend.t["version"] + " " + backend.version }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: backend.t["releases"] }
}
