import QtQuick
import QtQuick.Controls

Item {
  property bool active: false
  property var systemStats: ({ rows: [] })
  property int availableHeight: 0
  visible: active
  width: parent.width
  height: Math.min(280, availableHeight - 60)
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
        model: systemStats.rows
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
        visible: systemStats.rows.length === 0
        text: "Reading sensors…"
        color: "white"
        font.family: "JetBrainsMono Nerd Font"
        font.pixelSize: 12
      }
    }
  }
}
