import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Common
import qs.DCommon.Widgets
import qs.Modules.Plugins

PluginSettings {
    id: root
    pluginId: "flowUpdate"

    ColumnLayout {
        id: panel
        width: parent.width
        spacing: Theme.spacingM
        property var current: ({})
        property var project: ({})
        property var system: ({})
        property var result: ({})
        property var health: ({})
        property var confirmPlan: ({})
        property bool canUndo: false
        property bool checkedUpstream: false
        function stamp(seconds) {
            return seconds ? Qt.formatDateTime(new Date(seconds * 1000), "MM-dd hh:mm") : "";
        }
        function localBuild(key) {
            const value = health.builds?.[key];
            return value === true ? "通过" : value === false ? "失败" : "未测试";
        }
        function refreshIfNeeded() {
            if (checkedUpstream || busy) return;
            checkedUpstream = true;
            if (!health.time || Date.now() / 1000 - health.time > 21600)
                run("compatibility");
        }
        property string action: ""
        property string target: ""
        property string error: ""
        property bool initialized: false
        property bool checking: action === "check"
        readonly property bool busy: action !== "" || !!result.busy
        readonly property bool arch: ["arch", "cachyos", "endeavouros"].includes(current.distro)
        readonly property string command: Quickshell.env("HOME") + "/.local/bin/niriflow"

        function loadValue() {
            if (initialized || !root.pluginService)
                return;
            initialized = true;
            run("status");
        }

        function run(operation, kind = "", token = "") {
            if (action || task.running || (result.busy && operation !== "progress"))
                return;
            if (operation !== "compatibility") error = "";
            action = operation;
            target = kind;
            let args = ["/usr/bin/env", command, "update-center", operation];
            if (kind) args.push(kind);
            if (token) args.push(token);
            if (operation !== "progress") confirmPlan = {};
            if (operation === "check") {
                if (kind === "project") project = {};
                else if (kind === "system") system = {};
            }
            task.command = args;
            task.running = true;
        }

        function finish(text) {
            const op = action;
            const kind = target;
            action = "";
            let response;
            try {
                response = JSON.parse(text);
            } catch (_) {
                error = "无法启动更新工具。请检查 NiriFlow 安装目录和 ~/.local/bin/niriflow。";
                result = {};
                return;
            }
            if (response.error) {
                error = response.error;
                if (op === "progress") result = {};
                if (kind === "project") Qt.callLater(refreshIfNeeded);
                return;
            }
            if (response.current) current = response.current;
            if (response.result) result = response.result;
            if (response.health) health = response.health;
            if (response.canUndo !== undefined) canUndo = response.canUndo;
            if (op === "start") {
                result = {busy: true, message: "正在启动更新…"};
                project = {};
                system = {};
            } else if (op === "check") {
                if (kind === "project") project = response;
                else if (kind === "system") system = response;
                else confirmPlan = response;
                if (kind === "project") Qt.callLater(refreshIfNeeded);
            }
            if (result.busy) poll.restart();
            else if (op === "status") Qt.callLater(() => panel.run("check", "project"));
            else if (op === "progress") Qt.callLater(() => panel.run("status"));
        }

        Component.onCompleted: Qt.callLater(loadValue)

        Process {
            id: task
            stdout: StdioCollector { id: reply }
            onExited: panel.finish(reply.text)
        }

        Timer {
            id: poll
            interval: 1400
            onTriggered: panel.run("progress")
        }

        component Caption: Text {
            Layout.fillWidth: true
            color: Theme.surfaceTextMedium
            font.pixelSize: Theme.fontSizeMedium
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
        }

        component Group: Rectangle {
            default property alias contentItems: body.data
            Layout.fillWidth: true
            implicitHeight: body.implicitHeight + 2 * Theme.spacingM
            radius: Theme.cornerRadius
            color: Theme.surfaceContainer
            ColumnLayout {
                id: body
                x: Theme.spacingM
                y: Theme.spacingM
                width: parent.width - 2 * Theme.spacingM
                spacing: Theme.spacingS
            }
        }

        component Heading: Caption {
            color: Theme.surfaceText
            font.pixelSize: Theme.fontSizeLarge
            font.weight: Font.DemiBold
        }

        component Version: RowLayout {
            property string label
            property string value
            Layout.fillWidth: true
            spacing: Theme.spacingS
            Caption { text: parent.label }
            Caption {
                text: parent.value || "—"
                horizontalAlignment: Text.AlignRight
                color: Theme.surfaceText
                font.weight: Font.Medium
            }
        }

        Group {
            readonly property var plan: panel.project.plan
            id: localBox
            RowLayout {
                Layout.fillWidth: true
                Heading { text: panel.current.version ? "NiriFlow   " + panel.current.version : "NiriFlow" }
                Text {
                    text: "main"
                    color: Theme.primary
                    font.pixelSize: Theme.fontSizeMedium
                    font.weight: Font.Medium
                }
            }
            Version {
                label: "项目版本"
                value: panel.current.project ? panel.current.project.slice(0, 8)
                    + (localBox.plan && localBox.plan.target !== panel.current.project ? "  →  " + localBox.plan.target.slice(0, 8) : "") : ""
            }
            Version {
                label: "DMS 插件"
                value: (panel.current.plugins || "").slice(0, 8)
                    + (localBox.plan?.sync ? "  →  " + localBox.plan.plugins.slice(0, 8) : "")
            }
            Version {
                visible: !!panel.current.guard
                label: "远程桌面"
                value: localBox.plan?.guard ? "有更新" : "已安装"
            }
            Version {
                visible: !!panel.current.dpms
                label: "Niri 防窥补丁"
                value: panel.current.dpms || ""
            }
            Version {
                visible: !!panel.current.biri
                label: "Biri"
                value: panel.current.biri + (localBox.plan?.biri ? "  →  " + localBox.plan.biriVersion : "")
            }
            Caption {
                color: Theme.primary
                visible: !!localBox.plan || (panel.checking && panel.target === "project")
                text: !localBox.plan ? "正在检查项目更新…" : localBox.plan.actions.length
                    ? "本次更新包含 " + localBox.plan.actions.join("、") : "已是最新版本"
            }
            Caption {
                text: "跟随项目 main 分支，保留个人设置。"
                    + (localBox.plan?.relogin ? "更新后重新登录生效，当前桌面不会注销。" : "系统软件包单独更新。")
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: "更新 NiriFlow"
                    enabled: !panel.busy && !!localBox.plan?.actions?.length
                    onClicked: panel.run("start", "project", panel.project.token)
                }
                DButton {
                    text: "重新检查"
                    variant: "tonal"
                    enabled: !panel.busy
                    onClicked: panel.run("check", "project")
                }
            }
        }

        Caption {
            visible: text.length > 0
            text: panel.error || panel.result.error || panel.result.message || ""
            color: panel.error || panel.result.error ? Theme.error : Theme.primary
        }

        Group {
            id: compatibilityBox
            Heading { text: "版本兼容性" }
            GridLayout {
                Layout.fillWidth: true
                columns: 4
                columnSpacing: Theme.spacingS
                rowSpacing: Theme.spacingS
                component Cell: Text {
                    Layout.fillWidth: true
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.surfaceTextMedium
                    wrapMode: Text.WrapAnywhere
                    textFormat: Text.PlainText
                }
                Cell { text: "组件" }
                Cell { text: "已安装" }
                Cell { text: "上游最新" }
                Cell { text: "兼容状态" }
                Repeater {
                    model: (panel.health.rows || []).length * 4
                    delegate: Cell {
                        required property int index
                        readonly property var row: panel.health.rows[Math.floor(index / 4)]
                        readonly property int field: index % 4
                        text: row ? [row.name, row.installed, row.latest, row.status][field] : ""
                        color: field === 3 ? (row?.ok ? Theme.primary : Theme.error) : Theme.surfaceText
                    }
                }
            }
            Caption {
                text: (panel.health.time ? panel.stamp(panel.health.time) + " 查询过上游。 " : "")
                    + "Niri 和 DMS 按组合验证。上游版本仅供参考，系统更新以软件源为准。"
                    + (panel.health.time && (panel.health.rows || []).some(r => r.latest === "—") ? "部分版本未能读取。" : "")
            }
            DButton {
                text: panel.action === "compatibility" ? "正在查询…" : "刷新兼容性"
                variant: "tonal"
                enabled: !panel.busy
                onClicked: panel.run("compatibility")
            }
        }

        Group {
            Heading { text: "补丁构建测试" }
            Version {
                label: "云端自动测试 · 当前提交"
                value: ({"pass": "通过", "fail": "失败", "running": "测试中", "missing": "暂无记录",
                         "incomplete": "未完成"})[panel.health.ci] || "未获取"
            }
            Version { label: "本机 · Niri 防窥"; value: panel.localBuild("niri") }
            Version { label: "本机 · Lamco"; value: panel.localBuild("lamco") }
            Caption {
                text: (panel.health.built ? "本机测试时间 " + panel.stamp(panel.health.built) + "。 " : "")
                    + "云端在推送后和每周自动验证锁定版本。构建通过不代表已验证新版或实体屏幕。"
            }
            DButton {
                text: "在本机测试补丁"
                variant: "tonal"
                enabled: !panel.busy
                onClicked: panel.run("check", "build")
            }
        }

        ConfirmBox { visible: panel.confirmPlan.kind === "build" }

        Group {
            Heading { text: "回退与恢复" }
            Caption {
                text: (panel.canUndo ? "可以撤销最近一次通过此页面执行的项目更新。" : "暂无项目恢复点。下次更新项目前会自动备份。")
                    + "不降级系统包、驱动或内核。"
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: "撤销上次项目更新"
                    enabled: !panel.busy && panel.canUndo
                    variant: "tonal"
                    onClicked: panel.run("check", "rollback")
                }
                DButton {
                    text: "切回官方 Niri"
                    visible: !!(panel.current.dpms || panel.current.biri)
                    enabled: !panel.busy
                    variant: "tonal"
                    onClicked: panel.run("check", "stock")
                }
            }
        }

        component ConfirmBox: Group {
            id: confirmation
            readonly property string kind: panel.confirmPlan.kind || ""
            readonly property var plan: panel.confirmPlan.plan || ({})
            Heading {
                text: confirmation.kind === "build" ? "确认本机测试"
                    : confirmation.kind === "stock" ? "确认切换合成器" : "确认撤销更新"
            }
            Caption {
                text: (confirmation.plan.actions || []).join(" · ") + "\n"
                    + (confirmation.kind === "build" ? "临时构建需要联网、编译工具和数 GB 空间，不安装或启动服务。"
                        : confirmation.kind === "stock" ? "保留插件、Lamco 和个人设置。当前桌面不变。"
                        : "恢复至 " + (confirmation.plan.target || "").slice(0, 8) + "（" + panel.stamp(confirmation.plan.time)
                          + "）。后续修改冲突时停止，桌面组件重新登录生效。")
            }
            RowLayout {
                DButton {
                    text: confirmation.kind === "build" ? "开始测试" : "确认回退"
                    enabled: !panel.busy
                    onClicked: panel.run("start", confirmation.kind, panel.confirmPlan.token)
                }
                DButton {
                    text: "取消"
                    variant: "tonal"
                    onClicked: panel.confirmPlan = {}
                }
            }
        }

        ConfirmBox { visible: ["rollback", "stock"].includes(panel.confirmPlan.kind) }

        Group {
            id: pkgBox
            readonly property var plan: panel.system.plan
            Heading { text: "系统更新" }
            Version {
                label: "官方 Niri"
                value: (panel.current.niri || "") + (pkgBox.plan && pkgBox.plan.niri !== panel.current.niri ? "  →  " + pkgBox.plan.niri : "")
            }
            Version {
                label: "DMS"
                value: (panel.current.dms || "") + (pkgBox.plan && pkgBox.plan.dms !== panel.current.dms ? "  →  " + pkgBox.plan.dms : "")
            }
            Caption {
                text: panel.arch ? "CachyOS / Arch 将升级整个系统，包括可用的内核和驱动更新。"
                                 : "使用发行版软件源更新 Niri、DMS 及必要依赖。"
            }
            Caption {
                visible: !!pkgBox.plan || (panel.checking && panel.target === "system")
                color: Theme.primary
                text: !pkgBox.plan ? "正在查询软件源…" : !pkgBox.plan.actions.length ? "没有可用更新"
                    : (pkgBox.plan.count ? "可更新 " + pkgBox.plan.count + " 个软件包  ·  " : "") + pkgBox.plan.commands.join("  ·  ") + "\n请在打开的终端中核对清单并授权。更新前请保存工作。"
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: "检查系统更新"
                    variant: "tonal"
                    enabled: !panel.busy
                    onClicked: panel.run("check", "system")
                }
                DButton {
                    text: panel.arch ? "确认整机升级" : "确认更新系统包"
                    visible: !!pkgBox.plan?.actions?.length
                    enabled: !panel.busy
                    onClicked: panel.run("start", "system", panel.system.token)
                }
            }
        }
    }
}
