import QtQuick
import Quickshell
import qs.Modules.Plugins

PluginComponent {
    id: root
    pluginId: "flowSearch"
    pillIcon: "search"
    pillClickAction: () => {
        if (root.pluginService)
            Quickshell.execDetached(["python3", "-IB", root.pluginService.getPluginPath("flowSearch") + "/launcher.py"]);
    }
    pillRightClickAction: () => Quickshell.execDetached(["dms", "ipc", "call", "settings", "openWith", "plugin:flowSearch"])
}
