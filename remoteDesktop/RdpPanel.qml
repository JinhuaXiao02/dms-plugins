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
        text: "远程桌面"
        description: "Lamco RDP  ·  " + RdpService.summary
        checked: RdpService.running
        enabled: root.usable && !root.info.socket
        onToggled: RdpService.toggle()
    }
    CcToggleRow {
        width: parent.width
        iconName: "power_settings_new"
        text: "登录后自动启动"
        description: "仅影响下次登录，不改变当前服务状态"
        checked: !!root.info.autostart
        enabled: root.usable && !root.info.socket
        onToggled: value => RdpService.request(value ? "enable" : "disable")
    }
    CcToggleRow {
        width: parent.width
        iconName: "lock"
        text: "远程结束后自动锁屏"
        description: "最后一个已登录的客户端断开时锁屏，独立于防窥"
        visible: !!root.info.privacy?.managed
        checked: !!root.info.autoLock
        enabled: root.usable
        onToggled: value => RdpService.request(value ? "lock-on" : "lock-off")
    }
    CcToggleRow {
        width: parent.width
        iconName: "privacy_tip"
        text: "远程防窥 · 实验"
        description: !root.info.privacy?.ready ? "可选功能，需安装 Niri 防窥补丁并重新登录"
                   : root.info.privacy?.mode === "preview" ? "防窥预览中，5 秒后恢复"
                   : root.info.privacy?.mode === "temporary" ? "仅遮挡本次连接，断开后恢复原设置"
                   : root.info.privacy?.localControl && root.info.privacy?.mode === "watch" ? (root.info.privacy?.masked ? "已请求关屏和本机输入保护" : "远程登录后关屏并暂停本机键鼠")
                   : root.info.privacy?.masked ? "本机纯黑遮挡中"
                   : root.info.privacy?.mode === "watch" ? "连接后本机显示纯黑，远端正常操作"
                   : "只对本次登录有效，默认关闭"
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
                ? "本次登录有效。防窥时暂停本机键鼠和触控板。按 Ctrl+Alt+Esc 恢复输入并断开当前连接，保留监听。"
                : "Ctrl+Alt+Esc 只断开当前连接，保留远程监听。")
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
            tooltipText: "本机防窥预览 5 秒，不触发锁屏"
            enabled: root.usable && root.info.privacy?.mode === "off" && !root.info.privacy?.masked && !RdpService.sharing
            onClicked: RdpService.request("privacy-preview")
        }
    }
    StyledText {
        width: parent.width
        visible: text.length > 0
        text: RdpService.problem || (root.info.socket ? "已启用按需启动，请先检查 Lamco socket。"
             : root.info.available === false ? "未找到 Lamco RDP 用户服务，请安装原生版 lamco-rdp-server。"
             : RdpService.confirming ? "关闭可能断开当前连接。请再次点击确认。" : "")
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
            text: root.info.listening ? "连接地址  ·  " + (root.info.listen.startsWith("*:") ? "监听所有接口" : root.info.listen)
                : RdpService.running ? "监听地址  ·  " + (root.info.listen || "暂不可用") : "服务未开启"
            elide: Text.ElideRight
        }
        DActionButton {
            id: reload
            iconName: "refresh"
            iconSize: Theme.iconSizeSmall
            buttonSize: Theme.buttonHeightXS
            iconColor: Theme.surfaceVariantText
            tooltipText: "刷新状态"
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
                ToastService.showInfo("已复制连接地址", modelData.label);
            }
            onClicked: copyAddress()
            DActionButton {
                anchors.verticalCenter: parent.verticalCenter
                buttonSize: Theme.buttonHeightXS
                iconName: "content_copy"
                iconSize: Theme.iconSizeSmall
                iconColor: Theme.surfaceText
                tooltipText: "复制连接地址"
                onClicked: endpoint.copyAddress()
            }
        }
    }
}
