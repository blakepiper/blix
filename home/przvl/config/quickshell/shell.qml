import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Services.Pipewire
import Quickshell.Services.UPower
import Quickshell.Wayland

Scope {
  id: root
  readonly property int barHeight: 36
  readonly property string settingsCommand: "@power-mode-command@"

  property bool barHidden: false
  IpcHandler {
    target: "bar"
    function setHidden(hidden: bool): void {
      root.barHidden = hidden
    }
  }

  property var sessionActions: []
  Process {
    command: ["@control-menu@", "--list"]
    running: true
    stdout: StdioCollector {
      onStreamFinished: root.sessionActions = text.trim().split("\n").map(line => line.split("\t"))
    }
  }

  property string battery: ""
  property string batteryStatus: ""
  property string batteryEta: ""
  property string brightness: ""
  readonly property bool canSetBrightness: @has-backlight@
  readonly property bool canSetNightlight: true
  readonly property bool hasSettings: @has-power-profiles@
  property string powerMode: ""
  readonly property var powerProfiles: hasSettings ? ["power-saver", "balanced", "performance"] : []
  readonly property var profileButtons: [
    { label: "Saver", value: "power-saver" },
    { label: "Balanced", value: "balanced" },
    { label: "Performance", value: "performance" }
  ].filter(profile => powerProfiles.includes(profile.value))
  property int nightlightLevel: 0
  SystemClock { id: clock; precision: SystemClock.Minutes }
  readonly property date currentDate: clock.date

  PwObjectTracker {
    objects: [Pipewire.defaultAudioSink]
  }

  Process {
    id: statusProcess
    command: ["@status-command@"]
    running: @has-battery@ || @has-backlight@
    stdout: StdioCollector {
      onStreamFinished: {
        const status = {};
        for (const line of this.text.trim().split("\n")) {
          const separator = line.indexOf("=");
          if (separator < 0) continue;
          status[line.slice(0, separator)] = line.slice(separator + 1);
        }
        root.battery = status.battery || "";
        root.batteryStatus = status.battery_status || "";
        root.batteryEta = status.battery_eta || "";
        root.brightness = status.brightness || "";
      }
    }
  }

  Timer {
    id: updateStatus
    interval: 80
    onTriggered: if (@has-battery@ || @has-backlight@) statusProcess.running = true
  }
  Connections {
    target: UPower.displayDevice
    function onPercentageChanged() { updateStatus.restart(); }
    function onStateChanged() { updateStatus.restart(); }
    function onTimeToEmptyChanged() { updateStatus.restart(); }
    function onTimeToFullChanged() { updateStatus.restart(); }
  }
  Connections {
    target: PowerProfiles
    function onProfileChanged() { if (root.hasSettings) powerModeProcess.running = true; }
  }
  Process {
    id: deviceEvents
    command: ["@udevadm@", "monitor", "--udev", "--subsystem-match=backlight", "--subsystem-match=power_supply"]
    running: @has-battery@ || @has-backlight@
    stdout: SplitParser {
      onRead: data => { if (data.startsWith("UDEV")) updateStatus.restart(); }
    }
  }
  // Reconcile missed events, including devices without a working event source.
  Timer {
    interval: deviceEvents.running && (!root.battery || UPower.displayDevice.ready) ? 60000 : 5000
    running: @has-battery@ || @has-backlight@
    repeat: true
    onTriggered: updateStatus.restart()
  }

  Process {
    id: brightnessProcess
    onExited: updateStatus.restart()
  }

  Process {
    id: powerModeProcess
    command: [root.settingsCommand, "power-mode"]
    running: root.hasSettings
    stdout: StdioCollector {
      onStreamFinished: root.powerMode = this.text.trim()
    }
  }

  Process {
    id: powerModeSetProcess
    onExited: powerModeProcess.running = true
  }

  Process {
    id: nightlightRead
    command: [root.settingsCommand, "nightlight-level"]
    stdout: StdioCollector {
      onStreamFinished: {
        const level = Number(this.text.trim());
        if (this.text.trim() !== "" && isFinite(level)
          && !nightlightDebounce.running && !nightlightSet.running)
          root.nightlightLevel = Math.max(0, Math.min(100, level));
      }
    }
  }
  Process {
    id: nightlightSet
    onExited: (exitCode, exitStatus) => {
      if (exitCode !== 0) nightlightRead.running = true;
    }
  }
  Timer {
    id: nightlightDebounce
    interval: 250
    onTriggered: {
      if (nightlightSet.running) { restart(); return; }
      nightlightSet.exec([root.settingsCommand, "nightlight-level",
        "--intensity", root.nightlightLevel.toString()]);
    }
  }

  Variants {
    model: root.barHidden ? [] : Quickshell.screens

    PanelWindow {
      id: panel
      required property var modelData
      property string activeControl: ""
      property var systemStats: ({ rows: [] })
      Process {
        command: ["@system-info@"]
        running: controlPopup.visible && panel.activeControl === "system"
        stdout: SplitParser {
          onRead: data => {
            try { panel.systemStats = JSON.parse(data); } catch (error) { console.warn("Invalid system info:", error); }
          }
        }
      }
      readonly property bool menuOpen: controlPopup.visible
      function toggleControl(name) {
        if (name === "battery" && root.hasSettings) powerModeProcess.running = true;
        calendarPopup.visible = false;
        if (activeControl === name && controlPopup.visible) {
          controlPopup.visible = false;
        } else {
          activeControl = name;
          if (name === "brightness" && root.canSetNightlight) nightlightRead.running = true;
          controlPopup.visible = true;
        }
      }
      function toggleCalendar() {
        controlPopup.visible = false;
        calendarPopup.visible = !calendarPopup.visible;
      }
      screen: modelData
      anchors { top: true; left: true; right: true }
      implicitHeight: root.barHeight
      color: "transparent"
      mask: Region {}
      HyprlandFocusGrab {
        active: controlPopup.visible || calendarPopup.visible
        windows: [panel, workspaceGlass, clockGlass, controlsGlass]
        onCleared: {
          controlPopup.visible = false;
          calendarPopup.visible = false;
        }
      }

      // Quickshell updates these bindings directly from Hyprland's event socket.
      readonly property int currentWorkspaceId: Hyprland.focusedWorkspace?.id ?? 0
      readonly property var numberedWorkspaces: Hyprland.workspaces.values
        .filter(workspace => workspace.id > 0)
        .sort((a, b) => a.id - b.id)

      PanelWindow {
        id: workspaceGlass
        screen: panel.screen
        WlrLayershell.namespace: "blix-workspace-glass"
        anchors { top: true; left: true }
        margins.left: 10
        exclusionMode: ExclusionMode.Ignore
        focusable: false
        color: "transparent"
        implicitWidth: Math.ceil(capsule.width)
        implicitHeight: root.barHeight
        mask: Region { item: capsule }

        Rectangle {
          id: capsule
          anchors.verticalCenter: parent.verticalCenter
          width: 44 + workspaceList.width + 8
          height: 30
          radius: 15
          color: "#18101827"
          border.color: "#40c0caf5"
          border.width: 1

          Text {
            x: 8.5
            width: 22
            height: 24
            anchors.verticalCenter: parent.verticalCenter
            text: "\uf313"
            color: "#1793d1"
            font.family: "JetBrainsMono Nerd Font"
            font.pixelSize: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
          }
          Rectangle {
            x: 39
            anchors.verticalCenter: parent.verticalCenter
            width: 1
            height: 14
            color: "#33c0caf5"
          }
          ListView {
            id: workspaceList
            x: 44
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(contentWidth, Math.max(32, panel.width / 2 - 60))
            height: 26
            orientation: ListView.Horizontal
            spacing: 3
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: panel.numberedWorkspaces
            delegate: Rectangle {
              id: workspaceButton
              required property var modelData
              readonly property int workspaceId: modelData.id
              readonly property string workspaceName: modelData.name || String(workspaceId)
              required property int index
              function revealFocused() {
                if (workspaceId === panel.currentWorkspaceId)
                  workspaceList.positionViewAtIndex(index, ListView.Contain);
              }
              Component.onCompleted: Qt.callLater(revealFocused)
              Connections {
                target: panel
                function onCurrentWorkspaceIdChanged() { workspaceButton.revealFocused(); }
              }
              width: Math.max(28, workspaceLabel.implicitWidth + 16)
              height: 26
              color: "transparent"
              Text {
                id: workspaceLabel
                anchors.centerIn: parent
                text: workspaceButton.workspaceName
                color: workspaceButton.workspaceId === panel.currentWorkspaceId ? "#ffffff" : workspaceMouse.containsMouse ? "#c0caf5" : "#77819d"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 16
              }
              MouseArea {
                id: workspaceMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                  controlPopup.visible = false;
                  calendarPopup.visible = false;
                  workspaceButton.modelData.activate();
                }
              }
            }
          }
        }
      }

      PanelWindow {
        id: clockGlass
        screen: panel.screen
        WlrLayershell.namespace: "blix-clock-glass"
        anchors.top: true
        exclusionMode: ExclusionMode.Ignore
        focusable: false
        color: "transparent"
        property real expansion: calendarPopup.visible ? 1 : 0
        Behavior on expansion {
          NumberAnimation { duration: 300; easing.type: Easing.OutCubic }
        }
        // Keep the Wayland buffer stable; animate only the card inside it.
        implicitWidth: 264
        implicitHeight: root.barHeight + 270
        mask: Region { item: clockCard }
        Rectangle {
          id: clockCard
          anchors.horizontalCenter: parent.horizontalCenter
          y: 3
          width: centerClock.implicitWidth + 28
            + (264 - centerClock.implicitWidth - 28) * clockGlass.expansion
          height: 30 + 270 * clockGlass.expansion
          clip: true
          radius: 15
          color: "#18141414"
          border.color: "#40ffffff"
          border.width: 1
          Text {
            id: centerClock
            anchors.horizontalCenter: parent.horizontalCenter
            y: (30 - height) / 2
            readonly property string currentTime: Qt.formatDateTime(root.currentDate, "HH:mm")
            text: currentTime
            color: "white"
            font.family: "JetBrainsMono Nerd Font"
            font.bold: true
            font.pixelSize: 16

            MouseArea {
              anchors.fill: parent
              cursorShape: Qt.PointingHandCursor
              onClicked: panel.toggleCalendar()
            }
          }

          Column {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 42 - 10 * (1 - clockGlass.expansion)
            width: 240
            opacity: Math.max(0, (clockGlass.expansion - 0.25) / 0.75)
            visible: clockGlass.expansion > 0
            enabled: calendarPopup.visible
            spacing: 8

            Row {
              width: parent.width
              height: 26
              spacing: 8

              Rectangle {
                width: 26
                height: 26
                radius: 6
                color: "#15ffffff"
                Text {
                  anchors.centerIn: parent
                  text: "‹"
                  color: "white"
                  font.family: "JetBrainsMono Nerd Font"
                  font.pixelSize: 20
                }
                MouseArea {
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: calendarPopup.changeMonth(-1)
                }
              }

              Text {
                width: parent.width - 68
                height: 26
                text: Qt.formatDateTime(calendarPopup.displayedMonth, "MMMM yyyy")
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 14
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
              }

              Rectangle {
                width: 26
                height: 26
                radius: 6
                color: "#15ffffff"
                Text {
                  anchors.centerIn: parent
                  text: "›"
                  color: "white"
                  font.family: "JetBrainsMono Nerd Font"
                  font.pixelSize: 20
                }
                MouseArea {
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: calendarPopup.changeMonth(1)
                }
              }
            }

            Row {
              id: weekdayRow
              width: parent.width
              height: 18
              spacing: 2

              Repeater {
                model: ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]
                Item {
                  required property string modelData
                  width: (weekdayRow.width - 12) / 7
                  height: weekdayRow.height
                  Text {
                    anchors.fill: parent
                    text: modelData
                    color: "white"
                    font.family: "JetBrainsMono Nerd Font"
                    font.bold: true
                    font.pixelSize: 11
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                  }
                }
              }
            }

            Grid {
              id: calendarGrid
              width: parent.width
              height: 6 * 28 + 5 * 2
              columns: 7
              rowSpacing: 2
              columnSpacing: 2

              Repeater {
                model: 42
                Rectangle {
                  required property int index
                  readonly property int dayNumber: index - calendarPopup.firstWeekday + 1
                  readonly property bool inDisplayedMonth:
                    dayNumber >= 1 && dayNumber <= calendarPopup.daysInMonth
                  readonly property bool isToday: inDisplayedMonth
                    && dayNumber === root.currentDate.getDate()
                    && calendarPopup.displayedMonth.getMonth() === root.currentDate.getMonth()
                    && calendarPopup.displayedMonth.getFullYear() === root.currentDate.getFullYear()
                  width: (calendarGrid.width - 12) / 7
                  height: 28
                  radius: 6
                  color: isToday ? "#38ffffff" : "transparent"
                  border.color: isToday ? "#aaffffff" : "transparent"
                  border.width: 1

                  Text {
                    anchors.fill: parent
                    text: parent.inDisplayedMonth ? parent.dayNumber : ""
                    color: "white"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 13
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                  }
                }
              }
            }
          }
        }
      }

      PanelWindow {
        id: controlsGlass
        screen: panel.screen
        WlrLayershell.namespace: "blix-controls-glass"
        anchors { top: true; right: true }
        margins.right: 10
        exclusionMode: ExclusionMode.Ignore
        focusable: false
        color: "transparent"
        property real expansion: controlPopup.visible ? 1 : 0
        property real expandedWidth: panel.activeControl === "system" ? 264 : 190
        Behavior on expandedWidth {
          NumberAnimation { duration: 240; easing.type: Easing.OutCubic }
        }
        property real menuHeight: cardColumn.implicitHeight + 24
        Behavior on expansion {
          NumberAnimation { duration: 300; easing.type: Easing.OutCubic }
        }
        Behavior on menuHeight {
          NumberAnimation { duration: 240; easing.type: Easing.OutCubic }
        }
        // The input mask follows the card, including when the menu is closed.
        implicitWidth: Math.max(264, controlsRow.implicitWidth + 24)
        implicitHeight: Math.min(340, panel.screen.height)
        mask: Region { item: controlsCard }
        Item {
          id: controlsCard
          anchors.right: parent.right
          y: 3
          width: controlsRow.implicitWidth + 24
            + Math.max(0, controlsGlass.expandedWidth - controlsRow.implicitWidth - 24) * controlsGlass.expansion
          height: 30 + controlsGlass.menuHeight * controlsGlass.expansion
          clip: true
          readonly property var selectedButton: panel.activeControl === "system" ? systemControl
            : panel.activeControl === "power" ? powerControl
            : panel.activeControl === "battery" ? batteryControl
            : panel.activeControl === "brightness" ? brightnessControl : volumeControl
          readonly property real tabCenter: controlsRow.x + tabOffset
          property real tabOffset: selectedButton.x + selectedButton.width / 2
          Behavior on tabOffset {
            NumberAnimation { duration: 240; easing.type: Easing.OutCubic }
          }
          // Keep the menu edge flat while joining the selected tab without a seam.
          readonly property string outline: {
            const p = controlsGlass.expansion;
            const inset = 0.5;
            const w = width - 2 * inset, h = height - 2 * inset;
            const center = tabCenter - inset;
            const left = Math.max(0, center - 22) * p;
            const right = w + (Math.min(w, center + 22) - w) * p;
            const r = 12;
            const headerBottom = 30 - 2 * inset;
            const bodyHeight = Math.max(0, h - headerBottom);
            const bottomRadius = Math.min(r, bodyHeight / 2);
            const sr = Math.min(8, (w - right) / 2);
            const sl = Math.min(8, left / 2);
            const bodyRightRadius = Math.min(r, bodyHeight / 2, w - right - sr);
            const bodyLeftRadius = Math.min(r, bodyHeight / 2, left - sl);
            if (p < 0.001)
              return `M ${inset+15} ${inset} H ${w-15+inset} Q ${w+inset} ${inset} ${w+inset} ${15+inset}`
                + ` Q ${w+inset} ${h+inset} ${w-15+inset} ${h+inset} H ${15+inset}`
                + ` Q ${inset} ${h+inset} ${inset} ${15+inset} Q ${inset} ${inset} ${15+inset} ${inset} Z`;
            return `M ${left+r+inset} ${inset} H ${right-r+inset} Q ${right+inset} ${inset} ${right+inset} ${r+inset}`
              + ` V ${headerBottom-sr+inset} Q ${right+inset} ${headerBottom+inset} ${right+sr+inset} ${headerBottom+inset}`
              + ` H ${w-bodyRightRadius+inset} Q ${w+inset} ${headerBottom+inset} ${w+inset} ${headerBottom+bodyRightRadius+inset}`
              + ` V ${h-bottomRadius+inset} Q ${w+inset} ${h+inset} ${w-bottomRadius+inset} ${h+inset}`
              + ` H ${bottomRadius+inset} Q ${inset} ${h+inset} ${inset} ${h-bottomRadius+inset}`
              + ` V ${headerBottom+bodyLeftRadius+inset} Q ${inset} ${headerBottom+inset} ${bodyLeftRadius+inset} ${headerBottom+inset}`
              + ` H ${left-sl+inset} Q ${left+inset} ${headerBottom+inset} ${left+inset} ${headerBottom-sl+inset}`
              + ` V ${r+inset} Q ${left+inset} ${inset} ${left+r+inset} ${inset} Z`;
          }
          Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
              fillColor: "#18141414"
              strokeColor: "#40ffffff"
              strokeWidth: 1
              PathSvg { path: controlsCard.outline }
            }
          }
          Row {
            id: controlsRow
            anchors.right: parent.right
            anchors.rightMargin: 12
            // Keep the icons centered in the fixed-height header as the card expands.
            y: (30 - height) / 2
            spacing: 10

            StatusButton {
              owner: panel
              id: systemControl
              action: "system"
              hint: "System information"
              outline: "M5 3H19Q22 3 22 6V15Q22 18 19 18H14V20H17V22H7V20H10V18H5Q2 18 2 15V6Q2 3 5 3Z"
                + " M5 11H8L10 7L13 12L14 10H19V12H15L13 16L10 11L9 13H5Z"
            }

            StatusButton {
              owner: panel
              id: batteryControl
              action: "battery"
              visible: @has-battery@ && root.battery !== ""
              hint: root.battery + "% · " + root.batteryStatus
              readonly property real level: 4 + 13 * Math.min(1, Math.max(0, Number(root.battery) / 100))
              outline: "M4 5H17Q20 5 20 8V16Q20 19 17 19H4Q1 19 1 16V8Q1 5 4 5Z M21 9Q24 9 24 12Q24 15 21 15Z"
                + (root.batteryStatus === "Charging" ? " M12 6L6 13H10L9 18L15 10H11Z"
                   : ` M${level} 8H17V16H${level}Z`)
            }

            StatusButton {
              owner: panel
              id: volumeControl
              action: "volume"
              readonly property var audio: Pipewire.defaultAudioSink && Pipewire.defaultAudioSink.audio
                ? Pipewire.defaultAudioSink.audio : null
              hint: !audio || audio.muted ? "Muted" : "Volume " + Math.round(audio.volume * 100) + "%"
              outline: "M2 8H6L11 4Q13 3 13 5V19Q13 21 11 20L6 16H2Q1 16 1 15V9Q1 8 2 8Z"
                + (!audio || audio.muted || audio.volume === 0
                   ? " M15 9L17 7L19 10L22 7L24 9L21 12L24 15L22 17L19 14L17 17L15 15L18 12Z"
                   : " M15 9L17 7Q22 12 17 17L15 15Q18 12 15 9Z"
                     + (audio.volume > 0.45 ? " M18 5L20 3Q28 12 20 21L18 19Q25 12 18 5Z" : ""))
              onScrolled: delta => {
                if (audio) audio.volume = Math.max(0, Math.min(1, audio.volume + (delta > 0 ? 0.05 : -0.05)));
              }
            }

            StatusButton {
              owner: panel
              id: brightnessControl
              action: "brightness"
              visible: @has-backlight@ && root.brightness !== "" || root.canSetNightlight
              hint: root.brightness === "" ? "Night light" : "Brightness " + root.brightness + "%"
              outline: "M12 0L14.4 4.6L19.7 2.3L19.3 8L24 9.8L20.4 14L22.5 19L17 19.2L15 24L12 20.6L9 24L7 19.2L1.5 19L3.6 14L0 9.8L4.7 8L4.3 2.3L9.6 4.6Z"
                + " M12 5.5A6.5 6.5 0 1 0 12 18.5A6.5 6.5 0 1 0 12 5.5Z M12 7A5 5 0 1 0 12 17A5 5 0 1 0 12 7Z"
              onScrolled: delta => {
                if (root.canSetBrightness && root.brightness !== "")
                  brightnessProcess.exec(["@brightness-command@", "--class=backlight", "set", delta > 0 ? "5%+" : "5%-"]);
              }
            }

            StatusButton {
              owner: panel
              id: powerControl
              action: "power"
              hint: "Session and power"
              outline: "M10.5 2A1.5 1.5 0 0 1 13.5 2V11A1.5 1.5 0 0 1 10.5 11Z"
                + " M7.5 3.5A10 10 0 1 0 16.5 3.5L15 6.3A7 7 0 1 1 9 6.3Z"
            }
          }

          Column {
            id: cardColumn
            x: parent.width - width - 12
            y: 42 - 10 * (1 - controlsGlass.expansion)
            width: panel.activeControl === "system" ? 240 : 166
            opacity: Math.max(0, (controlsGlass.expansion - 0.25) / 0.75)
            visible: controlsGlass.expansion > 0
            enabled: controlPopup.visible
            spacing: 8

            Column {
              visible: panel.activeControl === "power"
              width: parent.width
              spacing: 3
              Repeater {
                model: root.sessionActions
                delegate: Rectangle {
                  required property var modelData
                  width: cardColumn.width
                  height: 35
                  radius: 10
                  color: actionMouse.containsMouse ? "#30ffffff" : "transparent"
                  Text {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 12
                    text: modelData[1]
                    color: "white"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 14
                  }
                  MouseArea {
                    id: actionMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                      controlPopup.visible = false;
                      const command = '"@control-menu@" ' + modelData[0];
                      Hyprland.dispatch("hl.dsp.exec_cmd(" + JSON.stringify(command) + ")");
                    }
                  }
                }
              }
            }

            Item {
              visible: panel.activeControl === "system"
              width: parent.width
              height: Math.min(280, controlsGlass.height - 60)
              Text {
                text: "SYSTEM"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 12
              }
              Flickable {
                anchors { top: parent.top; topMargin: 24; bottom: parent.bottom; left: parent.left; right: parent.right }
                contentHeight: statsColumn.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { }
                Column {
                  id: statsColumn
                  width: parent.width - 8
                  spacing: 6
                  Repeater {
                    model: panel.systemStats.rows
                    Row {
                      required property var modelData
                      width: statsColumn.width
                      height: 18
                      Text {
                        width: parent.width * 0.46
                        text: modelData.label
                        elide: Text.ElideRight
                        color: "white"
                        font.family: "JetBrainsMono Nerd Font"
                        font.bold: true
                        style: Text.Outline
                        styleColor: "#47ffffff"
                        font.pixelSize: 12
                      }
                      Text {
                        width: parent.width * 0.54
                        text: modelData.value
                        horizontalAlignment: Text.AlignRight
                        color: "white"
                        font.family: "JetBrainsMono Nerd Font"
                        font.pixelSize: 12
                      }
                    }
                  }
                  Text {
                    visible: panel.systemStats.rows.length === 0
                    text: "Reading sensors…"
                    color: "white"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 12
                  }
                }
              }
            }

            Item {
              visible: panel.activeControl === "battery" && root.battery !== ""
              width: parent.width
              height: root.profileButtons.length ? 58 + modeColumn.implicitHeight : 52

              Text {
                text: "BATTERY"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 12
              }
              Text {
                anchors.right: parent.right
                text: root.battery + "%"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 14
              }
              Rectangle {
                y: 22
                width: parent.width
                height: 6
                radius: 3
                color: "#38ffffff"
                Rectangle {
                  width: Math.max(0, Math.min(1, Number(root.battery) / 100)) * parent.width
                  height: parent.height
                  radius: 3
                  color: "white"
                }
              }
              Text {
                y: 34
                width: parent.width
                text: root.batteryEta
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.pixelSize: 12
                elide: Text.ElideRight
              }
              Column {
                id: modeColumn
                y: 54
                width: parent.width
                spacing: 4
                Repeater {
                  model: root.profileButtons
                  Rectangle {
                    required property var modelData
                    width: modeColumn.width
                    height: 24
                    radius: 6
                    color: root.powerMode === modelData.value ? "#38ffffff" : "#15ffffff"
                    border.color: root.powerMode === modelData.value ? "#aaffffff" : "#33ffffff"
                    border.width: 1
                    Text {
                      anchors.left: parent.left
                      anchors.leftMargin: 8
                      anchors.verticalCenter: parent.verticalCenter
                      text: modelData.label
                      color: "white"
                      font.family: "JetBrainsMono Nerd Font"
                      font.bold: true
                      font.pixelSize: 12
                    }
                    MouseArea {
                      anchors.fill: parent
                      cursorShape: Qt.PointingHandCursor
                      onClicked: powerModeSetProcess.exec([
                        root.settingsCommand, "power-mode", modelData.value])
                    }
                  }
                }
              }
            }

            Item {
              visible: panel.activeControl === "volume"
              width: parent.width
              height: 62
              Text {
                text: "VOLUME"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 12
              }
              Text {
                anchors.right: muteButton.left
                anchors.rightMargin: 7
                text: volumeControl.audio ? Math.round(volumeControl.audio.volume * 100) + "%" : "--"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 14
              }
              Rectangle {
                id: muteButton
                anchors.right: parent.right
                y: -3
                width: 46
                height: 23
                radius: 6
                color: volumeControl.audio && volumeControl.audio.muted ? "#42ffffff" : "#18ffffff"
                Text {
                  anchors.centerIn: parent
                  text: volumeControl.audio && volumeControl.audio.muted ? "MUTED" : "MUTE"
                  color: "white"
                  font.family: "JetBrainsMono Nerd Font"
                  font.bold: true
                  font.pixelSize: 11
                }
                MouseArea {
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: if (volumeControl.audio) volumeControl.audio.muted = !volumeControl.audio.muted
                }
              }
              Slider {
                id: volumeSlider
                y: 27
                width: parent.width
                height: 28
                from: 0
                to: 100
                enabled: volumeControl.audio !== null
                value: volumeControl.audio ? volumeControl.audio.volume * 100 : 0
                onMoved: if (volumeControl.audio) volumeControl.audio.volume = value / 100
                background: Rectangle {
                  x: volumeSlider.leftPadding
                  y: volumeSlider.topPadding + volumeSlider.availableHeight / 2 - 3
                  width: volumeSlider.availableWidth
                  height: 6
                  radius: 3
                  color: "#38ffffff"
                  Rectangle {
                    width: volumeSlider.visualPosition * parent.width
                    height: parent.height
                    radius: 3
                    color: "white"
                  }
                }
                handle: Rectangle {
                  x: volumeSlider.leftPadding + volumeSlider.visualPosition * (volumeSlider.availableWidth - width)
                  y: volumeSlider.topPadding + volumeSlider.availableHeight / 2 - height / 2
                  width: 16
                  height: 16
                  radius: 8
                  color: "white"
                  border.color: "white"
                }
              }
            }

            Item {
              visible: panel.activeControl === "brightness" && (root.brightness !== "" || root.canSetNightlight)
              width: parent.width
              height: root.brightness !== "" && root.canSetNightlight ? 128 : 62
              Text {
                visible: @has-backlight@ && root.brightness !== ""
                text: "BRIGHTNESS"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 12
              }
              Text {
                visible: @has-backlight@ && root.brightness !== ""
                anchors.right: parent.right
                text: root.brightness + "%"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 14
              }
              Slider {
                id: brightnessSlider
                visible: @has-backlight@ && root.brightness !== ""
                enabled: root.canSetBrightness
                y: 27
                width: parent.width
                height: 28
                from: 1
                to: 100
                value: Number(root.brightness)
                onMoved: {
                  root.brightness = Math.round(value).toString();
                  brightnessProcess.exec(["@brightness-command@", "--class=backlight",
                    "--min-value=1", "set", root.brightness + "%"]);
                }
                background: Rectangle {
                  x: brightnessSlider.leftPadding
                  y: brightnessSlider.topPadding + brightnessSlider.availableHeight / 2 - 3
                  width: brightnessSlider.availableWidth
                  height: 6
                  radius: 3
                  color: "#38ffffff"
                  Rectangle {
                    width: brightnessSlider.visualPosition * parent.width
                    height: parent.height
                    radius: 3
                    color: "white"
                  }
                }
                handle: Rectangle {
                  x: brightnessSlider.leftPadding + brightnessSlider.visualPosition * (brightnessSlider.availableWidth - width)
                  y: brightnessSlider.topPadding + brightnessSlider.availableHeight / 2 - height / 2
                  width: 16
                  height: 16
                  radius: 8
                  color: "white"
                  border.color: "white"
                }
              }
              Text {
                visible: root.canSetNightlight
                y: root.brightness !== "" ? 66 : 0
                text: "NIGHT LIGHT"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 12
              }
              Text {
                visible: root.canSetNightlight
                y: root.brightness !== "" ? 66 : 0
                anchors.right: parent.right
                text: root.nightlightLevel === 0 ? "OFF" : root.nightlightLevel + "%"
                color: "white"
                font.family: "JetBrainsMono Nerd Font"
                font.bold: true
                font.pixelSize: 14
              }
              Slider {
                id: nightlightSlider
                visible: root.canSetNightlight
                y: root.brightness !== "" ? 93 : 27
                width: parent.width
                height: 28
                from: 0
                to: 100
                value: root.nightlightLevel
                onMoved: {
                  root.nightlightLevel = Math.round(value);
                  nightlightDebounce.restart();
                }
                background: Rectangle {
                  x: nightlightSlider.leftPadding
                  y: nightlightSlider.topPadding + nightlightSlider.availableHeight / 2 - 3
                  width: nightlightSlider.availableWidth
                  height: 6
                  radius: 3
                  color: "#38ffffff"
                  Rectangle {
                    width: nightlightSlider.visualPosition * parent.width
                    height: parent.height
                    radius: 3
                    color: "white"
                  }
                }
                handle: Rectangle {
                  x: nightlightSlider.leftPadding + nightlightSlider.visualPosition * (nightlightSlider.availableWidth - width)
                  y: nightlightSlider.topPadding + nightlightSlider.availableHeight / 2 - height / 2
                  width: 16
                  height: 16
                  radius: 8
                  color: "white"
                  border.color: "white"
                }
              }
            }
          }
        }
      }

      Scope {
        id: controlPopup
        property bool visible: false
      }

      Scope {
        id: calendarPopup
        property bool visible: false
        property var displayedMonth: {
          const now = new Date();
          return new Date(now.getFullYear(), now.getMonth(), 1);
        }
        readonly property int daysInMonth: new Date(
          displayedMonth.getFullYear(), displayedMonth.getMonth() + 1, 0).getDate()
        readonly property int firstWeekday: displayedMonth.getDay()

        function changeMonth(offset) {
          displayedMonth = new Date(
            displayedMonth.getFullYear(), displayedMonth.getMonth() + offset, 1);
        }

      }
    }
  }
}
