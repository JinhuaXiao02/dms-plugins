"""Local, opt-in index. No network service, implicit home-directory scan or shell."""

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import zipfile

import dms_bridge
from nf_language import tr

HOME = Path.home()
CONF = Path(os.getenv("XDG_CONFIG_HOME", HOME / ".config")) / "niriflow/search.json"
CACHE = Path(os.getenv("XDG_CACHE_HOME", HOME / ".cache")) / "niriflow/search"
DB = CACHE / "index.db"
EXTRA_ENGINES = {
    "yt": "https://www.youtube.com/results?search_query={query}",
    "gpt": "https://chatgpt.com/?q={query}",
    "cl": "https://claude.ai/new?q={query}",
}
DEFAULT_ENGINES = {
    "web": "https://duckduckgo.com/?q={query}",
    "g": "https://www.google.com/search?q={query}",
    "bd": "https://www.baidu.com/s?wd={query}",
    "gh": "https://github.com/search?q={query}",
    "wiki": "https://zh.wikipedia.org/w/index.php?search={query}",
    **EXTRA_ENGINES,
}
SKIP = {"node_modules", "__pycache__", "venv", "secrets", "private", "passwords", "proc", "sys", "dev"}
PRIVATE = {".key", ".pem", ".kdbx", ".p12", ".pfx", ".gpg", ".asc"}
SKIP |= {
    ".cache",
    "cache",
    "caches",
    ".git",
    ".svn",
    ".hg",
    ".venv",
    ".trash",
    ".ssh",
    ".gnupg",
    ".pki",
    ".aws",
    ".azure",
    ".kube",
    ".docker",
    ".password-store",
    ".codex",
    ".claude",
    ".op",
    ".1password",
    ".vault",
    ".auth",
    "auth.json",
    "credentials.json",
    "tokens.json",
    "secrets.json",
    "kdewallet",
    "login.keyring",
    ".pgpass",
    ".my.cnf",
    ".htpasswd",
    ".bash_sessions",
    "sessionstore-backups",
    "keyrings",
    "kwalletd",
    "credentials",
    "tokens",
    "gcloud",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".git-credentials",
    ".authinfo",
    ".bash_history",
    ".zsh_history",
    "fish_history",
    ".mozilla",
    "chromium",
    "google-chrome",
    "microsoft-edge",
    ".thunderbird",
    "trash",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "id_ecdsa",
}
LIMIT = 512 * 1024


def safe_name(name):
    name = name.casefold()
    return (
        name not in SKIP
        and name.lstrip(".") not in SKIP
        and name != ".env"
        and not name.startswith((".env.", "~$", ".trash-"))
        and Path(name).suffix not in PRIVATE
        and not re.search(r"[\x00-\x1f\ud800-\udfff]", name)
    )


def engine(key, url):
    if not isinstance(url, str):
        raise ValueError(tr("Invalid web search URL"))
    parts = urlsplit(url)
    if (
        not re.fullmatch("[a-z][a-z0-9_-]{0,15}", key)
        or key in {"nf", "win", "w", "d", "f", "doc", "app"}
        or parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or "{" in parts.netloc
        or url.count("{query}") != 1
        or len(url) > 1024
        or re.search(r"[\s\\\x00-\x1f]", url)
    ):
        raise ValueError(tr("Enter a short ASCII name and an HTTPS URL with {query} outside the hostname"))
    return url


LAUNCHER = {
    "commands": True,
    "currency": True,
    "fuzzy": "loose",
    "apps": 8,
    "files": 6,
    "placeholder": tr("Search apps, files and settings"),
    "iconSize": 22,
    "width": 560,
    "rows": 5,
    "selection": "auto",
    "foreground": "auto",
}


LIMITS = {"width": (400, 1000), "rows": (1, 10), "apps": (1, 30), "files": (1, 30), "iconSize": (0, 40)}


def option(key, value):
    if key in ("selection", "foreground") and value == "auto":
        return value
    if key in LIMITS:
        low, high = LIMITS[key]
        if str(value).isdecimal() and low <= int(value) <= high:
            return int(value)
        raise ValueError(tr("Enter a whole number from {0} to {1}").format(low, high))
    if key == "fuzzy" and value in ("off", "balanced", "loose"):
        return value
    if key in ("currency", "commands") and str(value).lower() in ("true", "false"):
        return str(value).lower() == "true"
    if key == "placeholder" and isinstance(value, str) and 0 < len(value) <= 80:
        return value
    if (
        key in ("selection", "foreground")
        and isinstance(value, str)
        and re.fullmatch("#[a-fA-F0-9]{6}", value)
    ):
        return value
    raise ValueError(tr("Check the allowed range or use a #RRGGBB color"))


