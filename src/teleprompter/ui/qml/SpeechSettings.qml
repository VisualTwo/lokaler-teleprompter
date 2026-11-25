import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: page
    signal installRequested()
    spacing: 6

    RowLayout {
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 150; text: backend.t["microphone"] }
        ComboBox {
            Layout.fillWidth: true
            model: [backend.t["microphone.default"]].concat(backend.microphones)
            currentIndex: backend.settings.microphone === "" ? 0 : backend.microphones.indexOf(backend.settings.microphone) + 1
            onActivated: (index) => backend.setSetting("microphone", index === 0 ? "" : backend.microphones[index - 1])
        }
        ToolButton { text: "↻"; ToolTip.text: backend.t["microphone.refresh"]; ToolTip.visible: hovered; onClicked: backend.refreshDevices() }
    }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#ffb4a2"; visible: backend.microphoneDenied; text: backend.t["microphone.denied"] }
    Button { visible: backend.microphoneDenied; text: backend.t["microphone.settings"]; onClicked: backend.openMicrophoneSettings() }
    SettingChoice {
        Layout.fillWidth: true
        label: backend.t["script.language"]
        name: "script_language"
        keys: ["de", "en"]
        labels: ["Deutsch", "English"]
    }
    SettingChoice {
        Layout.fillWidth: true
        label: backend.t["engine"]
        name: "engine"
        keys: ["vosk", "whisper"]
        labels: [backend.t["engine.vosk"], backend.t["engine.whisper"]]
    }
    SettingCheck { Layout.fillWidth: true; name: "use_grammar"; label: backend.t["grammar"] }
    SettingCheck { Layout.fillWidth: true; name: "speak_headings"; label: backend.t["headings"] }
    SettingCheck { Layout.fillWidth: true; name: "skip_hidden_slides"; label: backend.t["hidden.slides"] }
    Button { text: backend.t["model.install"]; onClicked: page.installRequested() }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.75; text: backend.t["privacy"] }
}
