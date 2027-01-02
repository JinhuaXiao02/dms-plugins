pragma Singleton

import QtQuick
import qs.Common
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
        if (operation === "disconnect" || queued === "disconnect") return I18n.trFor("remoteDesktop", "Disconnecting…");
        if (busy) return I18n.trFor("remoteDesktop", "Switching…");
        if (state.privacy?.mode === "preview") return I18n.trFor("remoteDesktop", "Privacy preview");
        if (state.privacy?.error) return I18n.trFor("remoteDesktop", "Check privacy protection");
        if (state.privacy?.masked) return I18n.trFor("remoteDesktop", "Local masking requested");
        if (confirming) return I18n.trFor("remoteDesktop", "Click again to stop");
        if (problem && state.available === undefined) return I18n.trFor("remoteDesktop", "Could not read status");
        if (state.available === undefined) return I18n.trFor("remoteDesktop", "Checking…");
        if (!available) return I18n.trFor("remoteDesktop", "Lamco not installed");
        if (state.socket && !running) return I18n.trFor("remoteDesktop", "On demand");
        if (state.failed) return I18n.trFor("remoteDesktop", "Service error");
        if (!running) return I18n.trFor("remoteDesktop", "Off");
        if (!state.listening) return I18n.trFor("remoteDesktop", "Not listening");
        return state.clients > 0 ? state.clients + I18n.trFor("remoteDesktop", " connected") : I18n.trFor("remoteDesktop", "On");
    }

    function disconnectCurrent(expected) {
        if (!sharing || busy) return;
        if (!expected || expected !== state.connection) {
            ToastService.showWarning(I18n.trFor("remoteDesktop", "Still connected"), problem || I18n.trFor("remoteDesktop", "Connection changed. Try again."));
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
            ToastService.showWarning(I18n.trFor("remoteDesktop", "Remote Desktop"), state.socket ? I18n.trFor("remoteDesktop", "Socket activation is enabled. Check the Lamco socket") : I18n.trFor("remoteDesktop", "Check the Lamco RDP user service"));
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
            ToastService.showWarning(I18n.trFor("remoteDesktop", "Stopping may disconnect clients"), I18n.trFor("remoteDesktop", "Click again within 8 seconds to confirm"));
        } else if (action === "disconnect") {
            if (result.error) ToastService.showError(I18n.trFor("remoteDesktop", "Could not disconnect"), result.error);
            else if (result.warning) ToastService.showWarning(I18n.trFor("remoteDesktop", "Remote Desktop"), result.warning);
            else {
                ToastService.showInfo(I18n.trFor("remoteDesktop", "Client disconnected"), I18n.trFor("remoteDesktop", "New connections are still allowed"));
                reconnectWatch.restart();
            }
        } else if (action === "lock-on" || action === "lock-off") {
            if (problem) ToastService.showError(I18n.trFor("remoteDesktop", "Lock after disconnect"), problem);
            else ToastService.showInfo(I18n.trFor("remoteDesktop", "Lock after disconnect"), result.autoLock ? I18n.trFor("remoteDesktop", "On") : I18n.trFor("remoteDesktop", "Off"));
        } else if (action.startsWith("privacy-")) {
            if (problem) ToastService.showError(I18n.trFor("remoteDesktop", "Privacy mode"), problem);
            else if (action !== "privacy-preview")
                ToastService.showInfo(I18n.trFor("remoteDesktop", "Privacy mode"), action === "privacy-on"
                    ? I18n.trFor("remoteDesktop", "Enabled for this login. Check the physical display after connecting.") : I18n.trFor("remoteDesktop", "Experimental mode off"));
        } else if (action !== "status") {
            if (problem) ToastService.showError(I18n.trFor("remoteDesktop", "Remote Desktop"), problem);
            else ToastService.showInfo(I18n.trFor("remoteDesktop", "Remote Desktop"), action === "enable" || action === "disable"
                ? (state.autostart ? I18n.trFor("remoteDesktop", "Login autostart enabled") : I18n.trFor("remoteDesktop", "Login autostart disabled")) : (running ? I18n.trFor("remoteDesktop", "Service started") : I18n.trFor("remoteDesktop", "Service is off")));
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
            ToastService.showWarning(I18n.trFor("remoteDesktop", "Remote Desktop"), I18n.trFor("remoteDesktop", "A new connection appeared after disconnect. The client may have reconnected."));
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
        environment: ({"NIRIFLOW_LANG": SessionData.locale || Qt.locale().name})
        stdout: StdioCollector { id: output }
        onExited: code => {
            let result;
            try {
                result = JSON.parse(output.text);
            } catch (_) {
                result = {error: I18n.trFor("remoteDesktop", "Cannot read service state. Check Python 3 and systemd.")};
            }
            root.finish(result);
        }
    }
}
