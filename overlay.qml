import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland

PanelWindow {
    id: panel
    property string phase: "Idle"
    property int seconds: 0
    property string phaseFile: Quickshell.env("JARVIS_PHASE_FILE")
    property string folder: phaseFile.slice(0, phaseFile.lastIndexOf("/") + 1)
    property bool serviceControls: Quickshell.env("JARVIS_SERVICE_CONTROLS") === "1"
    property bool singleTurn: Quickshell.env("JARVIS_SINGLE_TURN") === "1"
    property var request: ({})
    property bool awaitingApproval: !!request.token
    property bool submitted: false
    property string reply: ""
    property bool dismissed: false
    property bool expanded: awaitingApproval || reply.length > 0
    property int horizontalOffset: 0
    property int verticalOffset: 0
    readonly property int centeredLeft: Math.floor(((screen ? screen.width : width) - width) / 2)
    property bool speaking: phase === "Speaking"
    property bool followingUp: phase === "Listening for follow-up"
    property bool followUpEnabled: true

    onPhaseChanged: {
        if (phase === "Listening") {
            seconds = 0
            dismissed = false
        }
    }


    component SpeechWave: Row {
        id: wave
        spacing: 2
        height: 22
        property real cycle: 0

        NumberAnimation on cycle {
            from: 0
            to: 2 * Math.PI
            duration: 720
            loops: Animation.Infinite
            running: wave.visible && panel.speaking
        }

        Repeater {
            model: 7

            Rectangle {
                required property int index
                anchors.verticalCenter: parent.verticalCenter
                width: 2
                height: 4 + (17 - 3 * Math.abs(index - 3))
                    * Math.abs(Math.sin(wave.cycle + index * 0.8))
                radius: 1
                color: index === 3 ? "#b8edff" : "#52c9ff"
            }
        }
    }

    component JarvisButton: Button {
        id: button
        property bool showBackground: true
        implicitWidth: Math.max(73, implicitContentWidth + leftPadding + rightPadding)
        implicitHeight: 33
        leftPadding: 12
        rightPadding: 12
        hoverEnabled: true
        font.pixelSize: 12

        contentItem: Text {
            text: button.text
            font: button.font
            color: "#f5f8ff"
            opacity: button.enabled ? 1 : 0.5
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }

        background: Rectangle {
            visible: button.showBackground
            radius: 8
            color: button.hovered && button.enabled ? "#245d88" : "#153954"
            opacity: button.enabled ? 1 : 0.5
            border.width: button.visualFocus ? 1 : 0
            border.color: "#52c9ff"
        }

        HoverHandler { cursorShape: button.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
    }

    component MoveHandle: MouseArea {
        id: handle
        property point grabPoint
        readonly property var monitor: panel.screen ? Hyprland.monitorFor(panel.screen) : null
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
        onPressed: mouse => {
            grabPoint = mapToItem(null, mouse.x, mouse.y)
            cursorPosition.running = true
        }

        Timer {
            interval: 25
            repeat: true
            running: handle.pressed
            onTriggered: cursorPosition.running = true
        }

        Process {
            id: cursorPosition
            command: ["hyprctl", "-j", "cursorpos"]
            stdout: StdioCollector {
                onStreamFinished: {
                    if (!handle.pressed || !handle.monitor || !text)
                        return
                    const cursor = JSON.parse(text)
                    panel.horizontalOffset = cursor.x - handle.monitor.x - handle.grabPoint.x - panel.centeredLeft
                    panel.verticalOffset = handle.monitor.y + panel.screen.height - panel.height
                                         - cursor.y + handle.grabPoint.y - 52
                }
            }
        }
    }

    visible: awaitingApproval || phase !== "Idle" || (reply.length > 0 && !dismissed)
    implicitWidth: expanded ? 580 : 354
    implicitHeight: expanded ? replyCard.height + 31 : 91
    anchors { left: true; bottom: true }
    margins.left: Math.max(0, Math.min((screen ? screen.width : width) - width,
                                     centeredLeft + horizontalOffset))
    margins.bottom: Math.max(0, Math.min((screen ? screen.height : height) - height,
                                       52 + verticalOffset))
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: expanded ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    WlrLayershell.namespace: "jarvis-status"

    FileView {
        path: panel.phaseFile
        watchChanges: true
        onFileChanged: reload()
        onLoaded: if (text().trim()) panel.phase = text().trim()
    }

    FileView {
        path: panel.folder + "approval"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const request = JSON.parse(text())
                if (request.token !== panel.request.token)
                    panel.submitted = false
                panel.request = request
            } catch (error) {
                panel.request = ({})
            }
        }
    }

    FileView {
        id: decision
        path: panel.folder + "decision"
    }

    FileView {
        id: followUpSetting
        path: panel.singleTurn ? "" : Quickshell.env("JARVIS_FOLLOW_UP_SETTING")
        atomicWrites: true
        watchChanges: true
        onFileChanged: reload()
        onLoaded: panel.followUpEnabled = text().trim() !== "off"
        onSaved: panel.followUpEnabled = text().trim() !== "off"
    }

    FileView {
        path: panel.folder + "reply"
        watchChanges: true
        onFileChanged: reload()
        onLoaded: panel.reply = text()
    }

    function decide(value) {
        if (!awaitingApproval || submitted)
            return
        submitted = true
        decision.setText(request.token + " " + value)
    }

    Process {
        id: control
        command: ["systemctl", "--user", "kill", "--kill-whom=main", "--signal=USR1", "jarvis.service"]
    }

    Process {
        id: interrupt
        command: ["kill", "-USR2", Quickshell.env("JARVIS_PID")]
    }

    Process {
        id: openSettings
        command: ["systemd-run", "--user", "--collect", "--quiet", "qs", "-n", "-p",
            Quickshell.env("JARVIS_SETTINGS_QML")]
    }

    Process {
        id: listenAgain
        command: ["kill", "-URG", Quickshell.env("JARVIS_PID")]
    }

    Timer {
        interval: 1000
        running: panel.phase === "Listening"
        repeat: true
        onTriggered: panel.seconds++
    }

    Rectangle {
        x: 8
        y: 4
        width: 66
        height: 21
        radius: 10
        color: "#b30a2039"
        border.color: "#397bad"

        MoveHandle { anchors.fill: parent }

        Text {
            anchors.centerIn: parent
            text: "JARVIS"
            color: "#ace7ff"
            font.pixelSize: 10
            font.letterSpacing: 1.4
            font.bold: true
        }
    }

    Rectangle {
        visible: !panel.expanded
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 60
        radius: 14
        color: "#b30b1c31"
        border.color: "#327db0"

        Rectangle {
            anchors { left: parent.left; leftMargin: 15; verticalCenter: parent.verticalCenter }
            visible: !panel.speaking
            width: 8
            height: 8
            radius: 4
            color: panel.phase === "Listening" ? "#ff8f91" : "#52c9ff"
        }

        SpeechWave {
            anchors { left: parent.left; leftMargin: 8; verticalCenter: parent.verticalCenter }
            visible: panel.speaking
            spacing: 1
        }

        Column {
            anchors { left: parent.left; leftMargin: 36; verticalCenter: parent.verticalCenter }
            spacing: 3

            Text {
                text: panel.phase === "Listening"
                    ? "Listening  ·  " + Math.floor(panel.seconds / 60) + ":" + ("0" + (panel.seconds % 60)).slice(-2)
                    : panel.phase
                color: "#f5f8ff"
                font.pixelSize: 14
                font.bold: true
            }

            Text {
                visible: panel.serviceControls
                text: panel.phase === "Listening" ? "Shift+F1 to send" : "Shift+F1 to silence"
                color: "#a3bfdc"
                font.pixelSize: 11
            }
        }

        JarvisButton {
            visible: panel.serviceControls && Quickshell.env("JARVIS_SETTINGS_QML") !== ""
            anchors { right: turnControl.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
            text: "Settings"
            onClicked: openSettings.running = true
        }

        JarvisButton {
            id: turnControl
            visible: panel.serviceControls
            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
            text: panel.phase === "Listening" ? "Send" : panel.speaking ? "Silence" : "Interrupt"
            onClicked: {
                if (panel.speaking || panel.phase === "Listening")
                    control.running = true
                else
                    interrupt.running = true
            }
        }

    }

    Rectangle {
        id: replyCard
        visible: panel.expanded
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: panel.awaitingApproval ? 325 : Math.min(
            Math.floor((panel.screen ? panel.screen.height : 720) * 0.65),
            Math.ceil(replyMeasure.contentHeight * Math.min(1, 15 / Math.max(1, replyMeasure.lineCount))
                      + replyText.topPadding + replyText.bottomPadding
                      + title.height + actions.implicitHeight + 56
                      + (subtitle.visible ? subtitle.height + 4 : 0))
        )
        radius: 14
        color: "#b30b1c31"
        border.color: "#327db0"

        Text {
            id: title
            anchors { top: parent.top; left: parent.left; margins: 14 }
            text: panel.awaitingApproval ? panel.request.title : "Jarvis’s reply"
            textFormat: Text.PlainText
            color: "#f5f8ff"
            font.pixelSize: 17
            font.bold: true
        }

        MoveHandle {
            anchors { top: parent.top; left: parent.left; right: parent.right; rightMargin: 70 }
            height: title.y + title.height + 4
        }

        JarvisButton {
            id: waveformButton
            anchors { right: parent.right; rightMargin: 12; verticalCenter: title.verticalCenter }
            width: 44
            height: 30
            padding: 0
            visible: !panel.awaitingApproval && (panel.speaking || enabled)
            enabled: panel.serviceControls && panel.phase === "Idle" && panel.reply.length > 0
            Accessible.name: "Listen again"
            ToolTip.visible: hovered && enabled
            ToolTip.text: "Listen again"
            onClicked: listenAgain.running = true

            contentItem: Item {
                SpeechWave { anchors.centerIn: parent }
            }
            showBackground: enabled
        }

        Text {
            id: replyMeasure
            visible: false
            width: Math.max(1, replyText.width - replyText.leftPadding - replyText.rightPadding)
            text: panel.reply
            textFormat: Text.MarkdownText
            wrapMode: Text.Wrap
            font: replyText.font
        }

        Text {
            id: subtitle
            anchors { top: title.bottom; left: title.left; topMargin: 4 }
            visible: !panel.awaitingApproval && text.length > 0
            text: panel.followingUp ? "Listening…"
                  : panel.phase === "Thinking" || panel.phase === "Transcribing" ? "Thinking…" : ""
            color: "#a3bfdc"
        }

        ScrollView {
            id: detailsScroll
            anchors {
                top: subtitle.visible ? subtitle.bottom : title.bottom
                bottom: actions.top
                left: parent.left; right: parent.right
                margins: 14
            }
            clip: true
            contentWidth: availableWidth
            contentHeight: replyText.implicitHeight
            ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff

            TextArea {
                id: replyText
                width: detailsScroll.availableWidth
                height: implicitHeight
                text: panel.awaitingApproval ? panel.request.details : panel.reply
                textFormat: panel.awaitingApproval ? TextEdit.PlainText : TextEdit.MarkdownText
                readOnly: true
                selectByMouse: true
                PointHandler {
                    acceptedButtons: Qt.LeftButton
                    onActiveChanged: if (!active) Qt.callLater(() => {
                        if (replyText.selectedText.length > 0)
                            replyText.copy()
                    })
                }
                Keys.onPressed: event => {
                    // Omarchy forwards Ctrl+Shift+C when the underlying window is a terminal.
                    if (event.key === Qt.Key_C && event.modifiers === (Qt.ControlModifier | Qt.ShiftModifier)) {
                        copy()
                        event.accepted = true
                    }
                }
                wrapMode: panel.awaitingApproval ? TextEdit.WrapAnywhere : TextEdit.Wrap
                color: "#e1e9f5"
                font.family: panel.awaitingApproval ? "monospace" : Qt.application.font.family
                font.pixelSize: panel.awaitingApproval ? 13 : 15
                onTextChanged: {
                    const flickable = detailsScroll.contentItem
                    if (flickable)
                        flickable.contentY = flickable.originY
                }
                background: Rectangle {
                    radius: 7
                    color: "#a51c3955"
                    border.color: "#547fa1"
                }
            }
        }

        JarvisButton {
            visible: !panel.singleTurn && !panel.awaitingApproval
            anchors { left: parent.left; leftMargin: 14; bottom: actions.bottom }
            width: 41
            padding: 0
            Accessible.name: "Follow-up microphone"
            Accessible.checkable: true
            Accessible.checked: panel.followUpEnabled
            ToolTip.visible: hovered
            ToolTip.text: panel.followUpEnabled ? "Follow-up mic: On" : "Follow-up mic: Off"
            onClicked: followUpSetting.setText(panel.followUpEnabled ? "off" : "on")

            contentItem: Item {
                Canvas {
                    id: micIcon
                    anchors.centerIn: parent
                    width: 20
                    height: 20
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        ctx.strokeStyle = "#f5f8ff"
                        ctx.lineWidth = 1.5
                        ctx.lineCap = "round"
                        ctx.beginPath()
                        ctx.roundedRect(7, 2, 6, 10, 3, 3)
                        ctx.stroke()
                        ctx.beginPath()
                        ctx.arc(10, 10, 6, 0, Math.PI)
                        ctx.moveTo(10, 16)
                        ctx.lineTo(10, 19)
                        ctx.moveTo(7, 19)
                        ctx.lineTo(13, 19)
                        ctx.stroke()
                    }
                }

                Rectangle {
                    anchors.centerIn: micIcon
                    visible: !panel.followUpEnabled
                    width: 23
                    height: 2
                    radius: 1
                    rotation: -45
                    color: "#ff727d"
                }
            }
        }

        Row {
            id: actions
            anchors { right: parent.right; bottom: parent.bottom; margins: 14 }
            spacing: 10

            JarvisButton {
                visible: panel.awaitingApproval
                text: "Deny"
                enabled: !panel.submitted
                onClicked: panel.decide("decline")
            }

            JarvisButton {
                visible: panel.awaitingApproval
                text: panel.request.acceptLabel || "Approve once"
                enabled: !panel.submitted
                onClicked: panel.decide("accept")
            }

            JarvisButton {
                visible: !panel.awaitingApproval && panel.serviceControls
                         && panel.phase !== "Idle" && panel.phase !== "Listening for follow-up"
                text: panel.speaking ? "Silence" : "Interrupt"
                onClicked: {
                    if (panel.speaking)
                        control.running = true
                    else
                        interrupt.running = true
                }
            }

            JarvisButton {
                visible: !panel.awaitingApproval && (panel.phase === "Idle" || panel.followingUp)
                text: "Close"
                onClicked: {
                    panel.dismissed = true
                    if (panel.followingUp)
                        interrupt.running = true
                    else if (panel.singleTurn)
                        Qt.quit()
                }
            }
        }
    }
}
