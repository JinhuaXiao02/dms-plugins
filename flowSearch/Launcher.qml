import QtQuick
import Quickshell
import Quickshell.Io
import qs.Services

Item {
    id: root
    property var pluginService: null
    property string trigger: "nf"
    property string requested: ""
    property int seq: 0
    property double lastReply: 0
    property var results: []
    property bool ready: false

    function getItems(query) {
        const text = (query || "").trim();
        if (!text)
            return [{name: "NiriFlow 搜索", comment: "f 文件 · d 目录 · doc 正文 · app 应用 · win 窗口 · = 计算 · web 网页", icon: "material:manage_search", kind: "settings"}];
        if (text !== requested || (lastReply && Date.now() - lastReply > 3000)) {
            requested = text;
            lastReply = 0;
            results = [];
            seq++;
            debounce.restart();
        }
        return results;
    }

    function send() {
        helper.write(JSON.stringify({text: requested, seq: seq}) + "\n");
        idle.restart();
    }

    Timer {
        id: debounce
        interval: 95
        onTriggered: {
            if (!root.pluginService)
                return;
            if (root.ready) {
                root.send();
            } else if (!helper.running) {
                helper.command = ["python3", "-IB", root.pluginService.getPluginPath("flowSearch") + "/search.py", "serve"];
                helper.running = true;
            }
        }
    }
    Timer {
        id: idle
        interval: 60000
        onTriggered: {
            helper.running = false;
            root.requested = "";
            root.results = [];
        }
    }
    Process {
        id: helper
        stdinEnabled: true
        onStarted: {
            root.ready = true;
            root.send();
        }
        onExited: (code, status) => {
            root.ready = false;
            root.lastReply = Date.now();
        }
        stdout: SplitParser {
            onRead: line => {
                try {
                    const reply = JSON.parse(line);
                    if (reply.seq !== root.seq || !root.pluginService)
                        return;
                    root.results = reply.results;
                    root.lastReply = Date.now();
                    root.pluginService.requestLauncherUpdate("flowSearch");
                } catch (error) {
                    console.warn("NiriFlow search: invalid response");
                }
            }
        }
    }

    function executeItem(item) {
        if (!item)
            return;
        const target = String(item.target || "");
        if (item.kind === "window" && /^[0-9]+$/.test(target)) {
            Quickshell.execDetached(["niri", "msg", "action", "focus-window", "--id", target]);
        } else if (item.kind === "app") {
            const entry = DesktopEntries.heuristicLookup(target);
            if (entry && entry.id === target)
                SessionService.launchDesktopEntry(entry);
        } else if (item.kind === "copy") {
            Quickshell.execDetached(["wl-copy", "--", target]);
        } else if ((item.kind === "url" && target.startsWith("https://")) ||
                   (item.kind === "local" && target.startsWith("file:///"))) {
            Qt.openUrlExternally(target);
        } else if (item.kind === "settings") {
            Quickshell.execDetached(["dms", "ipc", "call", "settings", "openWith", "plugins"]);
        }
    }
}
