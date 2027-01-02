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
            return value === true ? I18n.trFor("flowUpdate", "Passed") : value === false ? I18n.trFor("flowUpdate", "Failed") : I18n.trFor("flowUpdate", "Not tested");
        }
        function refreshIfNeeded() {
            if (checkedUpstream || busy) return;
            checkedUpstream = true;
            const probing = ["running", "missing", "outdated", "unavailable"].includes(health.adaptation?.state);
            if (!health.time || !health.adaptation || Date.now() / 1000 - health.time > (probing ? 300 : 21600))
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
                error = I18n.trFor("flowUpdate", "Cannot start the updater. Check the project folder and ~/.local/bin/niriflow.");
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
                result = {busy: true, message: I18n.trFor("flowUpdate", "Starting…")};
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

        Connections {
            target: I18n
            function onLocaleApplied() {
                panel.confirmPlan = {};
                panel.system = {};
                panel.project = {};
                if (!panel.busy) Qt.callLater(() => panel.run("status"));
            }
        }
        Component.onCompleted: Qt.callLater(loadValue)

        Process {
            id: task
            environment: ({"NIRIFLOW_LANG": SessionData.locale || Qt.locale().name})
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
                label: I18n.trFor("flowUpdate", "Project commit")
                value: panel.current.project ? panel.current.project.slice(0, 8)
                    + (localBox.plan && localBox.plan.target !== panel.current.project ? "  →  " + localBox.plan.target.slice(0, 8) : "") : ""
            }
            Version {
                label: I18n.trFor("flowUpdate", "DMS plugins")
                value: (panel.current.plugins || "").slice(0, 8)
                    + (localBox.plan?.sync ? "  →  " + localBox.plan.plugins.slice(0, 8) : "")
            }
            Version {
                visible: !!panel.current.guard
                label: I18n.trFor("flowUpdate", "Remote Desktop")
                value: localBox.plan?.guard ? I18n.trFor("flowUpdate", "Update available") : I18n.trFor("flowUpdate", "Installed")
            }
            Version {
                visible: !!panel.current.dpms
                label: I18n.trFor("flowUpdate", "Niri privacy patch")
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
                text: !localBox.plan ? I18n.trFor("flowUpdate", "Checking for project updates…") : localBox.plan.actions.length
                    ? I18n.trFor("flowUpdate", "Update includes: ") + localBox.plan.actions.join(I18n.trFor("flowUpdate", ", ")) : I18n.trFor("flowUpdate", "Up to date")
            }
            Caption {
                text: I18n.trFor("flowUpdate", "Tracks main and keeps personal settings. ")
                    + (localBox.plan?.relogin ? I18n.trFor("flowUpdate", "Sign in again to apply changes. Your session will stay open.") : I18n.trFor("flowUpdate", "System packages are updated separately."))
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: I18n.trFor("flowUpdate", "Update NiriFlow")
                    enabled: !panel.busy && !!localBox.plan?.actions?.length
                    onClicked: panel.run("start", "project", panel.project.token)
                }
                DButton {
                    text: I18n.trFor("flowUpdate", "Check again")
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
            Heading { text: I18n.trFor("flowUpdate", "Compatibility") }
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
                Cell { text: I18n.trFor("flowUpdate", "Component") }
                Cell { text: I18n.trFor("flowUpdate", "Installed") }
                Cell { text: I18n.trFor("flowUpdate", "Upstream") }
                Cell { text: I18n.trFor("flowUpdate", "Status") }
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
                text: (panel.health.time ? panel.stamp(panel.health.time) + I18n.trFor("flowUpdate", " · Last upstream check. ") : "")
                    + I18n.trFor("flowUpdate", "Niri and DMS are tested together. System updates use your distribution’s repositories.")
                    + (panel.health.time && (panel.health.rows || []).some(r => r.latest === "—") ? I18n.trFor("flowUpdate", " Some versions could not be retrieved.") : "")
            }
            DButton {
                text: panel.action === "compatibility" ? I18n.trFor("flowUpdate", "Checking…") : I18n.trFor("flowUpdate", "Refresh compatibility")
                variant: "tonal"
                enabled: !panel.busy
                onClicked: panel.run("compatibility")
            }
        }

        Group {
            id: upstreamBox
            readonly property var probe: panel.health.adaptation || ({})
            readonly property string phase: probe.state || "unavailable"
            readonly property bool running: phase === "running"
            readonly property bool conflict: phase === "failed" && ["display", "input"].includes(probe.step)
            readonly property bool hasRun: /^[1-9][0-9]*$/.test(String(probe.run || ""))
            readonly property string stepLabel: ({
                source: I18n.trFor("flowUpdate", "Release or source verification failed"),
                display: I18n.trFor("flowUpdate", "Display patch conflict"),
                input: I18n.trFor("flowUpdate", "Local input patch conflict"),
                dependencies: I18n.trFor("flowUpdate", "Dependency verification failed"),
                environment: I18n.trFor("flowUpdate", "Build environment failed"),
                build: I18n.trFor("flowUpdate", "Compilation failed"),
                test: I18n.trFor("flowUpdate", "Self-check failed"),
                publish: I18n.trFor("flowUpdate", "Candidate upload failed")
            })[probe.step] || I18n.trFor("flowUpdate", "Check failed")

            Heading { text: I18n.trFor("flowUpdate", "Niri patch compatibility") }
            Version {
                label: I18n.trFor("flowUpdate", "Patch baseline → upstream release")
                value: (upstreamBox.probe.baseline || "—") + "  →  " + (upstreamBox.probe.upstream || "—")
            }
            Version {
                visible: !!upstreamBox.probe.version
                label: I18n.trFor("flowUpdate", "Tested source")
                value: (upstreamBox.probe.version || "") + " · " + (upstreamBox.probe.revision || "")
            }
            Caption {
                font.weight: Font.DemiBold
                color: upstreamBox.phase === "failed" ? Theme.error : Theme.primary
                text: ({
                    baseline: I18n.trFor("flowUpdate", "Current baseline passed"),
                    candidate: I18n.trFor("flowUpdate", "Build passed · Hardware verification pending"),
                    running: I18n.trFor("flowUpdate", "Testing upstream release…"),
                    outdated: I18n.trFor("flowUpdate", "Waiting for a test of the latest release"),
                    unconfirmed: I18n.trFor("flowUpdate", "Build passed · Latest release unknown"),
                    missing: I18n.trFor("flowUpdate", "No test for this project commit"),
                    incomplete: I18n.trFor("flowUpdate", "Test incomplete"),
                    failed: upstreamBox.stepLabel
                })[upstreamBox.phase] || I18n.trFor("flowUpdate", "Upstream test unavailable")
            }
            Caption {
                text: upstreamBox.conflict
                    ? I18n.trFor("flowUpdate", "The report lists the patch and files to review. The installed build is unchanged.")
                    : I18n.trFor("flowUpdate", "CI checks the latest stable Niri after pushes and every week. Candidates need manual review and never replace the installed patch.")
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: I18n.trFor("flowUpdate", "Refresh results")
                    enabled: !panel.busy
                    variant: "tonal"
                    onClicked: panel.run("compatibility")
                }
                DButton {
                    text: I18n.trFor("flowUpdate", "View report")
                    visible: upstreamBox.hasRun
                    variant: "tonal"
                    onClicked: Qt.openUrlExternally("https://github.com/JinhuaXiao02/niriflow/actions/runs/" + upstreamBox.probe.run)
                }
            }
        }

        Group {
            Heading { text: I18n.trFor("flowUpdate", "Pinned patch builds") }
            Version {
                label: I18n.trFor("flowUpdate", "CI · Current commit")
                value: ({"pass": I18n.trFor("flowUpdate", "Passed"), "fail": I18n.trFor("flowUpdate", "Failed"), "running": I18n.trFor("flowUpdate", "Running"), "missing": I18n.trFor("flowUpdate", "No record"),
                         "incomplete": I18n.trFor("flowUpdate", "Incomplete")})[panel.health.ci] || I18n.trFor("flowUpdate", "Unavailable")
            }
            Version { label: I18n.trFor("flowUpdate", "Local · Niri privacy"); value: panel.localBuild("niri") }
            Version { label: I18n.trFor("flowUpdate", "Local · Lamco"); value: panel.localBuild("lamco") }
            Caption {
                text: (panel.health.built ? I18n.trFor("flowUpdate", "Local check: ") + panel.stamp(panel.health.built) + I18n.trFor("flowUpdate", ". ") : "")
                    + I18n.trFor("flowUpdate", "CI tests pinned versions weekly and after pushes. Passing builds do not verify newer versions or physical displays.")
            }
            DButton {
                text: I18n.trFor("flowUpdate", "Test patches locally")
                variant: "tonal"
                enabled: !panel.busy
                onClicked: panel.run("check", "build")
            }
        }

        ConfirmBox { visible: panel.confirmPlan.kind === "build" }

        Group {
            Heading { text: I18n.trFor("flowUpdate", "Recovery") }
            Caption {
                text: (panel.canUndo ? I18n.trFor("flowUpdate", "Undo the latest project update made from this page. ") : I18n.trFor("flowUpdate", "No restore point yet. A backup is created before the next project update. "))
                    + I18n.trFor("flowUpdate", "System packages, drivers and the kernel stay unchanged.")
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: I18n.trFor("flowUpdate", "Undo project update")
                    enabled: !panel.busy && panel.canUndo
                    variant: "tonal"
                    onClicked: panel.run("check", "rollback")
                }
                DButton {
                    text: I18n.trFor("flowUpdate", "Use stock Niri")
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
                text: confirmation.kind === "build" ? I18n.trFor("flowUpdate", "Confirm local build")
                    : confirmation.kind === "stock" ? I18n.trFor("flowUpdate", "Confirm compositor switch") : I18n.trFor("flowUpdate", "Confirm undo")
            }
            Caption {
                text: (confirmation.plan.actions || []).join(" · ") + "\n"
                    + (confirmation.kind === "build" ? I18n.trFor("flowUpdate", "Temporary builds need internet access, development tools and several GB of free space. No services are installed or started.")
                        : confirmation.kind === "stock" ? I18n.trFor("flowUpdate", "Plugins, Lamco and personal settings stay in place. Your current session stays open.")
                        : I18n.trFor("flowUpdate", "Restore ") + (confirmation.plan.target || "").slice(0, 8) + I18n.trFor("flowUpdate", " (") + panel.stamp(confirmation.plan.time)
                          + I18n.trFor("flowUpdate", "). Conflicting changes stop the restore. Sign in again to apply desktop changes."))
            }
            RowLayout {
                DButton {
                    text: confirmation.kind === "build" ? I18n.trFor("flowUpdate", "Start tests") : I18n.trFor("flowUpdate", "Confirm")
                    enabled: !panel.busy
                    onClicked: panel.run("start", confirmation.kind, panel.confirmPlan.token)
                }
                DButton {
                    text: I18n.trFor("flowUpdate", "Cancel")
                    variant: "tonal"
                    onClicked: panel.confirmPlan = {}
                }
            }
        }

        ConfirmBox { visible: ["rollback", "stock"].includes(panel.confirmPlan.kind) }

        Group {
            id: pkgBox
            readonly property var plan: panel.system.plan
            Heading { text: I18n.trFor("flowUpdate", "System updates") }
            Version {
                label: I18n.trFor("flowUpdate", "Stock Niri")
                value: (panel.current.niri || "") + (pkgBox.plan && pkgBox.plan.niri !== panel.current.niri ? "  →  " + pkgBox.plan.niri : "")
            }
            Version {
                label: "DMS"
                value: (panel.current.dms || "") + (pkgBox.plan && pkgBox.plan.dms !== panel.current.dms ? "  →  " + pkgBox.plan.dms : "")
            }
            Caption {
                text: panel.arch ? I18n.trFor("flowUpdate", "CachyOS and Arch upgrade the entire system, including available kernel and driver updates.")
                                 : I18n.trFor("flowUpdate", "Update Niri, DMS and required dependencies from your distribution.")
            }
            Caption {
                visible: !!pkgBox.plan || (panel.checking && panel.target === "system")
                color: Theme.primary
                text: !pkgBox.plan ? I18n.trFor("flowUpdate", "Checking repositories…") : !pkgBox.plan.actions.length ? I18n.trFor("flowUpdate", "No updates available")
                    : (pkgBox.plan.count ? I18n.trFor("flowUpdate", "Updates: ") + pkgBox.plan.count + I18n.trFor("flowUpdate", " packages  ·  ") : "") + pkgBox.plan.commands.join("  ·  ") + I18n.trFor("flowUpdate", "\nReview and approve the package list in the terminal. Save your work first.")
            }
            Flow {
                Layout.fillWidth: true
                Layout.preferredHeight: childrenRect.height
                spacing: Theme.spacingS
                DButton {
                    text: I18n.trFor("flowUpdate", "Check system updates")
                    variant: "tonal"
                    enabled: !panel.busy
                    onClicked: panel.run("check", "system")
                }
                DButton {
                    text: panel.arch ? I18n.trFor("flowUpdate", "Confirm full upgrade") : I18n.trFor("flowUpdate", "Confirm package updates")
                    visible: !!pkgBox.plan?.actions?.length
                    enabled: !panel.busy
                    onClicked: panel.run("start", "system", panel.system.token)
                }
            }
        }
    }
}