def config():
    data = json.loads(CONF.read_text()) if CONF.exists() else {}
    if not isinstance(data, dict):
        raise ValueError(tr("Invalid search configuration"))
    roots = data.get("folders", {})
    engines = data.get("engines", DEFAULT_ENGINES.copy())
    if not isinstance(roots, dict) or not isinstance(engines, dict):
        raise ValueError(tr("Invalid search configuration"))
    for path, mode in roots.items():
        if not Path(path).is_absolute() or mode not in ("names", "content", "exclude"):
            raise ValueError(tr("Invalid folder settings"))
    if not data.get("extendedEngines"):
        for key, template in EXTRA_ENGINES.items():
            engines.setdefault(key, template)
    prefs = data.get("launcher", {})
    if not isinstance(prefs, dict):
        raise ValueError(tr("Invalid launcher settings"))
    if not data.get("extendedEngines") and (prefs.get("selection"), prefs.get("foreground")) == (
        "#246bce",
        "#ffffff",
    ):
        prefs = {**prefs, "selection": "auto", "foreground": "auto"}
    return {
        "extendedEngines": True,
        "launcher": {k: option(k, prefs.get(k, v)) for k, v in LAUNCHER.items()},
        "folders": roots,
        "engines": {k: engine(k, v) for k, v in engines.items()},
        "hidden": data.get("hidden", True) is True,
    }


@contextlib.contextmanager
def locked(name, blocking=True):
    CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (CACHE / name).open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        yield


def fingerprint(roots, hidden):
    return hashlib.sha256(json.dumps([roots, hidden], sort_keys=True).encode()).hexdigest()


def change(action, key="", value=""):
    with locked("config.lock"):
        data = config()
        roots = data["folders"]
        previous = roots.copy(), data["hidden"]
        if action == "add":
            path = Path(key).expanduser()
            if not key.strip() or not path.is_absolute() or not path.is_dir() or path.is_symlink():
                raise ValueError(tr("Choose a readable local directory"))
            path = path.resolve()
            if (
                path == Path("/")
                or not os.access(path, os.R_OK | os.X_OK)
                or any(path.is_relative_to(p) for p in ("/proc", "/sys", "/dev", "/run"))
                or any(
                    not safe_name(s)
                    for s in (path.relative_to(HOME) if path.is_relative_to(HOME) else path).parts
                )
            ):
                raise ValueError(tr("The root, cache and sensitive folders cannot be indexed"))
            if value not in ("names", "content", "exclude"):
                raise ValueError(tr("Choose names, contents or exclude"))
            roots[str(path)] = value
        elif action == "option":
            data["launcher"][key] = option(key, value)
        elif action == "hidden":
            if key not in ("on", "off"):
                raise ValueError(tr("Choose on or off"))
            data["hidden"] = key == "on"
        elif action == "remove":
            roots.pop(key, None)
        elif action == "engine":
            data["engines"][key] = engine(key, value)
        elif action == "unengine":
            data["engines"].pop(key, None)
        else:
            raise ValueError(tr("Unknown action"))
        CONF.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CONF.parent, mode="w", delete=False) as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(f.name, CONF)
        if previous != (roots, data["hidden"]):
            DB.unlink(missing_ok=True)
    return data


def allowed(path, roots):
    # A more specific folder can turn off content; exclusions always win.
    mode = None
    for folder in (path, *path.parents):
        item = roots.get(str(folder))
        if item == "exclude":
            return None
        if item and mode is None:
            mode = item
    return mode


def iter_files(roots, hidden):
    for name, mode in roots.items():
        base = Path(name)
        parts = (base.relative_to(HOME) if base.is_relative_to(HOME) else base).parts
        base_hidden = any(s.startswith(".") for s in parts)
        if (
            mode == "exclude"
            or (base_hidden and not hidden)
            or not all(map(safe_name, parts))
            or base.is_relative_to(CACHE)
            or base.resolve() != base
            or not base.is_dir()
            or any(str(p) in roots for p in base.parents)
        ):
            continue
        for folder, dirs, files in os.walk(base, followlinks=False):
            parent = Path(folder)

            parent_hidden = base_hidden or any(
                s.startswith(".") for s in parent.relative_to(base).parts
            )

            def valid(s):
                return (hidden or not s.startswith(".")) and safe_name(s) and parent / s != CACHE

            dirs[:] = [
                s
                for s in dirs
                if valid(s) and not (parent / s).is_symlink() and allowed(parent / s, roots)
            ]
            for entry in dirs + files:
                path = parent / entry
                if not valid(entry) or path.suffix.lower() in PRIVATE or path.is_symlink():
                    continue
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode):
                    names_only = parent_hidden or entry.startswith(".")
                    yield path, info, "names" if names_only else allowed(path, roots)


