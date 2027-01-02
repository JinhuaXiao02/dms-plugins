import QtQuick
import qs.Common
import qs.Widgets
import qs.Modules.Plugins
import "js/Config.js" as Config

PluginSettings {
    id: root
    pluginId: Config.pluginId

    StyledText {
        width: parent.width
        text: I18n.trFor("displayOutput", "Display Output settings")
        font.pixelSize: Theme.fontSizeLarge
        font.weight: Font.Bold
        color: Theme.surfaceText
    }

    StyledText {
        width: parent.width
        text: I18n.trFor("displayOutput", "Arrange displays, adjust resolution, refresh rate, scale, orientation and brightness, or mirror an output on Niri and Hyprland. Confirm changes to layout, resolution, refresh rate and rotation. Other changes are saved immediately. DMS remembers each display setup. To recognize a display across different ports, choose Model in DMS Settings → Displays.")
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.surfaceVariantText
        wrapMode: Text.WordWrap
    }

    ToggleSetting {
        settingKey: "autoFallback"
        label: I18n.trFor("displayOutput", "Restore a display automatically")
        description: I18n.trFor("displayOutput", "If all displays are off, turn one back on. Prefer the built-in display.")
        defaultValue: Config.fallback.enabledByDefault
    }

    ToggleSetting {
        settingKey: "restoreWorkspaces"
        label: I18n.trFor("displayOutput", "Move workspaces with displays")
        description: I18n.trFor("displayOutput", "Move workspaces and windows to an active display when turning a display off or mirroring it. Return them when restoring the layout.")
        defaultValue: true
    }

    ToggleSetting {
        settingKey: "showDdc"
        label: I18n.trFor("displayOutput", "Brightness and DDC/CI")
        description: I18n.trFor("displayOutput", "Adjust the built-in backlight. Install ddcutil to control brightness and contrast on supported external displays.")
        defaultValue: true
    }
}
