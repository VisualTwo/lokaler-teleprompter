import QtQuick

// Tastatursteuerung; Presenter-Fernbedienungen senden Bild auf/ab und „B“ bzw. „.“.
Item {
    id: keys
    property var prompter

    component Key: Shortcut {
        property string action
        enabled: keys.enabled
        context: Qt.WindowShortcut
        onActivated: backend.action(action)
    }

    Key { sequences: ["Space", "B", "."]; action: "toggle" }
    Key { sequences: ["Up"]; action: "faster" }
    Key { sequences: ["Down"]; action: "slower" }
    Key { sequences: ["Left", "Backspace"]; action: "back" }
    Key { sequences: ["Right"]; action: "forward" }
    Key { sequences: ["PgUp"]; action: "previous_marker" }
    Key { sequences: ["PgDown"]; action: "next_marker" }
    Key { sequences: ["Home"]; action: "start" }
    Key { sequences: ["M"]; action: "mirror" }
    Key { sequences: ["Ctrl++", "Ctrl+="]; action: "bigger" }
    Key { sequences: ["Ctrl+-"]; action: "smaller" }
    Shortcut { sequence: "Escape"; enabled: keys.enabled; onActivated: keys.prompter.close() }
}
