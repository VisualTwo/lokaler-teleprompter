import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    spacing: 6
    readonly property var screenNames: Qt.application.screens.map(s => s.name)

    SettingChoice {
        Layout.fillWidth: true
        label: backend.t["display"]
        name: "display_mode"
        keys: ["overlay", "floating", "fullscreen"]
        labels: [backend.t["display.overlay"], backend.t["display.floating"], backend.t["display.fullscreen"]]
    }
    SettingChoice {
        Layout.fillWidth: true
        label: backend.t["screen"]
        name: "screen"
        keys: [""].concat(screenNames)
        labels: [backend.t["screen.auto"]].concat(screenNames)
    }
    SettingCheck { Layout.fillWidth: true; name: "mirrored"; label: backend.t["mirrored"] }
    SettingSlider { Layout.fillWidth: true; label: backend.t["font.size"]; name: "font_size"; from: 16; to: 120; stepSize: 1 }
    SettingSlider { Layout.fillWidth: true; label: backend.t["line.width"]; name: "line_width"; from: 0.3; to: 1; stepSize: 0.01; factor: 100; unit: " %" }
    SettingSlider { Layout.fillWidth: true; label: backend.t["line.spacing"]; name: "line_spacing"; from: 1; to: 2; stepSize: 0.05; decimals: 2 }
    SettingSlider { Layout.fillWidth: true; label: backend.t["reading.line"]; name: "reading_line"; from: 0.05; to: 0.8; stepSize: 0.01; factor: 100; unit: " %" }
    SettingSlider { Layout.fillWidth: true; label: backend.t["opacity"]; name: "opacity"; from: 0.2; to: 1; stepSize: 0.02; factor: 100; unit: " %" }
    RowLayout {
        Layout.fillWidth: true
        Label { Layout.preferredWidth: 150; text: backend.t["colors"] }
        ComboBox {
            Layout.fillWidth: true
            property var keys: ["dark", "black", "yellow", "light"]
            property var backgrounds: ["#101010", "#000000", "#000000", "#fafafa"]
            property var texts: ["#f4f4f4", "#ffffff", "#ffe45c", "#141414"]
            model: [backend.t["colors.dark"], backend.t["colors.black"], backend.t["colors.yellow"], backend.t["colors.light"]]
            currentIndex: {
                for (let i = 0; i < keys.length; i++)
                    if (backend.settings.background_color === backgrounds[i] && backend.settings.text_color === texts[i]) return i
                return -1
            }
            onActivated: (index) => backend.setColorScheme(keys[index])
        }
    }

    MenuSeparator { Layout.fillWidth: true }
    SettingCheck { Layout.fillWidth: true; name: "exclude_from_capture"; label: backend.t["capture"] }
    Label {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: backend.captureState === "confirmed" ? "#4fd1a5" : (backend.captureState === "unavailable" ? "#ffb4a2" : palette.windowText)
        text: backend.captureText
    }

    ColumnLayout {
        Layout.fillWidth: true
        visible: backend.settings.display_mode === "overlay"
        MenuSeparator { Layout.fillWidth: true }
        SettingSlider { Layout.fillWidth: true; label: backend.t["overlay.width"]; name: "overlay_width"; from: 320; to: 1600; stepSize: 10 }
        SettingSlider { Layout.fillWidth: true; label: backend.t["overlay.height"]; name: "overlay_height"; from: 120; to: 700; stepSize: 10 }
        SettingSlider { Layout.fillWidth: true; label: backend.t["overlay.offset.x"]; name: "overlay_offset_x"; from: -1200; to: 1200; stepSize: 5 }
        SettingSlider { Layout.fillWidth: true; label: backend.t["overlay.offset.y"]; name: "overlay_offset_y"; from: 0; to: 600; stepSize: 2 }
        SettingCheck { Layout.fillWidth: true; name: "click_through"; label: backend.t["click.through"] }
    }

    MenuSeparator { Layout.fillWidth: true }
    SettingCheck { Layout.fillWidth: true; name: "global_hotkeys"; label: backend.t["hotkeys"]; visible: Qt.platform.os === "windows" }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.7; font.pixelSize: 11; visible: backend.settings.global_hotkeys; text: backend.t["hotkeys.help"] }
    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#ffb4a2"; visible: backend.hotkeyNote !== ""; text: backend.hotkeyNote }
}