def limits():
    resource.setrlimit(resource.RLIMIT_FSIZE, (4 * LIMIT, 4 * LIMIT))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))


def extract(path):
    ext = path.suffix.lower()
    if ext in {".txt", ".md", ".markdown", ".csv", ".rst", ".log"}:
        with path.open("rb") as f:
            raw = f.read(LIMIT)
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("gb18030", "replace")
    if ext == ".docx":
        with zipfile.ZipFile(path) as doc:
            info = doc.getinfo("word/document.xml")
            if info.file_size > 8 << 20:
                return ""
            xml = doc.read(info)
        if b"<!DOCTYPE" in xml.upper() or b"\0" in xml:
            return ""
        root = ET.fromstring(xml)
        return " ".join("".join(t.itertext()) for t in root.iter() if t.tag.endswith("}p"))[:LIMIT]
    if ext not in {".pdf", ".doc"}:
        return ""
    cmd = (
        ["pdftotext", "-q", "-enc", "UTF-8", "-l", "100", str(path), "-"]
        if ext == ".pdf"
        else ["antiword", "-m", "UTF-8.txt", str(path)]
    )
    with tempfile.TemporaryFile() as out:
        subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=subprocess.DEVNULL,
            timeout=8,
            preexec_fn=limits,
            check=True,
        )
        out.seek(0)
        return out.read(LIMIT).decode("utf-8", "replace")


def build(roots, hidden):
    # Publish a complete snapshot. Only reuse extracted text if the scope
    # and file identity are unchanged; removed paths disappear on refresh.
    key = fingerprint(roots, hidden)
    with tempfile.TemporaryDirectory(dir=CACHE) as work:
        new = Path(work) / "search.db"
        with contextlib.closing(sqlite3.connect(new)) as db:
            db.execute("CREATE TABLE info(scope TEXT, failures INTEGER)")
            db.execute(
                "CREATE TABLE files(path TEXT PRIMARY KEY, name TEXT, kind TEXT, stamp TEXT, body TEXT)"
            )
            reuse = DB.is_file()
            if reuse:
                db.execute("ATTACH DATABASE ? AS old", (str(DB),))
                reuse = db.execute("SELECT scope FROM old.info").fetchone() == (key,)
            errors = 0
            for path, attrs, mode in iter_files(roots, hidden):
                body = ""
                kind = "dir" if stat.S_ISDIR(attrs.st_mode) else "file"
                stamp = f"{attrs.st_dev}:{attrs.st_ino}:{attrs.st_size}:{attrs.st_mtime_ns}:{attrs.st_ctime_ns}"
                if kind == "file" and mode == "content" and attrs.st_size <= 32 << 20:
                    row = (
                        reuse
                        and db.execute(
                            "SELECT body FROM old.files WHERE path=? AND stamp=?", (str(path), stamp)
                        ).fetchone()
                    )
                    if row and row[0]:
                        body = row[0]
                    else:
                        try:
                            body = " ".join(extract(path).casefold().split())
                        except (
                            OSError,
                            KeyError,
                            ValueError,
                            zipfile.BadZipFile,
                            ET.ParseError,
                            RuntimeError,
                            subprocess.SubprocessError,
                        ):
                            errors += 1
                db.execute(
                    "INSERT INTO files VALUES (?,?,?,?,?)",
                    (str(path), path.name.casefold(), kind, stamp, body),
                )
            # FTS5 trigram also indexes substrings in Chinese and mixed-language text.
            # Older SQLite builds fall back to literal substring matching.
            if "content" in roots.values():
                try:
                    db.execute(
                        "CREATE VIRTUAL TABLE words USING fts5(body, content='files', tokenize='trigram')"
                    )
                except sqlite3.OperationalError:
                    pass
                else:
                    db.execute("INSERT INTO words(words) VALUES ('rebuild')")
            db.execute("INSERT INTO info VALUES (?,?)", (key, errors))
            db.commit()
        with locked("config.lock"):
            cfg = config()
            if cfg["folders"] != roots or cfg["hidden"] != hidden:
                return False
            os.replace(new, DB)
    return True


