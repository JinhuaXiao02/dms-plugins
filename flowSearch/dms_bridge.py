"""Local, bounded calls to existing DMS services. No daemon startup or new index."""

import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import time
from nf_language import tr


def _endpoint(service):
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if not os.path.isabs(runtime):
        return None
    base = Path(runtime)
    if base.stat().st_uid != os.getuid():
        return None
    display = os.getenv("WAYLAND_DISPLAY")
    for path in base.glob(service + "-*.sock"):
        if not re.fullmatch(service + r"-[0-9]+\.sock", path.name):
            continue
        if path.is_symlink() or not path.is_socket() or path.stat().st_uid != os.getuid():
            continue
        if service == "dms":
            session = path.with_suffix(".session")
            if not display or not session.is_file() or session.read_text().strip() != display:
                continue
        return path
    return None


def request(service, method, params, timeout=0.15):
    """Use the greeting and newline-delimited requests of the Dux local protocol."""
    try:
        endpoint = _endpoint(service)
        if not endpoint:
            return None
        with socket.socket(socket.AF_UNIX) as sock:
            sock.settimeout(timeout)
            sock.connect(str(endpoint))
            pid, uid, _ = struct.unpack(
                "3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            if uid != os.getuid() or endpoint.stem != f"{service}-{pid}":
                return None
            with sock.makefile("rb") as source:
                hello = json.loads(source.readline(8192))
                if not isinstance(hello, dict) or not hello.get("apiVersion"):
                    return None
                packet = {"id": 1, "method": method, "params": params}
                sock.sendall(json.dumps(packet).encode() + b"\n")
                reply = json.loads(source.readline(512 * 1024))
        if isinstance(reply, dict) and reply.get("id") == 1 and not reply.get("error"):
            result = reply.get("result")
            if isinstance(result, dict):
                return result
    except (OSError, ValueError, RecursionError):
        pass
    return None


def filenames(roots, term, mode, limit, fuzzy):
    """Ask only for names under each chosen root. The caller rechecks every hit."""
    if len(term) < 2 or mode == "doc" or "/" in term:
        return
    deadline = time.monotonic() + 0.12
    for folder, access in roots.items():
        if access == "exclude" or any(str(p) in roots for p in Path(folder).parents):
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        opts = {
            "query": term,
            "field": "filename",
            "folder": folder,
            "limit": min(100, limit * 2),
            "fuzzy": fuzzy != "off",
        }
        # Dux Search treats content_type as a MIME filter. Check file vs. directory locally.
        result = request("dsearch", "search", opts, remaining)
        if result is None:
            break
        for field in ("hits", "directory_hits"):
            hits = result.get(field)
            if not isinstance(hits, list):
                continue
            for hit in hits:
                name = hit.get("id") if isinstance(hit, dict) else None
                if (
                    isinstance(name, str)
                    and len(name) < 4096
                    and name.startswith("/")
                    and not re.search(r"[\x00-\x1f\ud800-\udfff]", name)
                ):
                    path = Path(name)
                    if path.is_relative_to(folder) and path != Path(folder) and ".." not in path.parts:
                        yield path


def clipboard(query):
    result = request("dms", "clipboard.search", {"query": query, "limit": 20, "offset": 0}, 0.45)
    if result is None or not isinstance(result.get("entries"), list):
        return None
    rows = []
    for entry in result["entries"][:20]:
        if not isinstance(entry, dict) or type(entry.get("id")) is not int:
            continue
        image = bool(entry.get("isImage"))
        name = tr("Image") if image else " ".join(str(entry.get("preview") or "").split())[:140]
        if not name:
            continue
        # Never pass previews on a command line, to the normal providers or to usage history.
        rows.append(
            {
                "kind": "clip",
                "id": "clip:" + str(entry["id"]),
                "name": name,
                "comment": tr("Pinned") if entry.get("pinned") else tr("DMS clipboard"),
                "target": entry["id"],
                "image": image,
            }
        )
    return rows


def copy_clip(entry_id):
    result = request("dms", "clipboard.copyEntry", {"id": entry_id}, 1.0)
    if not result or result.get("success") is not True:
        raise ValueError(tr("Clipboard entry expired. Search again."))


def theme():
    try:
        data = json.loads(shell("colors") or "null")
        if isinstance(data, dict) and data.get("mode") in ("light", "dark"):
            return data["mode"], {
                key: v
                for key, v in data.items()
                if isinstance(v, str) and re.fullmatch("#[a-fA-F0-9]{6}", v)
            }
    except ValueError:
        pass
    state = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "dms"
    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "dms"

    def read(path):
        try:
            data = json.loads(path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    light = read(state / "session.json").get("isLightMode")
    for root in (state, cache):
        data = read(root / "dms-colors.json")
        mode = ("light" if light else "dark") if type(light) is bool else data.get("mode", "dark")
        colors = data.get("colors")
        values = colors.get(mode) if isinstance(colors, dict) and mode in ("light", "dark") else None
        if isinstance(values, dict):
            return mode, {
                k: v
                for k, v in values.items()
                if isinstance(v, str) and re.fullmatch("#[0-9a-fA-F]{6}", v)
            }
    return ("light" if light else "dark"), {}


def shell(method, *args):
    """Only structured settings lookups and UI actions cross this boundary."""
    try:
        if not _endpoint("dms"):
            return None
        proc = subprocess.run(
            ["dms", "ipc", "call", "flowSearch", method, *args],
            text=True,
            capture_output=True,
            timeout=0.32,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def settings(text):
    try:
        rows = json.loads(shell("settings", text[:160]) or "null")
    except ValueError:
        return None
    if not isinstance(rows, list):
        return None
    return [
        {
            "id": "setting:" + r["action"],
            "kind": "setting",
            "target": r["action"],
            "name": str(r.get("name") or "DMS"),
            "comment": str(r.get("comment") or tr("DMS settings")),
        }
        for r in rows[:12]
        if isinstance(r, dict)
        and isinstance(r.get("action"), str)
        and re.fullmatch(r"settings_(nav:[0-9]+:|page:)[A-Za-z0-9_.:-]+", r["action"])
    ]


def pinyin(text):
    """Ask the optional provider for ranked IDs; never execute a plugin command."""
    config = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    if (
        not re.fullmatch("[a-z0-9]{1,40}", text)
        or not (config / "dms/plugins/pinyinAppSearch").is_dir()
    ):
        return {}
    try:
        ids = json.loads(shell("pinyin", text) or "[]")
    except ValueError:
        return {}
    if not isinstance(ids, list):
        return {}
    return {
        name.removesuffix(".desktop"): 96 - pos
        for pos, name in enumerate(ids[:20])
        if isinstance(name, str)
    }
