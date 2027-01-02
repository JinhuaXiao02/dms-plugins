"""DMS launcher backend. Queries travel over stdin, never through a shell."""

import argparse
import configparser
import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import tempfile
import shlex
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nf_language import LANG, tr
import dms_bridge
import documents as docs
import quick
import rates
import binding

MODES = {"f": "f", "d": "d", "doc": "doc", "app": "app", "w": "w", "win": "w"}
# Also cover common desktop files whose localized name is simply a brand.
ALIASES = {
    "org.gnome.Nautilus": "文件管理器",
    "org.kde.dolphin": "文件管理器",
    "kitty": "终端",
    "com.mitchellh.ghostty": "终端",
    "firefox": "火狐浏览器",
    "org.mozilla.firefox": "火狐浏览器",
    "google-chrome": "谷歌浏览器",
    "microsoft-edge": "浏览器",
    "org.kde.kate": "文本编辑器",
    "org.gnome.TextEditor": "文本编辑器",
    "code": "代码编辑器",
    "wechat": "微信",
    "com.tencent.WeChat": "微信",
}
HAN = re.compile("[一-鿿]")


def item(name, comment, icon, kind, target):
    return {
        "id": f"flow:{kind}:{target}",
        "name": name,
        "comment": comment,
        "icon": "material:" + icon,
        "kind": kind,
        "target": target,
        "_preScored": 990,
    }


def apps():
    result = []
    seen = set()
    dirs = [
        os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share")),
        *os.getenv("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"),
    ]
    for location in dirs:
        folder = Path(location) / "applications"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.desktop")):
            if path.stem in seen:
                continue
            seen.add(path.stem)
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                if path.stat().st_size > 1024 * 1024:
                    continue
                parser.read(path, encoding="utf-8")
                data = parser["Desktop Entry"]
                if (
                    data.get("Type") != "Application"
                    or data.getboolean("NoDisplay", False)
                    or data.getboolean("Hidden", False)
                ):
                    continue
                chinese = data.get("Name[zh_CN]") or data.get("Name[zh]")
                name = (chinese if LANG == "zh" else data.get("Name[en]")) or data["Name"]
                names = list(
                    dict.fromkeys(
                        v
                        for v in [
                            name,
                            chinese,
                            data["Name"],
                            data.get("GenericName[zh_CN]"),
                            ALIASES.get(path.stem),
                        ]
                        if v
                    )
                )
                executable = shlex.split(data.get("Exec", ""))
                extra = " ".join(
                    [
                        Path(executable[0]).name if executable else "",
                        *(
                            data.get(k, "").replace(";", " ")
                            for k in (
                                "Keywords",
                                "Keywords[zh_CN]",
                                "Comment",
                                "Comment[zh_CN]",
                                "GenericName",
                            )
                        ),
                    ]
                )
                result.append((path.stem, name, " ".join(names), extra[:1200]))
            except (ValueError, KeyError, OSError, configparser.Error):
                continue
    return result


def romanize(words):
    if not words or not shutil.which("uconv"):
        return {}
    payload = "\n".join(re.sub(r"[\r\n]+", " ", w) for w in words)
    try:
        p = subprocess.run(
            ["uconv", "-f", "UTF-8", "-t", "UTF-8", "-x", "Han-Latin; Latin-ASCII; Lower"],
            input=payload,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=3,
            check=True,
        )
        result = {}
        for name, latin in zip(words, p.stdout.split("\n")):
            parts = re.findall("[a-z0-9]+", latin)
            result[name] = ("".join(parts), "".join(x[0] for x in parts))
        return result
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def app_index():
    # Cache only derived desktop entry metadata, never the user's searches.
    dirs = [
        os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share")),
        *os.getenv("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"),
    ]
    path = docs.CACHE / f"apps-v3-{LANG}.json"
    try:
        stamps = [
            [str(p), p.stat().st_mtime_ns]
            for d in dirs
            for p in [Path(d) / "applications"]
            if p.is_dir()
        ]
        if path.exists() and 0 <= time.time() - path.stat().st_mtime < 120:
            cached = json.loads(path.read_text())
            if cached["dirs"] == stamps:
                return cached["rows"]
    except (OSError, ValueError, KeyError, TypeError):
        stamps = None
    rows = apps()
    names = list(
        dict.fromkeys(
            label for _, _, labels, _ in rows for label in labels.split() if HAN.search(label)
        )
    )
    py = romanize(names)
    result = [
        (
            id_,
            name,
            labels.casefold(),
            tuple(token for x in labels.split() for token in py.get(x, ())),
            extra.casefold(),
        )
        for id_, name, labels, extra in rows
    ]
    if stamps:
        try:
            docs.CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=docs.CACHE, delete=False) as out:
                json.dump({"dirs": stamps, "rows": result}, out, ensure_ascii=False)
            os.replace(out.name, path)
        except OSError:
            pass
    return result


