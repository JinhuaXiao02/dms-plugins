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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import documents as docs
import quick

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
                name = data.get("Name[zh_CN]") or data.get("Name[zh]") or data["Name"]
                names = list(
                    dict.fromkeys(
                        v
                        for v in [
                            name,
                            data["Name"],
                            data.get("GenericName[zh_CN]"),
                            ALIASES.get(path.stem),
                        ]
                        if v
                    )
                )
                result.append((path.stem, name, " ".join(names)))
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
    rows = apps()
    names = list(
        dict.fromkeys(label for _, _, labels in rows for label in labels.split() if HAN.search(label))
    )
    py = romanize(names)
    return [
        (id_, name, labels.casefold(), tuple(token for x in labels.split() for token in py.get(x, ())))
        for id_, name, labels in rows
    ]


def windows():
    try:
        p = subprocess.run(
            ["niri", "msg", "-j", "windows"], capture_output=True, text=True, timeout=1, check=True
        )
        return json.loads(p.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def matches(query, labels):
    score = 0
    for label in labels:
        if query == label:
            return 100
        if label.startswith(query):
            score = max(score, 90)
        elif query in label:
            score = max(score, 70)
        elif (
            len(query) >= 4
            and abs(len(label) - len(query)) <= 2
            and difflib.SequenceMatcher(None, query, label).ratio() >= 0.78
        ):
            score = max(score, 40)
    return score


def launchers(text, mode, index):
    result = []
    if mode in ("app", "all") and text:
        for id_, name, labels, aliases in index:
            score = matches(text, (*aliases, *labels.split(), id_.casefold(), labels))
            if score and (
                mode == "app" or (text not in name.casefold() and text not in id_.casefold())
            ):
                result.append((score, item(name, "应用 · " + id_, "apps", "app", id_)))
    if mode in ("all", "w"):
        for w in windows():
            title = w.get("title") or ""
            app = w.get("app_id") or ""
            score = matches(text, (title.casefold(), app.casefold()))
            if score and (mode == "w" or not w.get("is_focused")):
                result.append(
                    (
                        score + 5,
                        item(
                            title[:110] or app,
                            "切换窗口 · " + app,
                            "flip_to_front",
                            "window",
                            str(w["id"]),
                        ),
                    )
                )
    result.sort(key=lambda pair: -pair[0])
    return [i for _, i in result]


def query(raw, index):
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
                "搜索 " + tail,
                "网页 · " + head + " · 按回车打开浏览器",
                "public",
                "url",
                quick.url(data["engines"][head], tail),
            )
        ]
    value = quick.answer(text)
    if value:
        return [item(value, "计算 / 换算 · 回车复制", "calculate", "copy", value)]
    if text.startswith("="):
        return []
    mode = MODES.get(head, "all") if tail or head == "win" else "all"
    term = (tail if mode != "all" else text).casefold()
    if mode in ("app", "w"):
        return launchers(term, mode, index)[:20]
    if mode != "all" and not any(scope != "exclude" for scope in data["folders"].values()):
        return [
            item(
                "选择搜索目录",
                "在插件设置中添加文件夹，或运行 niriflow search",
                "folder_open",
                "settings",
                "",
            )
        ]
    if mode == "doc" and "content" not in data["folders"].values():
        return [
            item("选择正文索引目录", "在搜索位置中选择「名称和正文」", "description", "settings", "")
        ]
    res = launchers(term, mode, index)[:5] if mode == "all" else []
    if data["folders"] and term:
        limit = 4 if mode == "all" else 20
        paths = docs.find(data["folders"], term, mode, limit)
        if mode == "all" and len(term) >= 2 and "content" in data["folders"].values():
            paths += docs.find(data["folders"], term, "doc", 3)
        seen = set()
        for path, kind in paths:
            if path in seen:
                continue
            seen.add(path)
            label = (
                "文件夹"
                if kind == "dir"
                else ("正文" if mode == "doc" or term not in path.name.casefold() else "文件")
            )
            res.append(
                item(
                    path.name,
                    label + " · " + str(path.parent),
                    "folder" if kind == "dir" else "description",
                    "local",
                    path.as_uri(),
                )
            )
    return res[:20]


def serve():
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
                "error": "搜索失败，请检查本机搜索设置",
            }
        print(json.dumps(response, ensure_ascii=False), flush=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        prog="niriflow search", description="本机搜索目录、正文索引及自定义网页搜索"
    )
    cmd = parser.add_subparsers(dest="action")
    for name in ("serve", "index", "refresh", "status", "manage"):
        cmd.add_parser(name)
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
    if action not in ("status", "refresh"):
        docs.change(action, req["key"], req.get("value", ""))
    if action != "status":
        docs.schedule(True)
    data = docs.status()
    print(json.dumps(data, ensure_ascii=False, indent=None if args.action == "manage" else 2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, docs.sqlite3.Error, subprocess.SubprocessError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(1)
