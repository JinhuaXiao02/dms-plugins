import QtQuick
import QtTest
import "../../remoteDesktop/ui"

TestCase {
    name: "StopSharing"
    when: windowShown
    width: 240
    height: 150
    visible: true

    StopSharingButton {
        id: pill
        x: 30
        y: 30
        clients: 1
        connectionId: "first"
    }
    SignalSpy {
        id: stop
        target: pill
        signalName: "stopRequested"
    }
    function test_clickOnly() {
        verify(pill.width > pill.height)
        mouseMove(pill, 12, 12)
        wait(420)
        mouseClick(pill, 12, 12, Qt.RightButton)
        compare(stop.count, 0)
        mousePress(pill, 12, 12, Qt.LeftButton)
        pill.connectionId = "replacement"
        mouseRelease(pill, 12, 12, Qt.LeftButton)
        compare(stop.count, 1)
        compare(stop.signalArguments[0][0], "first")
        pill.busy = true
        mouseClick(pill, 12, 12, Qt.LeftButton)
        compare(stop.count, 1)
        pill.busy = false
        pill.vertical = true
        verify(pill.height > pill.width)
        mouseClick(pill, 12, 12, Qt.LeftButton)
        compare(stop.count, 2)
        pill.clients = 0
        mouseClick(pill, 12, 12, Qt.LeftButton)
        compare(stop.count, 2)
    }
}
