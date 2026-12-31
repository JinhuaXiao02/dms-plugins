"""Edit only the shortcut shipped by NiriFlow. Validate before atomically replacing it."""

import os
from pathlib import Path
import re
import subprocess
import tempfile

NIRI = Path.home() / ".config/niri"
BIND = "dms/binds.kdl"
RULE = 'hotkey-overlay-title="NiriFlow 搜索" { spawn-sh "exec python3 -IB ~/.config/dms/plugins/flowSearch/launcher.py"; }'
PATTERN = re.compile(r"^([ \t]*)([\w+]+) " + re.escape(RULE) + r"[ \t]*$", re.M)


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
        raise ValueError("请使用 Ctrl、Alt 或 Super 配合字母、数字、Space 或 F1–F12")
    return "+".join(k.capitalize() for k in parts)


def update(value):
    key = normalize(value)
    path = NIRI / BIND
    if path.is_symlink() or not current():
        raise ValueError("没有唯一的 NiriFlow 绑定，保留自定义配置")
    original = path.read_text()
    candidate, count = PATTERN.subn(lambda m: m[1] + key + " " + RULE, original)
    main = (NIRI / "config.kdl").read_text()
    if count != 1 or main.count('include "dms/binds.kdl"') != 1:
        raise ValueError("未识别主配置，保留当前快捷键")

    def signature(combo):
        return frozenset(combo.lower().replace("super", "mod").replace("control", "ctrl").split("+"))

    for source in [
        main,
        PATTERN.sub("", original),
        *(f.read_text() for f in path.parent.glob("*.kdl") if f != path),
    ]:
        for other in re.findall(r"(?m)^\s*([\w+]+\+[\w]+)\s+[^{}\n]*\{", source):
            if signature(other) == signature(key):
                raise ValueError("快捷键已被占用，请换一组")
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
            raise ValueError("Niri 配置检查未通过，已保留原快捷键")
        if path.read_text() != original:
            raise ValueError("快捷键配置已变化，请重试")
        (stage / "previous").write_text(original)
        os.replace(stage / "previous", path.with_name(".niriflow-binds.previous"))
        os.replace(stage / BIND, path)
