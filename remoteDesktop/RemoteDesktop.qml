import QtQuick
import qs.Modules.Plugins
import "ui"

PluginComponent {
    id: root
    pluginId: "remoteDesktop"
    readonly property bool showDisconnect: RdpService.sharing
    Component.onCompleted: setVisibilityOverride(showDisconnect)
    onShowDisconnectChanged: setVisibilityOverride(showDisconnect)
    horizontalBarPill: disconnectPill
    verticalBarPill: disconnectPill

    Component {
        id: disconnectPill
        StopSharingButton {
            vertical: root.isVertical
            thickness: root.widgetThickness
            clients: RdpService.state.clients ?? 0
            connectionId: RdpService.state.connection ?? ""
            busy: RdpService.busy
            onStopRequested: expected => RdpService.disconnectCurrent(expected)
        }
    }

    ccWidgetIcon: "desktop_windows"
    ccWidgetPrimaryText: "远程桌面"
    ccWidgetSecondaryText: RdpService.summary
    ccWidgetIsActive: RdpService.running
    onCcWidgetToggled: RdpService.toggle()
    onCcWidgetExpanded: RdpService.request("status")
    ccDetailHeight: 270 + (RdpService.state.privacy?.managed ? 116 : 0) + Math.min(3, RdpService.state.endpoints?.length ?? 0) * 72
        + (RdpService.problem || RdpService.confirming || RdpService.state.socket || !RdpService.available ? 48 : 0)
    ccDetailContent: Component {
        Flickable {
            contentWidth: width
            contentHeight: details.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            RdpPanel {
                id: details
                width: parent.width
            }
        }
    }
}
