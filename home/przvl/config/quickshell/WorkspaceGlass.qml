import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland

PanelWindow {
  id: workspaceGlass
  required property var targetScreen
  property int barHeight: 36
  property int panelWidth: 0
  property int currentWorkspaceId: 0
  property var workspaces: []
  signal workspaceActivated()
  screen: targetScreen
  WlrLayershell.namespace: "blix-workspace-glass"
  anchors { top: true; left: true }
  margins.left: 10
  exclusionMode: ExclusionMode.Ignore
  focusable: false
  color: "transparent"
  implicitWidth: Math.ceil(capsule.width)
  implicitHeight: barHeight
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
      width: Math.min(contentWidth, Math.max(32, panelWidth / 2 - 60))
      height: 26
      orientation: ListView.Horizontal
      spacing: 3
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      model: workspaces
      delegate: Rectangle {
        id: workspaceButton
        required property var modelData
        readonly property int workspaceId: modelData.id
        readonly property string workspaceName: modelData.name || String(workspaceId)
        required property int index
        function revealFocused() {
          if (workspaceId === currentWorkspaceId)
            workspaceList.positionViewAtIndex(index, ListView.Contain);
        }
        Component.onCompleted: Qt.callLater(revealFocused)
        Connections {
          target: workspaceGlass
          function onCurrentWorkspaceIdChanged() { workspaceButton.revealFocused(); }
        }
        width: Math.max(28, workspaceLabel.implicitWidth + 16)
        height: 26
        color: "transparent"
        Text {
          id: workspaceLabel
          anchors.centerIn: parent
          text: workspaceButton.workspaceName
          color: workspaceButton.workspaceId === currentWorkspaceId ? "#ffffff" : workspaceMouse.containsMouse ? "#c0caf5" : "#77819d"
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
            workspaceGlass.workspaceActivated();
            workspaceButton.modelData.activate();
          }
        }
      }
    }
  }
}
