#!/usr/bin/env bash
# Optional per-user override for the locally built 1.4.6 daemon.
set -euo pipefail
msg() {
    case "${NIRIFLOW_INSTALL_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in
        zh|zh_*|zh-*|zh.*) echo "$1" ;;
        *) echo "$2" ;;
    esac
}
if (( EUID == 0 || $# != 1 )); then
    echo 'Usage as a regular user: use-lamco-disconnect.sh BUILD_DIRECTORY' >&2
    exit 1
fi
umask 077
cd -- "$1"
unit=app-io.lamco.rdp-server.service
base=$HOME/.local/lib/dms-lamco-1.4.6
drop=$HOME/.config/systemd/user/$unit.d/80-dms-disconnect.conf
undo=$HOME/.local/bin/lamco-rdp-rollback
for file in "$base" "$drop" "$undo"; do
    if [[ -e $file || -L $file ]]; then echo "Already exists: $file" >&2; exit 1; fi
done
[[ $(/usr/bin/lamco-rdp-server --version | head -1) == 'lamco-rdp-server 1.4.6' ]]
[[ $(target/release/lamco-rdp-server --version | head -1) == 'lamco-rdp-server 1.4.6' ]]
grep -aFq 'DMS capture: fresh frame sent' target/release/lamco-rdp-server
grep -aFq 'DMS capture: released idle stream' target/release/lamco-rdp-server
grep -aFq 'Desktop disconnect: Deactivate All queued' target/release/lamco-rdp-server
grep -aFq 'NiriFlow pointer' target/release/lamco-rdp-server
grep -aFq 'NiriFlowDesktop' target/release/lamco-rdp-server
grep -q 'ProtocolIndependentCode::RpcInitiatedDisconnect,' src/main.rs
grep -Fq 'Desktop disconnect: Deactivate All queued' vendor/ironrdp-server/src/server.rs
[[ $(systemctl --user show "$unit" -p LoadState --value) == loaded ]]
[[ $(systemctl --user show "$unit" -p ActiveState --value) == inactive ]] || {
    msg '请先在控制中心关闭远程桌面，再安装用户级覆盖配置。' 'Stop Remote Desktop in Control Center before installing the user override.' >&2
    exit 1
}
mkdir -p "$base" "$(dirname "$drop")" "$HOME/.local/bin"
install -m700 target/release/lamco-rdp-server "$base/lamco-rdp-server"
install -m600 LICENSE "$base/LICENSE"
cat >"$base/launch" <<'SH'
#!/bin/bash
if [[ $(/usr/bin/lamco-rdp-server --version 2>/dev/null | head -1) == 'lamco-rdp-server 1.4.6' && -x "$HOME/.local/lib/dms-lamco-1.4.6/lamco-rdp-server" ]];then
    exec "$HOME/.local/lib/dms-lamco-1.4.6/lamco-rdp-server" --dbus-service
fi
exec /usr/bin/lamco-rdp-server --dbus-service
SH
cat >"$undo" <<'SH'
#!/bin/bash
set -euo pipefail
msg() {
    case "${NIRIFLOW_INSTALL_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in
        zh|zh_*|zh-*|zh.*) echo "$1" ;;
        *) echo "$2" ;;
    esac
}
unit=app-io.lamco.rdp-server.service
drop=$HOME/.config/systemd/user/$unit.d/80-dms-disconnect.conf
[[ -f $drop ]] || { msg '当前已使用发行版服务。' 'Already using the distribution service.'; exit 0; }
grep -Fxq 'ExecStart=%h/.local/lib/dms-lamco-1.4.6/launch' "$drop"
running=no
if systemctl --user is-active --quiet "$unit"; then
    test "$(busctl --user --auto-start=no get-property io.lamco.RdpServer /io/lamco/RdpServer io.lamco.RdpServer.Manager ActiveConnections)" = "u 0" || { msg '正在连接或无法确认，请断开后重试。' 'Active or unknown connections. Disconnect and try again.';exit 1; }
    running=yes
fi
mv "$drop" "$HOME/.local/lib/dms-lamco-1.4.6/disabled.conf"
systemctl --user daemon-reload
if [[ $running == yes ]]; then systemctl --user restart "$unit"; fi
msg '已恢复发行版 Lamco，未修改自启。' 'Restored the distribution Lamco service. Autostart unchanged.'
SH
chmod 700 "$base/launch" "$undo"
printf '%s\n' '[Service]' 'ExecStart=' 'ExecStart=%h/.local/lib/dms-lamco-1.4.6/launch' >"$drop"
systemctl --user daemon-reload
msg "已配置，下一次手动启动服务时生效。恢复原版请运行 $undo" "Setup complete. Start the service manually to apply. Restore with $undo"
