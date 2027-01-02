import QtQuick

// DMS requires a component surface for a settings page. No startup checks,
// timers, privilege requests or IPC endpoints run outside that page.
Item {
    required property string pluginId
    required property var pluginService
    visible: false
}
