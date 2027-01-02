"""Check plugin entry points without loading the desktop."""
import json
import os
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
formatter = shutil.which("qmlformat") or next((p for p in (
    "/usr/lib/qt6/bin/qmlformat", "/usr/lib64/qt6/bin/qmlformat"
) if os.access(p, os.X_OK)), None)
if not formatter:
    raise SystemExit("Install Qt 6 qmlformat first")
for name in ("displayOutput", "remoteDesktop", "flowSearch", "flowUpdate"):
    folder = root / name
    manifest = json.loads((folder / "plugin.json").read_text())
    if manifest["id"] != name:
        raise SystemExit(f"Incorrect plugin ID for {name}")
    for field in ("component", "settings", "startupCheck"):
        if field == "startupCheck" and field not in manifest:
            continue
        entry = (folder / manifest[field]).resolve()
        if not entry.is_relative_to(folder) or not entry.is_file():
            raise SystemExit(f"Invalid {field} in {name}")
    for role, filename in manifest.get("components", {}).items():
        component = (folder / filename).resolve()
        if not component.is_relative_to(folder.resolve()) or not component.is_file():
            raise SystemExit(f"Invalid {role} in {name}")
    for path in sorted(folder.rglob("*.qml")):
        subprocess.run([formatter, str(path)], check=True, stdout=subprocess.DEVNULL)
    print(name, "OK")
