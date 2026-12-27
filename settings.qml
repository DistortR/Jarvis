import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland

PanelWindow {
    id: window
    visible: true
    implicitWidth: 500
    implicitHeight: 540
    color: "transparent"
    screen: Quickshell.screens.find(candidate => candidate.name === Hyprland.focusedMonitor?.name)
        ?? Quickshell.screens[0]
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "jarvis-status"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand

    Shortcut {
        sequence: "Escape"
        onActivated: Qt.quit()
    }

    property var installed: ({})
    property bool ready: false
    property string status: ""
    readonly property string helper: Qt.resolvedUrl("settings.py").toString().replace(/^file:\/\//, "")

    function run(action, argument) {
        if (process.running)
            return
        process.command = ["python3", decodeURIComponent(helper), action].concat(argument ? [argument] : [])
        process.running = true
    }

    Component.onCompleted: run("show")

    Process {
        id: process
        stdout: StdioCollector {}
        stderr: StdioCollector {}
        onExited: code => {
            if (code !== 0) {
                window.status = stderr.text.trim() || "Could not read or save settings."
                return
            }
            try {
                window.installed = JSON.parse(stdout.text)
                const saved = window.installed.settings
                listeningSwitch.checked = window.installed.listening
                if (command[2] === "show" || command[2] === "save") {
                    enabledSwitch.checked = saved.enabled
                    transcription.currentIndex = saved.transcription === "streaming" ? 0 : 1
                    games.text = saved.game_processes.join(", ")
                }
                window.ready = true
                window.status = command[2] === "save" ? "Saved. Applies automatically." : ""
            } catch (error) {
                window.status = "Could not read settings."
            }
        }
    }

    Control {
        anchors.fill: parent
        padding: 24
        palette.windowText: "#edf5ff"
        palette.text: "#edf5ff"
        palette.buttonText: "#edf5ff"
        palette.base: "#17263a"
        palette.button: "#20344c"
        palette.highlight: "#395f89"

        background: Rectangle {
            color: "#cc0f1928"
            radius: 14
            border.color: "#496889"
        }

        contentItem: ColumnLayout {
            spacing: 10

            Label {
                text: "Jarvis Settings"
                font.pixelSize: 25
                font.bold: true
            }

            Switch {
                id: listeningSwitch
                text: checked ? "Power: ON" : "Power: OFF"
                enabled: window.ready && !process.running
                onClicked: {
                    const action = checked ? "listen-on" : "listen-off"
                    checked = window.installed.listening
                    window.run(action)
                }
            }

            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "Off closes Jarvis completely: no microphone, no Shift+F1, and no start at login."
            }

            Label {
                text: "Response mode"
                font.bold: true
            }

            Switch {
                id: enabledSwitch
                text: "Use local Qwen on GPU"
                enabled: window.ready
            }

            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: !window.ready ? "Loading settings…" : !enabledSwitch.checked
                    ? "Codex handles your requests."
                    : !window.installed.local || !window.installed.gpu
                    ? "GPU model unavailable. Codex handles your requests."
                    : window.installed.model + " handles tasks locally and hands off to Codex when needed."
            }

            Label {
                text: "Switch to Codex while gaming"
                font.bold: true
            }

            TextField {
                id: games
                Layout.fillWidth: true
                placeholderText: "Game executables, separated by commas"
                enabled: window.ready && enabledSwitch.checked
                Accessible.name: "Game executables that switch Jarvis to Codex"
            }

            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: !enabledSwitch.checked ? "Auto-switch is available when local Qwen is on."
                    : !games.text.split(",").some(name => name.trim())
                    ? "Add a game executable to unload Qwen while that game runs."
                    : "Qwen unloads when a listed game starts and returns after it closes."
            }

            Label {
                text: "Voice recognition"
                font.bold: true
            }

            ComboBox {
                id: transcription
                Layout.fillWidth: true
                model: ["Live + Whisper check for short requests", "Whisper only"]
                enabled: window.ready && enabledSwitch.checked
                Accessible.name: "Voice recognition"
                ToolTip.visible: hovered && !enabled
                ToolTip.text: "Codex mode uses Whisper. Enable local Qwen to select live recognition."
            }

            Item { Layout.fillHeight: true }

            RowLayout {
                Layout.fillWidth: true

                Label {
                    Layout.fillWidth: true
                    text: window.status
                    wrapMode: Text.WordWrap
                }

                Button {
                    text: "Close"
                    onClicked: Qt.quit()
                }

                Button {
                    text: "Save"
                    enabled: window.ready && !process.running
                    onClicked: window.run("save", JSON.stringify({
                        enabled: enabledSwitch.checked,
                        transcription: ["streaming", "voxtype"][transcription.currentIndex],
                        backend: "local-gpu",
                        game_processes: games.text.split(",").map(name => name.trim()).filter(Boolean)
                    }))
                }
            }
        }
    }
}
