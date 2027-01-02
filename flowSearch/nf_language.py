"""DMS passes its UI locale to helpers. Direct GTK launches use the saved session."""
import json
import os
from pathlib import Path


def language():
    code = os.getenv("NIRIFLOW_LANG")
    if not code:
        state = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
        try:
            code = json.loads((state / "dms/session.json").read_text()).get("locale")
        except (OSError, AttributeError, ValueError):
            pass
    if not isinstance(code, str) or not code:
        code = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
    return "zh" if code.lower().split(".")[0].replace("-", "_").split("_")[0] == "zh" else "en"


def messages(lang):
    if lang == "zh":
        try:
            data = json.loads((Path(__file__).parent / "translations/zh.json").read_text())
            return data["python"] if isinstance(data["python"], dict) else {}
        except (KeyError, OSError, TypeError, ValueError):
            pass
    return {}


LANG = language()
CATALOG = messages(LANG)


def tr(term):
    return CATALOG.get(term) or term