def index():
    try:
        with locked("build.lock", False):
            while True:
                cfg = config()
                if not cfg["folders"] or build(cfg["folders"], cfg["hidden"]):
                    break
    except BlockingIOError:
        pass


def schedule(force=False):
    if not config()["folders"]:
        return
    if not force and DB.exists() and time.time() - DB.stat().st_mtime < 300:
        data = config()
        with contextlib.closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT scope FROM info").fetchone() == (
                fingerprint(data["folders"], data["hidden"]),
            ):
                return
    subprocess.Popen(
        [sys.executable, "-IB", str(Path(__file__).with_name("search.py")), "index"],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def status():
    data = config()
    count = failed = 0
    if DB.exists():
        with contextlib.closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT scope FROM info").fetchone() == (
                fingerprint(data["folders"], data["hidden"]),
            ):
                count = db.execute("SELECT count(*) FROM files").fetchone()[0]
                failed = db.execute("SELECT failures FROM info").fetchone()[0]
    try:
        with locked("build.lock", False):
            busy = False
    except BlockingIOError:
        busy = True
    data.update(
        count=count,
        failed=failed,
        busy=busy,
        missing=[s for s in ("uconv", "pdftotext", "antiword") if not shutil.which(s)],
    )
    return data


def in_scope(path, roots, hidden):
    parts = (path.relative_to(HOME) if path.is_relative_to(HOME) else path).parts
    return (
        allowed(path, roots)
        and not path.is_relative_to(CACHE)
        and all(safe_name(p) and (hidden or not p.startswith(".")) for p in parts)
        and path.resolve() == path
    )


def live(roots, hidden, mode, folder=None):
    """Bounded breadth-first fallback. Never enumerate outside an allowed root."""
    from collections import deque

    paths = deque([(folder, 0)] if folder else [(Path(p), 0) for p in roots if allowed(Path(p), roots)])
    seen = set()
    deadline = time.monotonic() + 0.085
    budget = 4000
    while paths and budget > 0 and time.monotonic() < deadline:
        base, depth = paths.popleft()
        if base in seen or not in_scope(base, roots, hidden):
            continue
        seen.add(base)
        try:
            with os.scandir(base) as entries:
                for entry in entries:
                    budget -= 1
                    if budget < 0 or time.monotonic() >= deadline:
                        return
                    if (
                        (not hidden and entry.name.startswith("."))
                        or not safe_name(entry.name)
                        or entry.is_symlink()
                    ):
                        continue
                    path = Path(entry.path)
                    if path == CACHE or not allowed(path, roots):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if not folder and depth < 4:
                            paths.append((path, depth + 1))
                        if mode != "f":
                            yield path, "dir"
                    elif mode != "d" and entry.is_file(follow_symlinks=False):
                        yield path, "file"
        except OSError:
            continue


def path_query(text):
    return text == "~" or text.startswith(("/", "~/", "./"))


def complete(roots, text, mode, limit, hidden):
    if text == "~":
        text = "~/"
    absolute = HOME / text[2:] if text.startswith(("~/", "./")) else Path(text)
    folder, prefix = (
        (absolute, "") if text.endswith("/") else (absolute.parent, absolute.name.casefold())
    )
    if text.endswith("/."):
        folder, prefix = absolute, "."
    if ".." in absolute.parts:
        return []
    result = []
    if in_scope(folder, roots, hidden):
        candidates = live(roots, hidden, mode, folder)
    else:
        # Outside the chosen scope we may only suggest explicitly configured roots.
        candidates = (
            (Path(p), "dir")
            for p in roots
            if Path(p).parent == folder
            and mode != "f"
            and in_scope(Path(p), roots, hidden)
            and Path(p).is_dir()
        )
    for path, kind in candidates:
        name = path.name.casefold()
        if name.startswith(prefix):
            result.append((path, kind, "", 100 if name == prefix else 80 if kind == "dir" else 70))
    return sorted(result, key=lambda r: (-r[3], r[0].name.casefold()))[:limit]


def score_name(path, term):
    name = path.name.casefold()
    if name == term:
        return 100
    if name.startswith(term):
        return 82
    if term in name:
        return 65
    if term in str(path).casefold():
        return 50
    return 25


