import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: main
    width: 1040
    height: 720
    minimumWidth: 780
    minimumHeight: 520
    visible: true
    property alias currentTab: tabs.currentIndex
    title: backend.t["app.title"] + (backend.documentTitle ? " – " + backend.documentTitle : "")

    onClosing: {
        prompter.close()
        backend.shutdown()
        Qt.quit()
    }

    PrompterWindow { id: prompter }

    Shortcuts { enabled: main.active; prompter: prompter }
    Shortcut { sequences: [StandardKey.Open]; onActivated: openDialog.open() }
    Shortcut { sequences: [StandardKey.Paste]; onActivated: backend.pasteClipboard() }
    Shortcut { sequences: [StandardKey.Save]; enabled: backend.hasDocument; onActivated: saveDialog.open() }

    Connections {
        target: backend
        function onPrompterRequested(show) { show ? prompter.present() : prompter.close() }
        function onMessage(heading, text) {
            messageDialog.title = heading
            messageText.text = text
            messageDialog.open()
        }
    }

    FileDialog {
        id: openDialog
        nameFilters: ["Skripte (*.txt *.md *.markdown *.docx *.docm *.pptx *.pptm *.rtf *.pdf *.odt *.srt *.vtt *.fountain *.tprompt.json)", "* (*)"]
        onAccepted: backend.openFile(selectedFile)
    }
    FileDialog {
        id: saveDialog
        fileMode: FileDialog.SaveFile
        nameFilters: ["Teleprompter-Projekt (*.tprompt.json)"]
        onAccepted: backend.saveProject(selectedFile)
    }
    FileDialog {
        id: exportDialog
        fileMode: FileDialog.SaveFile
        nameFilters: ["Markdown (*.md)", "Text (*.txt)"]
        onAccepted: backend.exportFile(selectedFile)
    }
    FileDialog {
        id: modelDialog
        nameFilters: ["Modellpaket (*.zip *.bin)"]
        onAccepted: backend.installModel(selectedFile)
    }

    Dialog {
        id: messageDialog
        modal: true
        anchors.centerIn: parent
        width: Math.min(520, main.width - 80)
        standardButtons: Dialog.Ok
        Label { id: messageText; width: parent.width; wrapMode: Text.Wrap }
    }

    Dialog {
        id: privacyDialog
        title: backend.t["privacy.title"]
        modal: true
        anchors.centerIn: parent
        width: Math.min(560, main.width - 80)
        closePolicy: Popup.NoAutoClose
        ColumnLayout {
            width: parent.width
            spacing: 12
            Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: backend.t["privacy"] }
            Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: backend.t["privacy.windows"]; visible: Qt.platform.os === "windows" }
            Label { Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#ffb4a2"; text: backend.t["microphone.denied"]; visible: backend.microphoneDenied }
            Button {
                text: backend.t["microphone.settings"]
                visible: Qt.platform.os === "windows"
                onClicked: backend.openMicrophoneSettings()
            }
        }
        footer: DialogButtonBox {
            Button { text: backend.t["ok"]; DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole }
        }
        onAccepted: backend.setSetting("first_run_done", true)
    }
    Component.onCompleted: if (!backend.settings.first_run_done) privacyDialog.open()

    header: ToolBar {
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 8
            anchors.rightMargin: 8
            ToolButton { text: backend.t["open"]; enabled: !backend.busy; onClicked: openDialog.open() }
            ToolButton { text: backend.t["paste"]; onClicked: backend.pasteClipboard() }
            ToolButton { text: backend.t["save"]; enabled: backend.hasDocument; onClicked: saveDialog.open() }
            ToolButton { text: backend.t["export"]; enabled: backend.hasDocument; onClicked: exportDialog.open() }
            Item { Layout.fillWidth: true }
            Label {
                visible: backend.blockedCount > 0
                text: backend.t["guard.blocked"] + backend.blockedCount
                color: "#ffb4a2"
            }
            Button {
                visible: backend.director.active === true
                text: backend.director.lan ? backend.t["remote.badge.lan"] : backend.t["remote.badge.local"]
                palette.buttonText: "#ff6b5a"
                onClicked: tabs.currentIndex = 2
            }
        }
    }

    DropArea {
        anchors.fill: parent
        onDropped: (drop) => { if (drop.hasUrls) backend.openFile(drop.urls[0]) }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 18

        // ----- Skript und Wiedergabe -----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            Label {
                Layout.fillWidth: true
                text: backend.busy ? backend.t["loading"] : (backend.hasDocument ? backend.documentTitle : backend.t["drop"])
                font.pixelSize: 22
                font.bold: true
                elide: Text.ElideRight
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                opacity: 0.75
                text: backend.hasDocument ? backend.documentInfo : backend.t["formats"]
            }
            RowLayout {
                visible: backend.canChooseEncoding
                Label { text: backend.t["encoding"] }
                ComboBox {
                    model: [backend.t["encoding.auto"]].concat(backend.encodings)
                    onActivated: (index) => backend.reopenWithEncoding(index === 0 ? "" : backend.encodings[index - 1])
                }
            }
            Label { visible: backend.notices.length > 0; text: backend.t["notices"]; font.bold: true }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(150, contentHeight)
                visible: backend.notices.length > 0
                clip: true
                model: backend.notices
                ScrollBar.vertical: ScrollBar {}
                delegate: Label {
                    width: ListView.view.width - 12
                    wrapMode: Text.Wrap
                    textFormat: Text.PlainText
                    text: "• " + modelData
                }
            }
            Item { Layout.fillHeight: true }

            RowLayout {
                Layout.fillWidth: true
                Label { text: backend.t["mode"] }
                ComboBox {
                    id: modeBox
                    Layout.fillWidth: true
                    property var keys: ["word", "classic", "voice"]
                    model: [backend.t["mode.word"], backend.t["mode.classic"], backend.t["mode.voice"]]
                    currentIndex: keys.indexOf(backend.settings.mode)
                    onActivated: (index) => backend.setSetting("mode", keys[index])
                }
            }
            SettingSlider {
                Layout.fillWidth: true
                visible: backend.settings.mode !== "word"
                label: backend.t["speed"]
                name: "speed_wps"
                from: 0.5; to: 8; stepSize: 0.1; decimals: 1
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Button { text: "↺"; font.pixelSize: 18; Accessible.name: backend.t["restart"]; ToolTip.text: backend.t["restart"]; ToolTip.visible: hovered; enabled: backend.hasDocument; onClicked: backend.action("start") }
                Button { text: "⇤"; font.pixelSize: 18; Accessible.name: backend.t["marker.back"]; ToolTip.text: backend.t["marker.back"]; ToolTip.visible: hovered; enabled: backend.hasDocument; onClicked: backend.action("previous_marker") }
                Button { text: "←"; font.pixelSize: 18; Accessible.name: backend.t["sentence.back"]; ToolTip.text: backend.t["sentence.back"]; ToolTip.visible: hovered; enabled: backend.hasDocument; onClicked: backend.action("back") }
                Button {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 52
                    highlighted: true
                    font.pixelSize: 18
                    enabled: backend.hasDocument
                    text: backend.playing ? "⏸  " + backend.t["pause"] : "▶  " + backend.t["play"]
                    onClicked: backend.toggle()
                }
                Button { text: "→"; font.pixelSize: 18; Accessible.name: backend.t["sentence.next"]; ToolTip.text: backend.t["sentence.next"]; ToolTip.visible: hovered; enabled: backend.hasDocument; onClicked: backend.action("forward") }
                Button { text: "⇥"; font.pixelSize: 18; Accessible.name: backend.t["marker.next"]; ToolTip.text: backend.t["marker.next"]; ToolTip.visible: hovered; enabled: backend.hasDocument; onClicked: backend.action("next_marker") }
            }
            ProgressBar { Layout.fillWidth: true; value: backend.progress }
            RowLayout {
                Layout.fillWidth: true
                Label { Layout.fillWidth: true; text: backend.status; elide: Text.ElideRight; textFormat: Text.PlainText }
                Label { text: backend.t["level"]; visible: backend.playing && backend.settings.mode !== "classic" }
                ProgressBar { Layout.preferredWidth: 120; value: backend.micLevel; visible: backend.playing && backend.settings.mode !== "classic" }
            }
            RowLayout {
                Layout.fillWidth: true
                ComboBox {
                    Layout.fillWidth: true
                    enabled: backend.markers.length > 0
                    model: backend.markers
                    textRole: "label"
                    displayText: backend.t["jump"]
                    onActivated: (index) => backend.seekToken(backend.markers[index].token)
                }
                Button {
                    text: backend.prompterVisible ? backend.t["prompter.hide"] : backend.t["prompter.show"]
                    onClicked: backend.prompterVisible ? prompter.close() : prompter.present()
                }
            }
            Label { Layout.fillWidth: true; wrapMode: Text.Wrap; opacity: 0.6; font.pixelSize: 11; text: backend.t["keys.help"] }
        }

        // ----- Einstellungen -----
        ColumnLayout {
            Layout.preferredWidth: 430
            Layout.maximumWidth: 430
            Layout.fillHeight: true
            TabBar {
                id: tabs
                Layout.fillWidth: true
                TabButton { text: backend.t["tab.display"] }
                TabButton { text: backend.t["tab.speech"] }
                TabButton { text: backend.t["tab.remote"] }
                TabButton { text: backend.t["tab.general"] }
            }
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: tabs.currentIndex
                SettingsPage { DisplaySettings { Layout.fillWidth: true } }
                SettingsPage { SpeechSettings { Layout.fillWidth: true; onInstallRequested: modelDialog.open() } }
                SettingsPage { RemoteSettings { Layout.fillWidth: true } }
                SettingsPage { GeneralSettings { Layout.fillWidth: true } }
            }
        }
    }
}
