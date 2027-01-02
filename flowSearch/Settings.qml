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

        Connections {
            target: I18n
            function onLocaleApplied() { panel.run("status"); }
        }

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
            environment: ({"NIRIFLOW_LANG": SessionData.locale || Qt.locale().name})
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
            options: [I18n.trFor("flowSearch", "Names only"), I18n.trFor("flowSearch", "Names and contents"), I18n.trFor("flowSearch", "Exclude")]
            optionValues: ["names", "content", "exclude"]
        }
        Caption {
            text: I18n.trFor("flowSearch", "Search locations")
            font.bold: true
            font.pixelSize: 18
        }
        Caption {
            text: I18n.trFor("flowSearch", "Only added folders and their subfolders are searched. Indexed text stays on this device. Credentials, caches and symbolic links are skipped.")
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: I18n.trFor("flowSearch", "Include hidden files and folders by name only") }
            DButton {
                variant: "tonal"
                text: panel.info.hidden ? I18n.trFor("flowSearch", "On · Disable") : I18n.trFor("flowSearch", "Off · Enable")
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
                    text: I18n.trFor("flowSearch", "Remove")
                    onClicked: panel.run("remove", parent.modelData)
                }
            }
        }
        FolderDialog {
            id: chooser
            title: I18n.trFor("flowSearch", "Add a local folder")
            onAccepted: path.text = decodeURIComponent(selectedFolder.toString().replace(/^file:\/\//, ""))
        }
        RowLayout {
            Layout.fillWidth: true
            DTextField { id: path; Layout.fillWidth: true; placeholderText: I18n.trFor("flowSearch", "Choose a folder or enter an absolute path") }
            DButton { variant: "tonal"; text: I18n.trFor("flowSearch", "Browse…"); onClicked: chooser.open() }
            AccessMode { id: access; currentValue: "names"; onValueChanged: value => currentValue = value }
            DButton {
                text: I18n.trFor("flowSearch", "Add")
                enabled: !task.running && path.text.trim().length > 0
                onClicked: panel.run("add", path.text, access.currentValue)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: (panel.info.busy ? I18n.trFor("flowSearch", "Indexing… ") : I18n.trFor("flowSearch", "Indexed ")) + panel.info.count + I18n.trFor("flowSearch", " items") + (panel.info.failed ? I18n.trFor("flowSearch", ", failed to extract ") + panel.info.failed + I18n.trFor("flowSearch", " items") : "") }
            DButton { variant: "tonal"; text: I18n.trFor("flowSearch", "Status"); onClicked: panel.run("status") }
            DButton { text: I18n.trFor("flowSearch", "Update index"); onClicked: panel.run("refresh") }
        }
        Caption { visible: panel.info.missing.length > 0; text: I18n.trFor("flowSearch", "Missing tools: ") + panel.info.missing.join(I18n.trFor("flowSearch", ", ")) }
        Caption { text: panel.message; visible: text.length > 0; color: Theme.error }
        Caption { text: I18n.trFor("flowSearch", "Search window · ") + (panel.info.shortcut || I18n.trFor("flowSearch", "Custom shortcut")); font.bold: true; font.pixelSize: 18 }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: I18n.trFor("flowSearch", "Search width") }
            Repeater {
                model: [{label: I18n.trFor("flowSearch", "Small"), px: 460}, {label: I18n.trFor("flowSearch", "Compact"), px: 560}, {label: I18n.trFor("flowSearch", "Original"), px: 710}]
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
            Caption { text: I18n.trFor("flowSearch", "Custom width (400–1000 px)") }
            DTextField {
                id: customWidth
                Layout.preferredWidth: 108
                placeholderText: String(panel.info.launcher.width ?? 560)
                validator: IntValidator { bottom: 400; top: 1000 }
            }
            DButton {
                text: I18n.trFor("flowSearch", "Apply")
                enabled: !task.running && Number(customWidth.text) >= 400 && Number(customWidth.text) <= 1000
                onClicked: {
                    panel.run("option", "width", customWidth.text);
                    customWidth.text = "";
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: I18n.trFor("flowSearch", "Maximum visible rows · Scroll for more") }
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
        Caption { text: I18n.trFor("flowSearch", "Applies next time you open Search. The window adapts to smaller screens without limiting results."); color: Theme.surfaceTextMedium }
        RowLayout {
            Layout.fillWidth: true
            visible: !!panel.info.shortcut
            Caption { text: I18n.trFor("flowSearch", "Click the field and press a shortcut, or type Ctrl+Space") }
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
                text: I18n.trFor("flowSearch", "Apply")
                enabled: !task.running && bind.text.trim().length > 0
                onClicked: {
                    panel.run("shortcut",bind.text);
                    bind.text = "";
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Caption { text: I18n.trFor("flowSearch", "Fuzzy matching for apps and files") }
            DDropdown {
                Layout.preferredWidth: 138
                dropdownWidth: 138
                showLabel: true
                options: [I18n.trFor("flowSearch", "Off"), I18n.trFor("flowSearch", "Balanced"), I18n.trFor("flowSearch", "Loose")]
                optionValues: ["off", "balanced", "loose"]
                currentValue: panel.info.launcher.fuzzy || "loose"
                onValueChanged: value => panel.run("option", "fuzzy", value)
            }
            DButton {
                variant: "tonal"
                text: panel.info.launcher.commands ? I18n.trFor("flowSearch", "Commands on · Disable") : I18n.trFor("flowSearch", "Commands off · Enable")
                enabled: !task.running
                onClicked: panel.run("option", "commands", panel.info.launcher.commands ? "false" : "true")
            }
        }
        Repeater {
            model: [
                {key: "placeholder", caption: I18n.trFor("flowSearch", "Placeholder")},
                {key: "iconSize", caption: I18n.trFor("flowSearch", "Icon size (0 to hide, up to 40)")},
                {key: "apps", caption: I18n.trFor("flowSearch", "App result limit (1–30)")},
                {key: "files", caption: I18n.trFor("flowSearch", "File result limit (1–30)")},
                {key: "selection", caption: I18n.trFor("flowSearch", "Selection color (auto or #RRGGBB)")},
                {key: "foreground", caption: I18n.trFor("flowSearch", "Selected text (auto or #RRGGBB)")}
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
                    text: I18n.trFor("flowSearch", "Save")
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
            Caption { text: I18n.trFor("flowSearch", "Currency · Try 100 CNY to USD. Reference rates are fetched from the ECB. Amounts stay on this device.") }
            DButton {
                variant: "tonal"
                enabled: !task.running
                text: panel.info.launcher.currency ? I18n.trFor("flowSearch", "On · Disable") : I18n.trFor("flowSearch", "Off · Enable")
                onClicked: panel.run("option", "currency", panel.info.launcher.currency ? "false" : "true")
            }
        }
        Caption { text: I18n.trFor("flowSearch", "Web search"); font.bold: true; font.pixelSize: 18 }
        Caption { text: I18n.trFor("flowSearch", "Type a shortcut, a space and your query. Select a result to open the browser. Use {query} in the URL.") }
        Repeater {
            model: Object.keys(panel.info.engines)
            delegate: RowLayout {
                required property string modelData
                Layout.fillWidth: true
                Caption { text: parent.modelData + "    " + panel.info.engines[parent.modelData]; wrapMode: Text.WrapAnywhere }
                DButton { variant: "text"; text: I18n.trFor("flowSearch", "Remove"); onClicked: panel.run("unengine", parent.modelData) }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            DTextField { id: aliasName; Layout.preferredWidth: 82; placeholderText: I18n.trFor("flowSearch", "Shortcut") }
            DTextField { id: templateUrl; Layout.fillWidth: true; placeholderText: "https://example.org/search?q={query}" }
            DButton {
                text: I18n.trFor("flowSearch", "Save")
                enabled: aliasName.text.length > 0 && templateUrl.text.length > 0 && !task.running
                onClicked: panel.run("engine", aliasName.text.trim(), templateUrl.text.trim())
            }
        }
        Caption { text: I18n.trFor("flowSearch", "Try   app firefox   ·   win   ·   f report   ·   d projects   ·   doc summary   ·   =2^8   ·   5 km to m   ·   web Niri") }
    }
}