def windows():
    try:
        p = subprocess.run(
            ["niri", "msg", "-j", "windows"], capture_output=True, text=True, timeout=1, check=True
        )
        return json.loads(p.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def matches(query, labels, fuzzy="loose"):
    score = 0
    for label in labels:
        if query == label:
            return 100
        if label.startswith(query):
            score = max(score, 90)
        elif query in label:
            score = max(score, 70)
        elif (
            fuzzy != "off"
            and len(query) >= 4
            and abs(len(label) - len(query)) <= 2
            and difflib.SequenceMatcher(None, query, label).ratio() >= 0.78
        ):
            score = max(score, 40)
        elif fuzzy != "off" and len(query) >= (2 if fuzzy == "loose" else 3):
            # Match a short ordered subsequence, including word initials.
            pos = -1
            for char in query:
                pos = label.find(char, pos + 1)
                if pos < 0:
                    break
            else:
                if pos < len(query) * 5 and (fuzzy == "loose" or " " not in label[: pos + 1]):
                    score = max(score, 35 - min(20, pos + 1 - len(query)))
    return score


def launchers(text, mode, index, fuzzy="loose", extra=None):
    result = []
    if mode in ("app", "all") and text:
        for id_, name, labels, aliases, *context in index:
            english = " ".join(word for word in labels.split() if not HAN.search(word))
            score = matches(text, (*aliases, *labels.split(), id_.casefold(), labels, english), fuzzy)
            if context and len(text) >= 2 and all(word in context[0] for word in text.split()):
                score = max(score, 48)
            if extra:
                score = max(score, extra.get(id_, 0))
            if score and (
                mode == "app" or (text not in name.casefold() and text not in id_.casefold())
            ):
                result.append((score, item(name, tr("App · ") + id_, "apps", "app", id_)))
    if mode in ("all", "w"):
        for w in windows():
            title = w.get("title") or ""
            app = w.get("app_id") or ""
            score = matches(text, (title.casefold(), app.casefold()), fuzzy)
            if score and (mode == "w" or not w.get("is_focused")):
                result.append(
                    (
                        score + 5,
                        item(
                            title[:110] or app,
                            tr("Switch to window · ") + app,
                            "flip_to_front",
                            "window",
                            str(w["id"]),
                        ),
                    )
                )
    result.sort(key=lambda pair: -pair[0])
    return [dict(i, score=score) for score, i in result]


def query(raw, index, standalone=False):
    text = raw.strip()[:400]
    if not text:
        return []
    head, _, tail = text.partition(" ")
    head = head.casefold()
    tail = tail.strip()
    data = docs.config()
    if head in data["engines"] and tail:
        return [
            item(
                tr("Search ") + tail,
                tr("Press Enter to send to ") + urlsplit(data["engines"][head]).hostname,
                "public",
                "url",
                quick.url(data["engines"][head], tail),
            )
        ]
    pair = rates.parse(text)
    if pair:
        if not data["launcher"]["currency"]:
            return [item(tr("Currency conversion is off"), tr("Enable in NiriFlow Search settings"), "settings", "settings", "")]
        try:
            label, detail = rates.quote(pair)
            return [item(label, detail, "currency_exchange", "copy", label)]
        except ValueError as error:
            return [item(tr("No exchange rate available"), str(error), "cloud_off", "notice", "")]
    value = quick.answer(text)
    if value:
        return [item(value, tr("Calculate or convert · Enter to copy"), "calculate", "copy", value)]
    if text.startswith("="):
        return []
    mode = MODES.get(head, "all") if tail or head == "win" else "all"
    return scoped(tail if mode != "all" else text, mode, index, data, standalone)


def scoped(text, mode, index, data, standalone=True):
    term = text.casefold()
    prefs = data["launcher"]
    if mode in ("app", "w"):
        extra = dms_bridge.pinyin(term) if standalone and mode == "app" else None
        return launchers(term, mode, index, prefs["fuzzy"], extra)[:30]
    if (mode != "all" or docs.path_query(text)) and not any(
        scope != "exclude" for scope in data["folders"].values()
    ):
        return [
            item(
                tr("Choose folders to search"),
                tr("Add folders in plugin settings or run niriflow search"),
                "folder_open",
                "settings",
                "",
            )
        ]
    if mode == "doc" and "content" not in data["folders"].values():
        return [
            item(tr("Choose folders to index"), tr("Select Names and contents in Search locations"), "description", "settings", "")
        ]
    res = []
    if mode == "all" and not docs.path_query(text):
        if standalone:
            res = launchers(term, "app", index, prefs["fuzzy"]) + launchers(term, "w", index, "off")
        else:
            res = launchers(term, mode, index, prefs["fuzzy"])[:5]
    if data["folders"] and term:
        limit = 3 * prefs["files"] if standalone else (4 if mode == "all" else 20)
        paths = docs.find(
            data["folders"],
            text,
            mode,
            limit,
            data["hidden"],
            prefs["fuzzy"],
        )
        if (
            mode == "all"
            and not docs.path_query(text)
            and (not standalone or not any(p[3] >= 50 for p in paths))
            and len(term) >= 2
            and "content" in data["folders"].values()
        ):
            paths += docs.find(
                data["folders"], term, "doc", prefs["files"] if standalone else 3, data["hidden"]
            )
        seen = set()
        for path, kind, snippet, score in paths:
            if path in seen:
                continue
            seen.add(path)
            label = tr("Folder") if kind == "dir" else (tr("Contents") if snippet else tr("Files"))
            res.append(
                item(
                    path.name,
                    label + " · " + (snippet if snippet else str(path.parent)),
                    "folder" if kind == "dir" else "description",
                    "local",
                    path.as_uri(),
                )
            )
            res[-1]["path"] = str(path)
            res[-1]["score"] = score
            res[-1]["snippet"] = snippet
            res[-1]["actions"] = [
                {"name": tr("Open containing folder"), "icon": "folder_open", "action": "open_folder"},
                {"name": tr("Copy path"), "icon": "content_copy", "action": "copy_path"},
                {
                    "name": tr("Open in terminal") if kind == "dir" else tr("Open with…"),
                    "icon": "terminal" if kind == "dir" else "open_in_new",
                    "action": "open_terminal" if kind == "dir" else "open_with",
                },
            ]
    return res if standalone else res[:20]


def serve():
    # A slow reference table must never block subsequent local searches.
    from concurrent.futures import ThreadPoolExecutor
    from threading import Lock

    output = Lock()

    def send(packet):
        with output:
            print(json.dumps(packet, ensure_ascii=False), flush=True)

    def convert(text, seq):
        try:
            results = query(text, [])
        except (OSError, ValueError, KeyError):
            results = []
        send({"seq": seq, "results": results})

    worker = ThreadPoolExecutor(max_workers=1)
    pending = None
    index = []
    last = -1e9
    check = -1e9
    for line in sys.stdin:
        request = {}
        try:
            packet = json.loads(line)
            if not isinstance(packet, dict) or not isinstance(packet.get("text"), str):
                continue
            request = packet
            if pending:
                pending.cancel()
                pending = None
            if rates.parse(request["text"].strip()[:400]):
                pending = worker.submit(convert, request["text"], request["seq"])
                continue
            now = time.monotonic()
            if now - last > 120:
                index = app_index()
                last = now
            if now - check > 30:
                docs.schedule()
                check = now
            results = query(request["text"], index)
            response = {"seq": request["seq"], "results": results}
        except (
            ValueError,
            OSError,
            KeyError,
            TypeError,
            docs.sqlite3.Error,
            subprocess.SubprocessError,
        ):
            response = {
                "seq": request.get("seq"),
                "results": [],
                "error": tr("Search failed. Check local search settings."),
            }
        send(response)
    worker.shutdown()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        prog="niriflow search", description=tr("Local search folders, content indexing and web search")
    )
    cmd = parser.add_subparsers(dest="action")
    for name in ("serve", "index", "refresh", "status", "manage"):
        cmd.add_parser(name)
    cmd.add_parser("open").add_argument("phrase", nargs="*")
    cmd.add_parser("toggle")
    cmd.add_parser("hide")
    cmd.add_parser("shortcut").add_argument("key")
    a = cmd.add_parser("option")
    a.add_argument("key")
    a.add_argument("value")
    cmd.add_parser("hidden").add_argument("key", choices=("on", "off"))
    a = cmd.add_parser("add")
    a.add_argument("key", type=lambda p: str(Path(p).expanduser().absolute()))
    options = a.add_mutually_exclusive_group()
    options.add_argument("--content", dest="value", action="store_const", const="content")
    options.add_argument("--exclude", dest="value", action="store_const", const="exclude")
    a.set_defaults(value="names")
    cmd.add_parser("remove").add_argument("key", type=lambda p: str(Path(p).expanduser().absolute()))
    a = cmd.add_parser("engine")
    a.add_argument("key")
    a.add_argument("value")
    cmd.add_parser("unengine").add_argument("key")
    cmd.add_parser("query").add_argument("text", nargs="+")
    args = parser.parse_args()
    if args.action in ("open", "hide", "toggle"):
        os.execv(
            sys.executable,
            [
                sys.executable,
                "-IB",
                str(Path(__file__).with_name("launcher.py")),
                args.action,
                *getattr(args, "phrase", []),
            ],
        )
    if args.action == "serve":
        return serve()
    if args.action == "index":
        return docs.index()
    if args.action == "query":
        print(json.dumps(query(" ".join(args.text), app_index()), ensure_ascii=False))
        return
    if args.action == "manage":
        req = json.loads(sys.stdin.readline())
    else:
        req = vars(args)
    action = req.get("action") or "status"
    if action == "shortcut":
        binding.update(req["key"])
    elif action not in ("status", "refresh"):
        docs.change(action, req["key"], req.get("value", ""))
    if action in ("add", "remove", "hidden", "refresh"):
        docs.schedule(True)
    data = docs.status()
    data["shortcut"] = binding.current()
    print(json.dumps(data, ensure_ascii=False, indent=None if args.action == "manage" else 2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, docs.sqlite3.Error, subprocess.SubprocessError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(1)
