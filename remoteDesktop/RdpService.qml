pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io
import qs.Services

Singleton {
    id: root
    property var state: ({})
    property string problem: ""
    property string operation: ""
    property string queued: ""
    property string queuedConnection: ""
    property int visiblePanels: 0
    readonly property bool watching: visiblePanels > 0 || PopoutService.islandControlCenterOpen || (PopoutService.controlCenterPopout?.shouldBeVisible ?? false)
    readonly property bool busy: (operation !== "" && operation !== "status") || queued !== "" || !!state.pending
    readonly property bool available: !!state.available
    readonly property bool running: !!state.running
    readonly property bool sharing: running && state.clients > 0
    readonly property bool confirming: confirmation.running
    readonly property string summary: {
        if (operation === "disconnect" || queued === "disconnect") return "正在断开连接…";
        if (busy) return "正在切换…";
        if (state.privacy?.mode === "preview") return "防窥预览中";
        if (state.privacy?.error) return "请检查远程保护";
        if (state.privacy?.masked) return "本机已请求遮挡";
        if (confirming) return "再次点击确认关闭";
        if (problem && state.available === undefined) return "读取失败";
        if (state.available === undefined) return "正在检查…";
        if (!available) return "未安装 Lamco";
        if (state.socket && !running) return "按需启动";
        if (state.failed) return "服务异常";
        if (!running) return "已关闭";
        if (!state.listening) return "未检测到监听";
        return state.clients > 0 ? state.clients + " 个连接" : "已开启";
    }

    function disconnectCurrent(expected) {
        if (!sharing || busy) return;
        if (!expected || expected !== state.connection) {
            ToastService.showWarning("未断开远程连接", problem || "连接已变化，请重试");
            request("status");
            return;
        }
        confirmation.stop();
        request("disconnect", expected);
    }

    function request(action, expected = "") {
        if (worker.running || operation) {
            if (action !== "status" && operation === "status") {
                queued = action;
                queuedConnection = expected;
            } else if (action === "status" && !queued) queued = "status";
            return;
        }
        const dir = PluginService.getPluginPath("remoteDesktop");
        if (!dir) return;
        operation = action;
        const args = ["python3", "-IB", dir + "/rdp.py", action];
        if (action === "disconnect") args.push(expected);
        worker.command = args;
        worker.running = true;
    }

    function toggle() {
        if (busy) return;
        if (!available || state.socket) {
            ToastService.showWarning("远程桌面", state.socket ? "已启用按需启动，请先检查 Lamco socket" : "请检查 Lamco RDP 用户服务");
            request("status");
            return;
        }
        const action = running ? (confirming ? "confirm-stop" : "stop") : "start";
        confirmation.stop();
        request(action);
    }

    function finish(result) {
        const action = operation;
        operation = "";
        problem = result.error || result.warning || "";
        if (result.available !== undefined) state = result;
        if (!running) confirmation.stop();
        if (result.confirm) {
            confirmation.restart();
            ToastService.showWarning("关闭可能中断远程连接", "请在 8 秒内再次点击确认");
        } else if (action === "disconnect") {
            if (result.error) ToastService.showError("未能断开远程连接", result.error);
            else if (result.warning) ToastService.showWarning("远程桌面", result.warning);
            else {
                ToastService.showInfo("已断开当前连接", "远程桌面仍允许新连接");
                reconnectWatch.restart();
            }
        } else if (action === "lock-on" || action === "lock-off") {
            if (problem) ToastService.showError("远程结束后自动锁屏", problem);
            else ToastService.showInfo("远程结束后自动锁屏", result.autoLock ? "已开启" : "已关闭");
        } else if (action.startsWith("privacy-")) {
            if (problem) ToastService.showError("远程防窥", problem);
            else if (action !== "privacy-preview")
                ToastService.showInfo("远程防窥", action === "privacy-on"
                    ? "本次登录启用。连接后请先核对实体屏幕。" : "已关闭实验模式");
        } else if (action !== "status") {
            if (problem) ToastService.showError("远程桌面", problem);
            else ToastService.showInfo("远程桌面", action === "enable" || action === "disable"
                ? (state.autostart ? "已开启登录自启" : "已取消登录自启") : (running ? "服务已启动" : "服务已停止"));
        }
        const next = queued;
        const expected = queuedConnection;
        queued = "";
        queuedConnection = "";
        if (next) Qt.callLater(() => root.request(next, expected));
        else if (action !== "status") settle.restart();
    }

    // A fresh login is distinct from a failed disconnect. Report it once,
    // without assuming who initiated it or disconnecting it automatically.
    onSharingChanged: {
        if (sharing && reconnectWatch.running) {
            reconnectWatch.stop();
            ToastService.showWarning("远程桌面", "断开后检测到新连接，客户端可能已自动重连");
        }
    }
    Timer {
        id: reconnectWatch
        interval: 20000
    }
    onWatchingChanged: {
        if (watching) request("status");
        else confirmation.stop();
    }
    Component.onCompleted: request("status")
    Timer {
        id: confirmation
        interval: 8000
    }
    Timer {
        id: settle
        interval: 800
        onTriggered: root.request("status")
    }
    // Signals are hints only. Re-read the server's actual count after bursts
    // and on owner changes. Never activate Lamco just to show the indicator.
    Process {
        id: monitor
        running: true
        command: ["gdbus", "monitor", "--session", "--dest", "io.lamco.RdpServer",
                  "--object-path", "/io/lamco/RdpServer"]
        stdout: SplitParser {
            onRead: line => {
                if (line.includes("ClientConnected") || line.includes("ClientDisconnected")
                    || line.includes("ServerStateChanged") || line.includes("ActiveConnections")
                    || line.includes("io.lamco.RdpServer is ") || line.includes("io.lamco.RdpServer does "))
                    refresh.restart();
            }
        }
    }
    Timer {
        id: refresh
        interval: 120
        onTriggered: root.request("status")
    }
    Timer {
        interval: root.state.privacy?.mode === "preview" ? 900 : root.watching || root.sharing || !monitor.running ? 4000 : 20000
        running: true
        repeat: true
        onTriggered: {
            if (!root.operation) root.request("status");
        }
    }
    Process {
        id: worker
        stdout: StdioCollector { id: output }
        onExited: code => {
            let result;
            try {
                result = JSON.parse(output.text);
            } catch (_) {
                result = {error: "无法读取服务状态，请检查 Python 3 和 systemd"};
            }
            root.finish(result);
        }
    }
}
