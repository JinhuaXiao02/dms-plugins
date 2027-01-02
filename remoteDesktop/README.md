# Remote Desktop

English · [简体中文](README.zh-CN.md)

Control [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/) from DMS. The plugin uses the current user’s systemd service and D-Bus session. It does not install a server, set credentials or open a firewall port.

## Set up

1. [Install the plugins](../README.md) and enable **Remote Desktop** in DMS Settings → Plugins. Add it to the bar and Control Center.
2. Configure credentials in Lamco and review the allowed network sources. The plugin needs Python, systemd and iproute2. Install gdbus for live status updates.
3. Use the main switch to start or stop the service. **Start at login** controls future sessions independently.

For the full integration, run `./niriflow rdp` in [NiriFlow](https://github.com/JinhuaXiao02/niriflow) while disconnected. It builds a patched Lamco 1.4.6 locally and installs the session monitor. Review [third-party terms](../NOTICE.md) before building. Keep the distribution package for authentication and the management UI.

## Disconnect a client

Click the orange stop button in the bar to end the current connection. The listener stays available. The button can appear during connection setup, so its presence alone does not prove authentication. The helper checks the connection ID again before disconnecting and refuses ambiguous requests.

The local build sends the RDP disconnect sequence to clients. Clients may initiate a new login. To block subsequent connections, stop the service. The monitor can lock the desktop after the last authenticated client leaves, independently of privacy mode. Mobile clients normally receive a cursor in the video stream. Desktop clients normally draw their own.

## Privacy and display changes

Select `./niriflow rdp --rdp-backend dpms` with Niri 26.12 and sign in again. Enable privacy in the panel for this login. Preview requests five seconds of display power-off without blocking input. During authenticated capture, the patched compositor can power off local displays and pause local keyboard, mouse and touchpad input.

**Press Ctrl+Alt+Esc on the physical keyboard** to restore input and request a disconnect. If monitoring stops, the input lease expires after 1.5 seconds. Touchscreens, other input paths, drivers and hotplug may still wake a display. Check the physical screens before relying on privacy mode. Display power-off cannot replace a session lock.

Disconnect before switching between internal and external displays. If the old output disappears and exactly one different output remains, the monitor refreshes the idle listener after the layout settles. Wait about five seconds before reconnecting, or fifteen after rapid changes. Do not type credentials into a frozen view.

## Restore

Use `./niriflow rdp --rdp-backend niri` to return to stock Niri, or `./niriflow rdp --rollback` to restore the previous remote integration. For a manual server-only build, see the [build script](../tools/build-lamco-disconnect.sh) and [user override](../tools/use-lamco-disconnect.sh). Use `~/.local/bin/lamco-rdp-rollback` to restore the distribution server while disconnected.
