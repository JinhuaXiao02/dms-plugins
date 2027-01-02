"""Small, unprivileged bridge from DMS to the current user's Lamco service."""
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from privacy import tr

UNIT = "app-io.lamco.rdp-server.service"
SOCKET = UNIT.removesuffix(".service") + ".socket"
MANAGER = ("io.lamco.RdpServer", "/io/lamco/RdpServer", "io.lamco.RdpServer.Manager")


def run(*cmd, timeout=4):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                            env={**os.environ, "LC_ALL": "C"})
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:220] or tr("Command failed", "命令执行失败"))
    return result.stdout.strip()


def addresses(host, port):
    if host not in ("*", "::", "0.0.0.0"):
        label = tr("Local only", "仅本机") if ipaddress.ip_address(host).is_loopback else tr("Specific address", "指定地址")
        return [{"label": label, "value": f"[{host}]:{port}" if ":" in host else f"{host}:{port}"}]
    entries = []
    for dev in json.loads(run("ip", "-j", "-4", "address", "show", "up")):
        name = dev["ifname"]
        if name.startswith(("lo", "docker", "veth", "virbr", "br-", "vnet")):
            continue
        for info in dev.get("addr_info", []):
            if info.get("scope") == "global":
                label = "Tailscale" if name == "tailscale0" else name
                entries.append({"label": label, "value": f"{info['local']}:{port}"})
    return sorted(entries, key=lambda e: e["label"] != "Tailscale")


def connections():
    # Keep peer addresses and usernames out of the shell, logs and command line.
    result = json.loads(run("busctl", "--user", "--auto-start=no", "--json=short",
                            "call", *MANAGER, "GetConnections"))
    if result.get("type") != "a(ssst)":
        raise ValueError(tr("Unexpected Lamco connection list", "Lamco 连接列表格式异常"))
    return [row[0] for row in result["data"][0]]


def request_disconnect(expected):
    # A stale button must never disconnect a replacement client. Lamco 1.4.6
    # accepts only one active session. Don't guess if the list is ambiguous.
    if not expected or connections() != [expected]:
        return tr("Session changed. No new client was disconnected.", "远程连接已变化，未断开任何新连接")
    reply = run("busctl", "--user", "--auto-start=no", "call", *MANAGER,
                "DisconnectClient", "ss", expected, "Disconnected by desktop user")
    if reply != "b true":
        return tr("Lamco rejected the disconnect request", "Lamco 未接受断开请求")
    return None


def disconnect(expected):
    error = request_disconnect(expected)
    if error:
        return dict(status(), error=error)
    # The reply only confirms queueing. Clients on slow links can take tens
    # of seconds to close. Observe the original ID, never resend the command.
    deadline = time.monotonic() + 35
    delay = 0.15
    while True:
        time.sleep(delay)
        try:
            remaining = connections()
        except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError, subprocess.TimeoutExpired):
            remaining = None
        if remaining is not None and expected not in remaining:
            after = status()
            if remaining or after["clients"] > 0:
                after["warning"] = tr("Original session ended. A new client connected.", "原连接已断开，检测到新连接")
            elif not after["running"]:
                after["warning"] = tr("Session ended and the server stopped", "原连接已结束，远程桌面服务已停止")
            return after
        if time.monotonic() >= deadline:
            return dict(status(), warning=tr("Disconnect requested. Check connection status to confirm.", "断开请求已提交，仍未确认结果，请检查连接状态"))
        delay = min(1.0, delay * 2)


def status():
    fields = "Id,LoadState,UnitFileState,ActiveState,MainPID"
    props = run("systemctl", "--user", "show", "-p", fields, UNIT, SOCKET)
    units = {}
    for block in props.split("\n\n"):
        attrs = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        units[attrs.get("Id")] = attrs
    service = units.get(UNIT, {})
    active = service.get("ActiveState")
    loaded = service.get("LoadState") == "loaded"
    running = active == "active"
    socket = units.get(SOCKET, {}).get("ActiveState") == "active"
    result = dict(available=loaded, running=running, socket=socket, listening=False,
                  autostart=service.get("UnitFileState") == "enabled",
                  pending=active in ("activating", "deactivating", "reloading"),
                  failed=active == "failed", clients=-1, connection="", endpoints=[], listen="")
    if not running:
        return result
    # Never let a read-only probe start the server via D-Bus activation.
    try:
        data = run("busctl", "--user", "--auto-start=no", "get-property",
                   *MANAGER, "ActiveConnections", "ListenAddress")
        count, addr = data.splitlines()
        result.update(clients=int(count.split()[1]), listen=json.loads(addr[2:]))
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
        pass
    if result["clients"] > 0:
        try:
            ids = connections()
            if len(ids) == 1:
                result["connection"] = ids[0]
            elif not ids:
                result["clients"] = 0
            else:
                result["warning"] = tr("Multiple clients detected. Cannot identify the current session.", "存在多个连接，无法确定当前会话")
        except (OSError, RuntimeError, ValueError, TypeError, IndexError, KeyError, subprocess.TimeoutExpired):
            result["warning"] = tr("Cannot read the Lamco connection ID", "无法读取 Lamco 连接标识")
    pid = int(service.get("MainPID", 0))
    try:
        rows = run("ss", "-Hlnpt").splitlines()
        local = next((r.split()[3] for r in rows if pid and f"pid={pid}," in r), "")
        if local:
            host, port = local.rsplit(":", 1)
            result.update(listening=True, listen=local)
            result["endpoints"] = addresses(host.strip("[]"), port)
    except (OSError, RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
        result["warning"] = tr("Cannot read the listening address. Check iproute2.", "无法读取监听地址，请检查 iproute2")
    return result


def dispatch(action, expected=None):
    if action == "disconnect":
        return disconnect(expected)
    before = status()
    if action == "status":
        return before
    if action not in ("start", "stop", "confirm-stop", "enable", "disable"):
        raise ValueError(tr("Unsupported action", "不支持的操作"))
    if not before["available"] or before["pending"]:
        raise ValueError(tr("Check whether Lamco is installed and ready", "请检查 Lamco 服务是否已安装或正在切换"))
    if action in ("stop", "confirm-stop"):
        if before["socket"]:
            raise ValueError(tr("Socket activation is still listening. Check the Lamco socket.", "按需启动套接字仍在监听，请先检查 Lamco socket"))
        if before["clients"] != 0 and before["running"] and action == "stop":
            return dict(before, confirm=True)
        action = "stop"
    run("systemctl", "--user", action, UNIT, timeout=20)
    after = status()
    field = "running" if action in ("start", "stop") else "autostart"
    if after[field] != (action in ("start", "enable")):
        after["error"] = tr("Service state did not change. Check the Lamco user service.", "状态未按预期改变，请检查 Lamco 用户服务")
    return after


if __name__ == "__main__":
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        sys.dont_write_bytecode = True
        import privacy
        action = sys.argv[1]
        if action in ("privacy-on", "privacy-off", "privacy-preview", "lock-on", "lock-off"):
            privacy.control(action)
            result = status()
        else:
            result = dispatch(action, sys.argv[2] if len(sys.argv) > 2 else None)
        result["privacy"] = privacy.status()
        result["autoLock"] = not privacy.DISABLED.exists()
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
