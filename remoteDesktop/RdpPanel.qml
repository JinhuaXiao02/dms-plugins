import QtQuick
import Quickshell
import qs.Common
import qs.Services
import qs.DCommon.Widgets
import qs.Modules.ControlCenter.Widgets

Column {
    id: root
    spacing: Theme.spacingS
    readonly property var info: RdpService.state
    readonly property bool usable: RdpService.available && !RdpService.busy
    property bool registered: false
    function register(active) {
        if (registered === active) return;
        registered = active;
        RdpService.visiblePanels += active ? 1 : -1;
    }
    Component.onCompleted: register(visible)
    onVisibleChanged: register(visible)
    Component.onDestruction: register(false)

    CcToggleRow {
        width: parent.width
        iconName: "desktop_windows"
        iconColor: RdpService.running ? Theme.primary : Theme.surfaceText
        text: I18n.trFor("remoteDesktop", "Remote Desktop")
        description: "Lamco RDP  ·  " + RdpService.summary
        checked: RdpService.running
        enabled: root.usable && !root.info.socket
        onToggled: RdpService.toggle()
    }
    CcToggleRow {
        width: parent.width
        iconName: "power_settings_new"
        text: I18n.trFor("remoteDesktop", "Start at login")
        description: I18n.trFor("remoteDesktop", "Applies next login. Current service state is unchanged.")
        checked: !!root.info.autostart
        enabled: root.usable && !root.info.socket
        onToggled: value => RdpService.request(value ? "enable" : "disable")
    }
    CcToggleRow {
        width: parent.width
        iconName: "lock"
        text: I18n.trFor("remoteDesktop", "Lock after disconnect")
        description: I18n.trFor("remoteDesktop", "Lock when the last signed-in client leaves, even with privacy mode off")
        visible: !!root.info.privacy?.managed
        checked: !!root.info.autoLock
        enabled: root.usable
        onToggled: value => RdpService.request(value ? "lock-on" : "lock-off")
    }
    CcToggleRow {
        width: parent.width
        iconName: "privacy_tip"
        text: I18n.trFor("remoteDesktop", "Privacy mode · Experimental")
        description: !root.info.privacy?.ready ? I18n.trFor("remoteDesktop", "Install the Niri privacy patch and sign in again")
                   : root.info.privacy?.mode === "preview" ? I18n.trFor("remoteDesktop", "Preview · Restoring in 5 seconds")
                   : root.info.privacy?.mode === "temporary" ? I18n.trFor("remoteDesktop", "This connection only. Previous settings will return on disconnect.")
                   : root.info.privacy?.localControl && root.info.privacy?.mode === "watch" ? (root.info.privacy?.masked ? I18n.trFor("remoteDesktop", "Display power-off and input protection requested") : I18n.trFor("remoteDesktop", "Turn off displays and pause local input on remote sign-in"))
                   : root.info.privacy?.masked ? I18n.trFor("remoteDesktop", "Local displays masked")
                   : root.info.privacy?.mode === "watch" ? I18n.trFor("remoteDesktop", "Mask local displays while connected")
                   : I18n.trFor("remoteDesktop", "Off by default for each login")
        checked: root.info.privacy?.mode === "watch"
        enabled: root.usable && !!root.info.privacy?.ready && root.info.privacy?.mode !== "preview"
        onToggled: value => RdpService.request(value ? "privacy-on" : "privacy-off")
    }
    Row {
        width: parent.width
        visible: !!root.info.privacy?.managed
        spacing: Theme.spacingS
        StyledText {
            width: parent.width - preview.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            text: root.info.privacy?.error || (root.info.privacy?.localControl
                ? I18n.trFor("remoteDesktop", "Pauses local keyboard, mouse and touchpad input. Press Ctrl+Alt+Esc to regain control and disconnect the client. The server stays available.")
                : I18n.trFor("remoteDesktop", "Ctrl+Alt+Esc disconnects the current client and keeps the server available."))
            color: root.info.privacy?.error ? Theme.error : Theme.surfaceVariantText
            font.pixelSize: Theme.fontSizeSmall
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
        }
        DActionButton {
            id: preview
            visible: !!root.info.privacy?.ready
            iconName: "visibility"
            iconColor: Theme.primary
            iconSize: Theme.iconSizeSmall
            buttonSize: Theme.buttonHeightXS
            tooltipText: I18n.trFor("remoteDesktop", "Preview privacy mode for 5 seconds without locking")
            enabled: root.usable && root.info.privacy?.mode === "off" && !root.info.privacy?.masked && !RdpService.sharing
            onClicked: RdpService.request("privacy-preview")
        }
    }
    StyledText {
        width: parent.width
        visible: text.length > 0
        text: RdpService.problem || (root.info.socket ? I18n.trFor("remoteDesktop", "Socket activation is enabled. Check the Lamco socket.")
             : root.info.available === false ? I18n.trFor("remoteDesktop", "Lamco user service not found. Install the native lamco-rdp-server package.")
             : RdpService.confirming ? I18n.trFor("remoteDesktop", "Stopping may disconnect the client. Click again to confirm.") : "")
        color: Theme.error
        font.pixelSize: Theme.fontSizeSmall
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
    }
    Row {
        width: parent.width
        spacing: Theme.spacingS
        StyledText {
            width: parent.width - reload.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            font.pixelSize: Theme.fontSizeSmall
            font.weight: Font.Medium
            color: Theme.surfaceVariantText
            text: root.info.listening ? I18n.trFor("remoteDesktop", "Connect to  ·  ") + (root.info.listen.startsWith("*:") ? I18n.trFor("remoteDesktop", "Listening on all interfaces") : root.info.listen)
                : RdpService.running ? I18n.trFor("remoteDesktop", "Listening at  ·  ") + (root.info.listen || I18n.trFor("remoteDesktop", "Unavailable")) : I18n.trFor("remoteDesktop", "Service stopped")
            elide: Text.ElideRight
        }
        DActionButton {
            id: reload
            iconName: "refresh"
            iconSize: Theme.iconSizeSmall
            buttonSize: Theme.buttonHeightXS
            iconColor: Theme.surfaceVariantText
            tooltipText: I18n.trFor("remoteDesktop", "Refresh status")
            onClicked: RdpService.request("status")
        }
    }
    Repeater {
        model: root.info.endpoints || []
        delegate: CcListRow {
            id: endpoint
            required property var modelData
            width: root.width
            iconName: modelData.label === "Tailscale" ? "device_hub" : "lan"
            title: modelData.value
            subtitle: modelData.label
            clickable: true
            function copyAddress() {
                Quickshell.clipboardText = modelData.value;
                ToastService.showInfo(I18n.trFor("remoteDesktop", "Address copied"), modelData.label);
            }
            onClicked: copyAddress()
            DActionButton {
                anchors.verticalCenter: parent.verticalCenter
                buttonSize: Theme.buttonHeightXS
                iconName: "content_copy"
                iconSize: Theme.iconSizeSmall
                iconColor: Theme.surfaceText
                tooltipText: I18n.trFor("remoteDesktop", "Copy address")
                onClicked: endpoint.copyAddress()
            }
        }
    }
}
