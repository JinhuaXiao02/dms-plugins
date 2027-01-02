"""NiriFlow per-login DPMS input guard and legacy Biri support."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

# This file is also installed with rdp.py outside DMS.
def tr(english, chinese):
    code = (os.getenv("NIRIFLOW_LANG") or os.getenv("LC_ALL") or
            os.getenv("LC_MESSAGES") or os.getenv("LANG", ""))
    return chinese if re.match(r"^zh(?:[_.-]|$)", code, re.I) else english


ROOT = Path.home() / ".local/lib/niriflow/rdp-privacy"
def session_binary():
    # A running session may still use the old slot after a staged update.
    match = re.search(r"\.(\d+)\.sock$", os.environ.get("NIRI_SOCKET", ""))
    if match:
        try:
            if (ROOT / "niri.alt").samefile(f"/proc/{match[1]}/exe"):
                return ROOT / "niri.alt"
        except OSError:
            pass
    return ROOT / "niri"


BINARY = session_binary()
SESSION = ROOT / "session.kdl"
MASK = ROOT / "privacy.kdl"
ACTIVE = ROOT / "active.kdl"
SERVICE = "niriflow-rdp-privacy.service"
BUS = "io.lamco.RdpServer"
RUNTIME = Path(os.getenv("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "niriflow-rdp"
CONTROL = ROOT / "niri-dpms"
LEASE = RUNTIME / "local-control"
STATE = RUNTIME / "state.json"
REQUEST = RUNTIME / "display.json"
DISABLED = Path.home() / ".config/niriflow/rdp-auto-lock.disabled"
FAILURES = (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError)


def run(*args, timeout=3):
    return subprocess.run(args, check=True, timeout=timeout, capture_output=True,
                          text=True, env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout.strip()


def compositor():
    """Tie observations to this login, including official Niri after fallback."""
    match = re.search(r"\.(\d+)\.sock$", os.environ.get("NIRI_SOCKET", ""))
    if match and (ROOT / ".managed").is_file():
        pid = int(match[1])
        for binary in (CONTROL, BINARY, Path("/usr/bin/niri")):
            try:
                if binary.samefile(f"/proc/{pid}/exe"):
                    return pid
            except OSError:
                continue
    return 0


def local_control():
    pid = compositor()
    try:
        return bool(pid and CONTROL.samefile(f"/proc/{pid}/exe"))
    except OSError:
        return False


def publish(login=None):
    # Nothing persists across logins. Expiry is checked inside Niri even if
    # the worker is killed without running cleanup.
    if login is None:
        LEASE.unlink(missing_ok=True)
        return
    pid = compositor()
    if not pid:
        raise RuntimeError(tr("Niri session ended", "Niri 会话已结束"))
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=RUNTIME, delete=False) as stream:
        stream.write(f"{pid} {login[0]} {login[1]} {time.monotonic_ns()}")
    os.replace(stream.name, LEASE)


def can_mask():
    if local_control():
        return True
    pid = compositor()
    try:
        return bool(pid and SESSION.is_file() and MASK.is_file() and ACTIVE.is_file()
                    and BINARY.samefile(f"/proc/{pid}/exe"))
    except OSError:
        return False


def save(mode, masked=False, error=""):
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        path = Path(tmp) / "state"
        path.write_text(json.dumps(dict(socket=os.getenv("NIRI_SOCKET"), mode=mode,
                                        masked=masked, error=error)))
        os.replace(path, STATE)


def heartbeat_live():
    try:
        pid, owner, epoch, stamp = map(int, LEASE.read_text().split())
        return (pid == compositor() and owner > 0 and epoch > 0 and
                0 <= time.monotonic_ns() - stamp < 1_500_000_000)
    except (OSError, ValueError):
        return False


def status():
    managed = bool(compositor())
    ready = managed and can_mask()
    try:
        state = json.loads(STATE.read_bytes())
        if managed and state.get("socket") == os.environ.get("NIRI_SOCKET"):
            local = local_control()
            error = state["error"]
            if (local and not error and state["mode"] == "watch" and
                    state["masked"] and not heartbeat_live()):
                error = tr("No valid input protection signal. Check the physical display.", "未收到有效的输入保护信号，请核对本机屏幕")
            return dict(managed=True, localControl=local, ready=ready,
                        mode=state["mode"], masked=state["masked"], error=error)
    except (OSError, KeyError, ValueError, AttributeError, TypeError):
        pass
    return dict(managed=managed, localControl=local_control(), ready=ready, mode="off", masked=False, error="")


class Connections:
    def __init__(self):
        from gi.repository import Gio, GLib
        self.gio, self.glib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def query(self):
        # Never start Lamco just to discover its state.
        def call(name, path, interface, method, signature, values):
            return self.bus.call_sync(name, path, interface, method,
                                      self.glib.Variant(signature, values), None,
                                      self.gio.DBusCallFlags.NO_AUTO_START, 1200, None).unpack()[0]

        def dbus(method):
            return call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                        "org.freedesktop.DBus", method, "(s)", (BUS,))
        try:
            if not dbus("NameHasOwner"):
                return 0, 0, False
            owner = dbus("GetConnectionUnixProcessID")
            # ActiveConnections is populated before authentication. Only use
            # the login gate's latest admitted and activated desktop epoch.
            result = self.bus.call_sync(BUS, "/io/lamco/RdpServer", BUS + ".Manager",
                                        "NiriFlowDesktop", None, None,
                                        self.gio.DBusCallFlags.NO_AUTO_START, 1200, None).unpack()
            epoch, active = result
            return owner, epoch, active
        except self.glib.Error as exc:
            raise RuntimeError(tr("Cannot read Lamco connection status", "无法读取 Lamco 连接状态")) from exc


def journal(pid, since):
    text = run("journalctl", "--user", "--no-pager", "-b", "-o", "cat",
               f"_PID={pid}", "--since", f"@{since:.6f}", "-n", "200")
    if re.search(r"error compiling global|ShaderCompileError|error linking global", text, re.I):
        raise RuntimeError(tr("Privacy shader compilation failed", "防窥着色器编译失败"))
    return text


def load(path):
    # LoadConfigFile actions are ignored during ext-session-lock, even when
    # IPC reports success. Keep one watched root for both transitions.
    if path not in (MASK, SESSION):
        raise ValueError(tr("Unknown privacy configuration", "未知的防窥配置"))
    if local_control():
        if path == MASK:
            run(CONTROL, "msg", "action", "power-off-monitors")
        else:
            # Authorize only this explicit restore, even if a cast remains.
            publish((0, 0))
            try:
                run(CONTROL, "msg", "action", "power-on-monitors")
            finally:
                publish()
        return
    run(BINARY, "validate", "-c", path)
    pid = compositor()
    if not pid or not ACTIVE.is_file():
        raise RuntimeError(tr("Sign in to the Biri session again", "需要重新登录 Biri 实验会话"))
    content = f'include "{path.name}"\n'
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        pending = Path(tmp) / "active"
        pending.write_text(content)
        start = time.time()
        os.replace(pending, ACTIVE)
    # The watcher checks the root every 500 ms. Check restoration too.
    for delay in (.18, .25, .28, .4, .55, .8):
        time.sleep(delay)
        text = journal(pid, start)
        if any("loaded config from" in line and str(ACTIVE) in line
               for line in text.splitlines()) and ACTIVE.read_text() == content:
            return
    raise RuntimeError(tr("Biri did not confirm loading the ", "未确认 Biri 加载") + (tr("privacy mask", "防窥画面") if path == MASK else tr("normal display", "正常画面")))


def requested():
    try:
        data = json.loads(REQUEST.read_bytes())
        if data["socket"] == os.environ.get("NIRI_SOCKET"):
            if data["mode"] == "watch":
                return "watch"
            if data["mode"] == "preview" and time.monotonic() < data["until"]:
                return "preview"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "off"


def set_mode(mode):
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        pending = Path(tmp) / "request"
        pending.write_text(json.dumps(dict(socket=os.environ["NIRI_SOCKET"], mode=mode,
                                           until=time.monotonic() + 5)))
        os.replace(pending, REQUEST)


def secure(timeout=1.5):
    # "shouldLock" and logind LockedHint can both precede the compositor
    # acknowledging ext-session-lock. Never reveal the desktop on either.
    try:
        info = json.loads(run("dms", "ipc", "call", "lock", "status", timeout=timeout))
        return (info.get("sessionLockSecure") is True and
                info.get("sessionLockLocked") is True and not info.get("releasing"))
    except FAILURES + (AttributeError,):
        return False


def lock():
    if secure():
        return True
    try:
        run("dms", "ipc", "call", "lock", "lock", timeout=2)
    except FAILURES:
        try:
            run("loginctl", "lock-session", os.environ["XDG_SESSION_ID"], timeout=2)
        except FAILURES:
            return False
    for delay in (.08, .15, .25, .4, .6, 1):
        time.sleep(delay)
        if secure():
            return True
    return False


def ended(previous, current):
    if previous is None:
        return False
    # Lamco 1.4.6 admits one desktop at a time. If a replacement was
    # admitted between polls, the earlier session ended even if the
    # client reconnected immediately. Never unmask over its replacement.
    if previous[2]:
        return not current[2] or previous[:2] != current[:2]
    return (not current[2] and current[0] == previous[0]
            and current[1] > previous[1])


def checkpoint(previous, pending, temporary):
    """Only numeric session identity and outstanding work; never client details."""
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as tmp:
        p = Path(tmp) / "next"
        p.write_text(json.dumps(dict(socket=os.environ["NIRI_SOCKET"], previous=previous,
                                     pending=pending, temporary=temporary)))
        os.replace(p, RUNTIME / "checkpoint.json")


def resume():
    try:
        record = json.loads((RUNTIME / "checkpoint.json").read_bytes())
        if record["socket"] == os.environ["NIRI_SOCKET"]:
            pid, epoch, active = record["previous"]
            if type(pid) is int and type(epoch) is int and type(active) is bool:
                return (pid, epoch, active), record["pending"] is True, record["temporary"] is True
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None, False, False


def applied_mask():
    if local_control():
        return status()["masked"]
    # A kill can land between changing the watched file and updating state.
    try:
        return ACTIVE.read_text().strip() == 'include "privacy.kdl"'
    except OSError:
        return status()["masked"]


def disconnect_failed_session(expected):
    # Never stop or restart a listener. Match both the admitted desktop epoch
    # and the service's connection ID. Don't block cleanup waiting for TCP.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import rdp
    try:
        ids = rdp.connections()
        if len(ids) == 1 and Connections().query() == expected:
            if rdp.request_disconnect(ids[0]):
                print(tr("Connection changed or the disconnect request was rejected", "原连接已变化或断开请求未被接受"), file=sys.stderr)
    except FAILURES + (IndexError, TypeError):
        print(tr("Cannot verify the connection. Keeping the listener and desktop protection active.", "无法确认原连接，保留监听并继续保护桌面"), file=sys.stderr)


def cleanup(failed):
    if local_control():
        publish()
    if not compositor():
        return
    previous, pending, temporary = resume()
    shielding = can_mask()
    masked = shielding and applied_mask()
    try:
        current = Connections().query()
    except FAILURES:
        current = previous
    if current is not None:
        if ended(previous, current) and not DISABLED.exists():
            pending = True
        if current[2] and failed:
            # A crashed monitor must not leave an unguarded session behind.
            pending |= not DISABLED.exists() or masked or requested() == "watch"
        checkpoint(current, pending, temporary)
    if not pending and not masked:
        save(requested())
        return
    if pending and not masked and shielding:
        try:
            load(MASK)
            masked = True
        except FAILURES:
            print(tr("Masking failed. Still requesting a lock.", "临时遮挡失败，仍将请求锁屏"), file=sys.stderr)
    if failed and current and current[2] and (masked or pending):
        disconnect_failed_session(current)
    if pending:
        if not lock():
            save(requested(), masked, tr("Lock not confirmed. Retrying when monitoring resumes.", "安全锁屏未确认，恢复监控后重试"))
            return
        # Do not clear pending here: the replacement checks DMS and the
        # latest epoch before it can restore the normal display.
    if masked and (failed or (current and current[2])):
        # A clean guard restart is not a remote disconnect. Do not
        # reveal a live session during the supervisor's restart delay.
        save(requested(), True, tr("Restoring remote desktop monitoring", "正在恢复远程桌面监控"))
        return
    if masked:
        load(SESSION)
    save("off")


def worker():
    if not compositor():
        raise RuntimeError(tr("Sign in to Niri with the remote module installed", "需要进入已安装远程模块的 Niri 会话"))
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    guarded = local_control()
    if guarded:
        publish()
    connections = Connections()
    prev, pending, temporary = resume()
    mode = requested()
    shielding = can_mask()
    masked = shielding and applied_mask()
    last_commit = None
    retry = 0
    checked = time.time()
    last = None
    unavailable = None
    while not stopped:
        try:
            current = connections.query()
        except FAILURES:
            if guarded:
                publish()
            # When Lamco restarts its bus name can disappear mid-query.
            if unavailable is None:
                unavailable = time.monotonic()
            if time.monotonic() - unavailable > 2:
                save(mode, masked, tr("Cannot verify desktop status. Check the patched Lamco build.", "无法确认远程桌面状态，请检查 Lamco 本机修正版"))
                last = None
            time.sleep(.4)
            continue
        unavailable = None
        changed = ended(prev, current)
        if changed and not DISABLED.exists():
            pending = True
            retry = 0
        prev = current
        mode = requested() if shielding else "off"
        if not shielding or not current[2] or changed or mode == "watch":
            temporary = False
        if current[2] and (mode == "preview" or
                           (mode == "off" and masked and last and last[0] == "preview")):
            # Do not turn a five-second test into a persistent preference.
            temporary = True
            set_mode("off")
            mode = "off"
        if temporary:
            mode = "temporary"
        protect = guarded and mode == "watch" and current[2]
        if guarded and (changed or (not protect and (not last or last[0] == "watch" and last[1]))):
            publish()
        if protect:
            publish(current)
        commit = (current, pending, temporary)
        if commit != last_commit:
            checkpoint(*commit)
            last_commit = commit
        if pending and not masked and secure(timeout=.25):
            # No new transition when a client leaves an already locked screen.
            pending = False
            checkpoint(current, False, temporary)
            last_commit = (current, False, temporary)
            continue
        # A requested lock must be covered even when the remote session
        # itself had no privacy mask. Keep it covered until DMS confirms.
        want = shielding and (pending or mode in ("preview", "temporary") or (mode == "watch" and current[2]))
        if want and (not masked or (protect and (changed or not last or last[0] != "watch"))):
            save(mode, True)
            last = None
            checked = time.time()
            load(MASK)
            masked = True
        if pending and time.monotonic() >= retry:
            pending = not lock()
            retry = time.monotonic() + 2
            if not pending:
                checkpoint(current, False, temporary)
                last_commit = (current, False, temporary)
                print("DMS secure lock confirmed after RDP disconnect", flush=True)
                continue
        if masked and not want:
            try:
                if connections.query() != current:
                    continue
            except FAILURES:
                time.sleep(.2)
                continue
            load(SESSION)
            masked = False
        if masked and not guarded and time.time() - checked >= 2:
            now = time.time()
            journal(compositor(), checked)
            checked = now
        values = (mode, masked, tr("Lock not confirmed. Retrying…", "未确认安全锁屏，正在重试") if pending else "")
        if values != last:
            save(*values)
            last = values
        time.sleep(.2)


def control(action):
    if not compositor():
        raise ValueError(tr("NiriFlow remote integration is unavailable in this session", "当前会话未启用 NiriFlow 远程模块"))
    if action == "emergency":
        if requested() == "preview":
            set_mode("off")
            return
        connections = Connections()
        first = connections.query()
        if not first[2]:
            return
        # Use the same ID check and targeted disconnect as the DMS button.
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import rdp
        ids = rdp.connections()
        if len(ids) != 1 or connections.query() != first:
            return
        result = rdp.disconnect(ids[0])
        if result.get("error"):
            raise RuntimeError(result["error"])
        return
    elif action in ("lock-on", "lock-off"):
        if action == "lock-on":
            DISABLED.unlink(missing_ok=True)
        else:
            DISABLED.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            DISABLED.touch(mode=0o600)
    elif action in ("privacy-on", "privacy-off", "privacy-preview"):
        if not can_mask():
            raise ValueError(tr("Install the Niri privacy patch and sign in again", "请先安装 Niri 防窥补丁并重新登录"))
        if action == "privacy-preview":
            if requested() != "off" or Connections().query()[2]:
                raise ValueError(tr("End sharing and privacy mode before previewing", "请先结束共享和防窥再预览"))
            set_mode("preview")
        else:
            set_mode("watch" if action == "privacy-on" else "off")
    else:
        raise ValueError(tr("Unknown privacy action", "未知的防窥操作"))
    run("systemctl", "--user", "start", SERVICE, timeout=8)
    if action.startswith("privacy-"):
        for _ in range(25):
            if status()["mode"] == requested():
                return
            time.sleep(.08)
        raise RuntimeError(tr("Timed out waiting for the remote desktop monitor", "等待远程桌面监控响应超时"))


if __name__ == "__main__":
    os.umask(0o077)
    action, = sys.argv[1:]
    if action.startswith("release-") and local_control():
        _, owner, epoch = action.split("-")
        target = int(owner), int(epoch), True
        if Connections().query() == target:
            disconnect_failed_session(target)
    elif action == "worker":
        try:
            worker()
        finally:
            if local_control():
                publish()
    elif action == "supported":
        sys.exit(0 if compositor() else 1)
    elif action == "cleanup":
        cleanup(os.getenv("SERVICE_RESULT") != "success")
    elif action == "status":
        print(json.dumps(status(), ensure_ascii=False))
    else:
        control(action)
