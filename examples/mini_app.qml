import QtQuick
import QtQuick.Controls

Item {
    id: root
    width: 400
    height: 300

    property int clickCount: 0

    Rectangle {
        anchors.fill: parent
        color: "#2b2b2b"
    }

    Column {
        anchors.centerIn: parent
        spacing: 20

        Text {
            objectName: "statusText"
            text: "Clicks: " + root.clickCount
            color: "white"
            font.pixelSize: 18
            anchors.horizontalCenter: parent.horizontalCenter
        }

        Button {
            objectName: "clickBtn"
            text: "Click Me"
            onClicked: {
                root.clickCount += 1
            }
        }

        TextField {
            objectName: "inputField"
            placeholderText: "Type here..."
            width: 200
        }

        Rectangle {
            objectName: "colorBox"
            width: 100
            height: 50
            color: "#00ff00"
            radius: 4

            Text {
                anchors.centerIn: parent
                text: "Color Box"
                color: "black"
            }
        }
    }
}
