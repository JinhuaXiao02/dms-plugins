import QtQuick
import QtQuick.Controls as Controls

Rectangle {
    id: button

    property bool vertical: false
    property int thickness: 26
    property int clients: 0
    property bool busy: false
    property string connectionId: ""
    signal stopRequested(string expected)

    readonly property int size: Math.max(18, Math.min(32, thickness))
    readonly property string hint: "断开当前远程连接，保留服务（" + clients + " 个连接）"
    implicitWidth: vertical ? size : Math.round(size * 2.05)
    implicitHeight: vertical ? Math.round(size * 2.05) : size
    radius: size / 2
    color: hit.pressed ? "#ad3400" : hit.containsMouse ? "#d94a00" : "#ef6400"
    enabled: clients > 0 && !busy
    opacity: busy ? 0.65 : 1
    Accessible.role: Accessible.Button
    Accessible.name: hint
    Accessible.onPressAction: if (button.enabled) button.stopRequested(button.connectionId)
    Controls.ToolTip.visible: hit.containsMouse && button.enabled
    Controls.ToolTip.delay: 350
    Controls.ToolTip.text: hint

    // Same affordance on vertical bars, with the screen above the stop square.
    Grid {
        anchors.centerIn: parent
        columns: button.vertical ? 1 : 2
        spacing: Math.round(button.size * 0.16)
        horizontalItemAlignment: Grid.AlignHCenter
        verticalItemAlignment: Grid.AlignVCenter
        Canvas {
            id: screenIcon
            width: Math.round(button.size * 0.68)
            height: width
            onPaint: {
                const ctx = getContext("2d");
                ctx.reset();
                ctx.scale(width / 20, height / 20);
                ctx.strokeStyle = "white";
                ctx.lineWidth = 1.7;
                ctx.lineJoin = "round";
                ctx.lineCap = "round";
                ctx.beginPath();
                ctx.roundedRect(1.5, 2.5, 17, 12, 1.8, 1.8);
                ctx.moveTo(10, 15);
                ctx.lineTo(10, 17.5);
                ctx.moveTo(6, 17.5);
                ctx.lineTo(14, 17.5);
                ctx.moveTo(5.4, 11.2);
                ctx.quadraticCurveTo(6.8, 7.4, 13.7, 7.4);
                ctx.moveTo(11.7, 5.3);
                ctx.lineTo(14, 7.4);
                ctx.lineTo(11.7, 9.8);
                ctx.stroke();
            }
        }
        Rectangle {
            width: Math.round(button.size * 0.4)
            height: width
            radius: 1
            color: "white"
        }
    }

    // Do not use pillClickAction: DMS can invoke that action on hover.
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton
        property string pressedConnection: ""
        onPressed: pressedConnection = button.connectionId
        onClicked: button.stopRequested(pressedConnection)
    }
}
