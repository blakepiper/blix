import QtQuick
import QtQuick.Controls

Item {
  property bool active: false
  property var audio: null
  visible: active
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
    text: audio ? Math.round(audio.volume * 100) + "%" : "--"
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
    color: audio && audio.muted ? "#42ffffff" : "#18ffffff"
    Text {
      anchors.centerIn: parent
      text: audio && audio.muted ? "MUTED" : "MUTE"
      color: "white"
      font.family: "JetBrainsMono Nerd Font"
      font.bold: true
      font.pixelSize: 11
    }
    MouseArea {
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: if (audio) audio.muted = !audio.muted
    }
  }
  Slider {
    id: volumeSlider
    y: 27
    width: parent.width
    height: 28
    from: 0
    to: 100
    enabled: audio !== null
    value: audio ? audio.volume * 100 : 0
    onMoved: if (audio) audio.volume = value / 100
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
