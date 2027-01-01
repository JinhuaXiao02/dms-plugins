import QtQuick
import Quickshell.Io
import qs.Common
import qs.Services
import qs.Modules.Plugins

// This surface runs in the existing DMS shell. Only expose presentation values
// and settings navigation, never arbitrary launcher actions or clipboard data.
PluginComponent {
    pluginId: "flowSearch"

    IpcHandler {
        target: "flowSearch"

        function colors(): string {
            return JSON.stringify({
                mode: Theme.isLightMode ? "light" : "dark",
                primary: String(Theme.primary),
                surface_container_lowest: String(Theme.surfaceContainerLowest),
                surface_container: String(Theme.surfaceContainer),
                on_surface: String(Theme.surfaceText)
            });
        }

        function settings(query: string): string {
            if (!query.trim() || !SettingsData.getBuiltInPluginSetting("dms_settings_search", "enabled", true))
                return "[]";
            const rows = AppSearchService.getBuiltInLauncherItems("dms_settings_search", query.slice(0, 160), false);
            return JSON.stringify(rows.slice(0, 12).map(entry => ({
                name: entry.name,
                comment: entry.comment || "",
                action: entry.action
            })));
        }

        function pinyin(query: string): string {
            if (!/^[a-z0-9]{1,40}$/i.test(query) || !PluginService.isPluginLoaded("pinyinAppSearch"))
                return "[]";
            const rows = AppSearchService.getPluginItemsForPlugin("pinyinAppSearch", query);
            return JSON.stringify(rows.map(r => r.action).filter(s => typeof s === "string" && s.startsWith("app:")).map(s => s.slice(4)));
        }

        function navigate(action: string): string {
            if (!/^settings_(nav:[0-9]+:|page:)[A-Za-z0-9_.:-]+$/.test(action))
                return "INVALID";
            return AppSearchService.executeBuiltInLauncherItem({action: action}) ? "OK" : "UNAVAILABLE";
        }
    }
}
