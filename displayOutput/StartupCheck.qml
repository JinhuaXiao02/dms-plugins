import QtQuick
import qs.Common
import qs.Services

// Activation gate: the plugin drives outputs through niri or Hyprland only.
QtObject {
    function check() {
        if (CompositorService.isNiri || CompositorService.isHyprland)
            return null;
        return {
            "title": (I18n.trFor("displayOutput", "Display Output requires Niri or Hyprland")),
            "details": (I18n.trFor("displayOutput", "This plugin uses niri msg or hyprctl eval. It supports Niri and Hyprland 0.57 or later."))
        };
    }
}
