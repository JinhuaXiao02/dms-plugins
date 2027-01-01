import QtQuick
import QtQuick.Layouts
import qs.DCommon.Widgets
import QtQuick.Dialogs
import Quickshell.Io
import qs.Common
import qs.Modules.Plugins

PluginSettings {
    id: root
    pluginId: "flowSearch"

    ColumnLayout {
        id: panel
        width: parent.width
        spacing: 10
        property var info: ({folders: {}, launcher: {}, engines: {}, count: 0, missing: []})
        property var request: ({})
        property string message: ""

        function run(action, key, value) {
            if (task.running || !root.pluginService)
                return;
            request = {action: action, key: key || "", value: value || ""};
            task.command = ["python3", "-IB", root.pluginService.getPluginPath("flowSearch") + "/search.py", "manage"];
            task.running = true;
        }

        function loadValue() {
            run("status");
        }
        Component.onCompleted: Qt.callLater(loadValue)
        Process {
            id: task
            stdinEnabled: true
            onStarted: write(JSON.stringify(panel.request) + "\n")
            stdout: SplitParser {
                onRead: line => {
                    const data = JSON.parse(line);
                    if (data.error) {
                        panel.message = data.error;
                        return;
                    }
                    panel.message = "";
                    panel.info = data;
                    if (panel.request.action !== "status" || data.busy)
                        delayed.restart();
                }
            }
        }
        Timer {
            id: delayed
            interval: 1500
            onTriggered: panel.loadValue()
        }
        component Caption: Text {
            Layout.fillWidth: true
            color: Theme.surfaceText
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            font.pixelSize: 14
        }
        component AccessMode: DDropdown {
            Layout.preferredWidth: 138
            showLabel: true
            dropdownWidth: 138
            options: ["仅名称", "名称和正文", "排除"]
            optionValues: ["names", "content", "exclude"]
        }
        Caption {
            text: "搜索位置"
            font.bold: true
            font.pixelSize: 18
        }
        Caption {
            text: "只搜索你添加的目录（含子目录）。正文会保存在本机索引中。跳过凭据、缓存和符号链接。"
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "隐藏文件和隐藏目录 · 仅按名称搜索，始终跳过正文" }
            DButton {
                variant: "tonal"
                text: panel.info.hidden ? "已开启 · 点击关闭" : "已关闭 · 点击开启"
                enabled: !task.running
                onClicked: panel.run("hidden", panel.info.hidden ? "off" : "on")
            }
        }
        Repeater {
            model: Object.keys(panel.info.folders)
            delegate: RowLayout {
                required property string modelData
                Layout.fillWidth: true
                Caption { text: parent.modelData; wrapMode: Text.WrapAnywhere }
                AccessMode {
                    currentValue: panel.info.folders[parent.modelData] || "names"
                    onValueChanged: value => panel.run("add", parent.modelData, value)
                }
                DButton {
                    variant: "text"
                    text: "移除"
                    onClicked: panel.run("remove", parent.modelData)
                }
            }
        }
        FolderDialog {
            id: chooser
            title: "添加本地搜索目录"
            onAccepted: path.text = decodeURIComponent(selectedFolder.toString().replace(/^file:\/\//, ""))
        }
        RowLayout {
            Layout.fillWidth: true
            DTextField { id: path; Layout.fillWidth: true; placeholderText: "选择文件夹或输入绝对路径" }
            DButton { variant: "tonal"; text: "浏览…"; onClicked: chooser.open() }
            AccessMode { id: access; currentValue: "names"; onValueChanged: value => currentValue = value }
            DButton {
                text: "添加"
                enabled: !task.running && path.text.trim().length > 0
                onClicked: panel.run("add", path.text, access.currentValue)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: (panel.info.busy ? "正在更新索引… " : "已索引 ") + panel.info.count + " 项" + (panel.info.failed ? "，提取失败 " + panel.info.failed + " 项" : "") }
            DButton { variant: "tonal"; text: "查看状态"; onClicked: panel.run("status") }
            DButton { text: "更新索引"; onClicked: panel.run("refresh") }
        }
        Caption { visible: panel.info.missing.length > 0; text: "缺少工具 " + panel.info.missing.join("、") }
        Caption { text: panel.message; visible: text.length > 0; color: Theme.error }
        Caption { text: "独立搜索窗口 · " + (panel.info.shortcut || "自定义快捷键"); font.bold: true; font.pixelSize: 18 }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "搜索框宽度" }
            Repeater {
                model: [{label: "小巧", px: 460}, {label: "紧凑", px: 560}, {label: "原版", px: 710}]
                delegate: DButton {
                    required property var modelData
                    text: modelData.label + " " + modelData.px
                    variant: panel.info.launcher.width === modelData.px ? "filled" : "tonal"
                    enabled: !task.running
                    onClicked: {
                        customWidth.text = "";
                        panel.run("option", "width", String(modelData.px));
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "自定义宽度（400–1000 像素）" }
            DTextField {
                id: customWidth
                Layout.preferredWidth: 108
                placeholderText: String(panel.info.launcher.width ?? 560)
                validator: IntValidator { bottom: 400; top: 1000 }
            }
            DButton {
                text: "应用"
                enabled: !task.running && Number(customWidth.text) >= 400 && Number(customWidth.text) <= 1000
                onClicked: {
                    panel.run("option", "width", customWidth.text);
                    customWidth.text = "";
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "最多显示的结果行数 · 超出时可滚动" }
            DButton {
                variant: "tonal"
                text: "−"
                enabled: !task.running && panel.info.launcher.rows > 1
                onClicked: panel.run("option", "rows", String(panel.info.launcher.rows - 1))
            }
            Text {
                Layout.preferredWidth: 30
                horizontalAlignment: Text.AlignHCenter
                color: Theme.surfaceText
                text: String(panel.info.launcher.rows ?? 5)
            }
            DButton {
                variant: "tonal"
                text: "+"
                enabled: !task.running && panel.info.launcher.rows < 10
                onClicked: panel.run("option", "rows", String(panel.info.launcher.rows + 1))
            }
        }
        Caption { text: "下次打开搜索时生效。小屏幕上会自动收窄，搜索结果数量不变。"; color: Theme.surfaceTextMedium }
        RowLayout {
            Layout.fillWidth: true
            visible: !!panel.info.shortcut
            Caption { text: "点击输入框后按新组合键，或直接填写 Ctrl+Space" }
            DTextField {
                id: bind
                Layout.preferredWidth: 180
                placeholderText: panel.info.shortcut || ""
                Keys.priority: Keys.BeforeItem
                Keys.onPressed: event => {
                    const mods = event.modifiers;
                    if (!(mods & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)))
                        return;
                    let name = "";
                    if (event.key === Qt.Key_Space)
                        name = "Space";
                    else if (event.key >= Qt.Key_F1 && event.key <= Qt.Key_F12)
                        name = "F" + (event.key - Qt.Key_F1 + 1);
                    else if ((event.key >= Qt.Key_A && event.key <= Qt.Key_Z) || (event.key >= Qt.Key_0 && event.key <= Qt.Key_9))
                        name = String.fromCharCode(event.key);
                    if (!name)
                        return;
                    bind.text = ((mods & Qt.MetaModifier) ? "Mod+" : "") + ((mods & Qt.ControlModifier) ? "Ctrl+" : "") + ((mods & Qt.AltModifier) ? "Alt+" : "") + ((mods & Qt.ShiftModifier) ? "Shift+" : "") + name;
                    event.accepted = true;
                }
            }
            DButton {
                text: "应用"
                enabled: !task.running && bind.text.trim().length > 0
                onClicked: {
                    panel.run("shortcut",bind.text);
                    bind.text = "";
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "应用与文件模糊匹配" }
            DDropdown {
                Layout.preferredWidth: 138
                dropdownWidth: 138
                showLabel: true
                options: ["关闭", "均衡", "宽松"]
                optionValues: ["off", "balanced", "loose"]
                currentValue: panel.info.launcher.fuzzy || "loose"
                onValueChanged: value => panel.run("option", "fuzzy", value)
            }
            DButton {
                variant: "tonal"
                text: panel.info.launcher.commands ? "命令已开启 · 点击关闭" : "命令已关闭 · 点击开启"
                enabled: !task.running
                onClicked: panel.run("option", "commands", panel.info.launcher.commands ? "false" : "true")
            }
        }
        Repeater {
            model: [
                {key: "placeholder", caption: "输入提示"},
                {key: "iconSize", caption: "搜索图标大小（0 隐藏，最大 40）"},
                {key: "apps", caption: "应用结果上限（1–30）"},
                {key: "files", caption: "文件结果上限（1–30）"},
                {key: "selection", caption: "选中背景色（auto 或 #RRGGBB）"},
                {key: "foreground", caption: "选中文字色（auto 或 #RRGGBB）"}
            ]
            delegate: RowLayout {
                id: field
                required property var modelData
                Layout.fillWidth: true
                Caption { text: field.modelData.caption }
                DTextField {
                    id: valueBox
                    Layout.preferredWidth: 194
                    placeholderText: String(panel.info.launcher[field.modelData.key] ?? "")
                }
                DButton {
                    text: "保存"
                    enabled: valueBox.text.trim().length > 0 && !task.running
                    onClicked: {
                        panel.run("option", field.modelData.key, valueBox.text.trim());
                        valueBox.text = "";
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: "汇率 · 100人民币转美元。查询时下载欧洲央行参考表，金额仅在本机计算。" }
            DButton {
                variant: "tonal"
                enabled: !task.running
                text: panel.info.launcher.currency ? "已开启 · 点击关闭" : "已关闭 · 点击开启"
                onClicked: panel.run("option", "currency", panel.info.launcher.currency ? "false" : "true")
            }
        }
        Caption { text: "网页搜索"; font.bold: true; font.pixelSize: 18 }
        Caption { text: "输入短名、空格和关键词，选中后才会打开浏览器。网址中的 {query} 代表关键词。" }
        Repeater {
            model: Object.keys(panel.info.engines)
            delegate: RowLayout {
                required property string modelData
                Layout.fillWidth: true
                Caption { text: parent.modelData + "    " + panel.info.engines[parent.modelData]; wrapMode: Text.WrapAnywhere }
                DButton { variant: "text"; text: "移除"; onClicked: panel.run("unengine", parent.modelData) }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            DTextField { id: aliasName; Layout.preferredWidth: 82; placeholderText: "短名" }
            DTextField { id: templateUrl; Layout.fillWidth: true; placeholderText: "https://example.org/search?q={query}" }
            DButton {
                text: "保存"
                enabled: aliasName.text.length > 0 && templateUrl.text.length > 0 && !task.running
                onClicked: panel.run("engine", aliasName.text.trim(), templateUrl.text.trim())
            }
        }
        Caption { text: "试试   app wjglq   ·   win   ·   f 报告   ·   d 项目   ·   doc 摘要   ·   =2^8   ·   5 km to m   ·   web Niri" }
    }
}
