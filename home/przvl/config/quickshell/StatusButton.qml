import QtQuick
import QtQuick.Controls
import QtQuick.Shapes

Item {
  id: control
  required property var owner
  required property string action
  required property string outline
  property string hint: action
  signal scrolled(int delta)
  width: 25
  height: 25
  Shape {
    anchors.centerIn: parent
    width: 24
    height: 24
    scale: hit.pressed ? 0.72 : hit.containsMouse ? 0.91 : 0.81
    Behavior on scale { NumberAnimation { duration: 110 } }
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      fillColor: "white"
      strokeWidth: -1
      fillRule: ShapePath.OddEvenFill
      PathSvg { path: control.outline }
    }
  }
  ToolTip.visible: hit.containsMouse && !owner.menuOpen
  ToolTip.delay: 650
  ToolTip.text: hint
  MouseArea {
    id: hit
    anchors.fill: parent
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: {
      owner.toggleControl(control.action);
    }
    onWheel: wheel => control.scrolled(wheel.angleDelta.y)
  }
}
