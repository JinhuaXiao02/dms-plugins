import QtQuick
import qs.Common
import qs.DCommon.Widgets
import "../js/Config.js" as Config

// Output transform: 0-3 rotate 0/90/180/270°, 4-7 the same flipped.
SettingRow {
    id: root

    required property var mon
    property var tracker: null

    signal transformRequested(int transform)

    label: Config.labels(I18n).rows.rotation

    DDropdown {
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        dropdownWidth: width
        transientSurfaceTracker: root.tracker
        options: Config.labels(I18n).rotations
        currentValue: Config.labels(I18n).rotations[root.mon.transform] || Config.labels(I18n).rotations[0]
        onValueChanged: value => {
            const t = Config.labels(I18n).rotations.indexOf(value);
            if (t >= 0 && t !== root.mon.transform)
                root.transformRequested(t);
        }
    }
}
