"""Edit only the shortcut shipped by NiriFlow. Validate before atomically replacing it."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
from nf_language import tr

NIRI = Path.home() / ".config/niri"
BIND = "dms/binds.kdl"
RULE = 'hotkey-overlay-title="NiriFlow 搜索" { spawn-sh "exec python3 -IB ~/.config/dms/plugins/flowSearch/launcher.py"; }'
TITLES = (RULE, RULE.replace("NiriFlow 搜索", "NiriFlow Search"))
PATTERN = re.compile(r"^([ \t]*)([\w+]+) (" + "|".join(map(re.escape, TITLES)) + r")[ \t]*$", re.M)


def current():
    try:
        matches = PATTERN.findall((NIRI / BIND).read_text())
        return matches[0][1] if len(matches) == 1 else ""
    except OSError:
        return ""


def normalize(value):
    parts = value.strip().lower().replace("super", "mod").replace("control", "ctrl").split("+")
    modifiers = parts[:-1]
    if (
        not set(modifiers).intersection(("mod", "alt", "ctrl"))
        or len(modifiers) != len(set(modifiers))
        or set(modifiers) - {"mod", "ctrl", "alt", "shift"}
        or not re.fullmatch(r"[a-z0-9]|space|f(?:[1-9]|1[0-2])", parts[-1])
    ):
        raise ValueError(tr("Use Ctrl, Alt or Super with a letter, digit, Space or F1–F12"))
    return "+".join(k.capitalize() for k in parts)


def update(value):
    key = normalize(value)
    path = NIRI / BIND
    if path.is_symlink() or not current():
        raise ValueError(tr("No unique NiriFlow shortcut found. Kept your configuration."))
    original = path.read_text()
    candidate, count = PATTERN.subn(lambda m: m[1] + key + " " + m[3], original)
    main = (NIRI / "config.kdl").read_text()
    if count != 1 or main.count('include "dms/binds.kdl"') != 1:
        raise ValueError(tr("Unrecognized main configuration. Kept the current shortcut."))

    def signature(combo):
        return frozenset(combo.lower().replace("super", "mod").replace("control", "ctrl").split("+"))

    for source in [
        main,
        PATTERN.sub("", original),
        *(f.read_text() for f in path.parent.glob("*.kdl") if f != path),
    ]:
        for other in re.findall(r"(?m)^\s*([\w+]+\+[\w]+)\s+[^{}\n]*\{", source):
            if signature(other) == signature(key):
                raise ValueError(tr("Shortcut already in use. Choose another."))
    with tempfile.TemporaryDirectory(dir=NIRI, prefix=".flow-") as td:
        stage = Path(td)
        for f in NIRI.iterdir():
            if f != stage and f.name not in ("config.kdl", "dms"):
                (stage / f.name).symlink_to(f)
        (stage / "dms").mkdir()
        for f in path.parent.iterdir():
            if f != path:
                (stage / "dms" / f.name).symlink_to(f)
        (stage / "config.kdl").write_text(main)
        (stage / BIND).write_text(candidate)
        if subprocess.run(
            ["niri", "validate", "-c", str(stage / "config.kdl")], timeout=5, capture_output=True
        ).returncode:
            raise ValueError(tr("Niri validation failed. Kept the previous shortcut."))
        if path.read_text() != original:
            raise ValueError(tr("Shortcuts changed. Try again."))
        (stage / "previous").write_text(original)
        os.replace(stage / "previous", path.with_name(".niriflow-binds.previous"))
        os.replace(stage / BIND, path)
