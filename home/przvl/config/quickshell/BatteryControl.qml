import QtQuick

Item {
  property bool active: false
  property string battery: ""
  property string batteryEta: ""
  property var profileButtons: []
  property string powerMode: ""
  signal setPowerMode(string value)
  visible: active && battery !== ""
  width: parent.width
  height: profileButtons.length ? 58 + modeColumn.implicitHeight : 52

  Text {
    text: "BATTERY"
    color: "white"
    font.family: "JetBrainsMono Nerd Font"
    font.bold: true
    font.pixelSize: 12
  }
  Text {
    anchors.right: parent.right
    text: battery + "%"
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
      width: Math.max(0, Math.min(1, Number(battery) / 100)) * parent.width
      height: parent.height
      radius: 3
      color: "white"
    }
  }
  Text {
    y: 34
    width: parent.width
    text: batteryEta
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
      model: profileButtons
      Rectangle {
        required property var modelData
        width: modeColumn.width
        height: 24
        radius: 6
        color: powerMode === modelData.value ? "#38ffffff" : "#15ffffff"
        border.color: powerMode === modelData.value ? "#aaffffff" : "#33ffffff"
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
          onClicked: setPowerMode(modelData.value)
        }
      }
    }
  }
}