def indexed(roots, term, mode, limit, hidden, fuzzy):
    if not DB.is_file():
        return []
    with contextlib.closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT scope FROM info").fetchone() != (fingerprint(roots, hidden),):
            return []
        params = {"q": term, "limit": limit * 3}
        if mode == "doc":
            sql = """SELECT path,kind,substr(body,max(1,instr(body,:q)-26),length(:q)+68)
                   FROM files WHERE """
            if (
                len(term) >= 3
                and db.execute("SELECT 1 FROM sqlite_master WHERE name='words'").fetchone()
            ):
                params["fts"] = '"' + term.replace('"', '""') + '"'
                sql += "rowid IN (SELECT rowid FROM words WHERE words MATCH :fts)"
            else:
                sql += "instr(body,:q)>0"
            sql += " ORDER BY length(name),name LIMIT :limit"
        else:
            conditions = ["instr(name,:q)>0"]
            if "/" in term or len(term.split()) > 1:
                db.create_function("fold", 1, str.casefold)
                conditions.append("instr(fold(path),:q)>0")
            if (
                fuzzy != "off"
                and (3 if fuzzy == "balanced" else 2) <= len(term) <= 32
                and "/" not in term
            ):
                params["pattern"] = "%" + "%".join(("!" if c in "!%_" else "") + c for c in term) + "%"
                conditions.append("name LIKE :pattern ESCAPE '!'")
            sql = "SELECT path,kind,'' FROM files WHERE (" + " OR ".join(conditions) + ")"
            if mode in ("f", "d"):
                sql += " AND kind=:kind"
                params["kind"] = "dir" if mode == "d" else "file"
            sql += """ ORDER BY name=:q DESC,instr(name,:q)=1 DESC,instr(name,:q)>0 DESC,
                     length(name),name LIMIT :limit"""
        result = []
        for name, kind, snippet in db.execute(sql, params):
            path = Path(name)
            if not in_scope(path, roots, hidden) or not path.exists():
                continue
            if mode == "doc":
                if allowed(path, roots) != "content" or not snippet:
                    continue
                score = 45
            else:
                score = score_name(path, term)
                if score == 25 and not fuzzy_name(path.name.casefold(), term, fuzzy):
                    continue
            result.append((path, kind, snippet, score))
        return sorted(result, key=lambda row: -row[3])[:limit]


def fuzzy_name(name, term, level):
    if level == "off" or len(term) < (3 if level == "balanced" else 2) or len(term) > 32:
        return False
    pos = -1
    for char in term:
        nxt = name.find(char, pos + 1)
        if nxt < 0 or (pos >= 0 and nxt - pos > (4 if level == "balanced" else 10)):
            return False
        pos = nxt
    return True


def find(roots, query, mode, limit, hidden=True, fuzzy="loose"):
    if not roots or not query:
        return []
    if mode != "doc" and path_query(query):
        return complete(roots, query, mode, limit, hidden)
    term = query.casefold()
    result = []
    seen = set()
    for path in dms_bridge.filenames(roots, term, mode, limit, fuzzy):
        try:
            if path in seen or not in_scope(path, roots, hidden):
                continue
            kind = "dir" if path.is_dir() else "file" if path.is_file() else None
        except (OSError, RuntimeError):
            continue
        if not kind or (mode == "d" and kind != "dir") or (mode == "f" and kind != "file"):
            continue
        score = score_name(path, term)
        if term not in path.name.casefold() and fuzzy == "off":
            continue
        result.append((path, kind, "", score))
        seen.add(path)
    # Keep local hidden names, substring matches, paths and body snippets.
    for row in indexed(roots, term, mode, limit, hidden, fuzzy):
        if row[0] not in seen:
            result.append(row)
            seen.add(row[0])
    if mode == "doc" or any(r[3] >= 50 for r in result) or len(term) < 2:
        return sorted(result, key=lambda r: -r[3])[:limit]
    for path, kind in live(roots, hidden, mode):
        if path in seen:
            continue
        score = score_name(path, term)
        if score == 50 and "/" not in term and len(term.split()) < 2:
            continue
        if score > 25 or fuzzy_name(path.name.casefold(), term, fuzzy):
            result.append((path, kind, "", score))
            seen.add(path)
    return sorted(result, key=lambda r: (-r[3], len(r[0].name), r[0].name))[:limit]
