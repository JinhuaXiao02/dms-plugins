"""Local GTK emoji catalogue, search and per-user selections. No clipboard reads."""
from dataclasses import dataclass
from nf_language import LANG
import json
import os
from pathlib import Path
import subprocess
import tempfile

# Common chat terms which differ from formal Unicode names. GTK supplies the
# full catalogue and localized keywords. These also work without zh.gresource.
ALIASES = {
    "😀": "笑脸 开心 嘿嘿 xiaolian", "😄": "哈哈 开心 haha", "😁": "露齿笑", "😊": "微笑 开心 weixiao",
    "😂": "笑哭 哈哈 大笑 xiaoku", "🤣": "笑死 大笑 打滚", "😅": "尴尬 汗", "🥹": "感动 泪目",
    "😭": "哭 大哭 流泪", "😉": "眨眼", "🥰": "喜欢 爱你", "😍": "花痴 喜欢", "😘": "亲亲 飞吻",
    "😎": "酷 墨镜", "🤔": "思考 疑问", "🙃": "倒脸", "🥺": "委屈 求求", "😡": "生气 愤怒",
    "😴": "睡觉 晚安", "😱": "震惊", "😇": "天使", "🥳": "派对 庆祝", "🤗": "抱抱 拥抱",
    "👍": "点赞 赞 棒 支持 dianzan", "👎": "踩 反对", "👌": "好的 可以 OK", "👋": "挥手 你好 再见",
    "🙏": "谢谢 感谢 拜托 祈祷", "👏": "鼓掌 拍手", "🫶": "比心", "💪": "加油 努力",
    "❤️": "爱心 红心 爱你 aixin", "💖": "爱心 喜欢", "🎉": "庆祝 恭喜 礼花", "🎂": "生日 蛋糕",
    "🔥": "火 火焰 热门", "✨": "闪闪 发光", "⭐": "星星", "🌹": "玫瑰 鲜花", "🌙": "月亮 晚安",
    "🐶": "狗头 小狗", "🐱": "猫咪 小猫", "🐼": "熊猫", "🍉": "西瓜 吃瓜", "🍎": "苹果",
    "☕": "咖啡", "🚀": "火箭 起飞", "💯": "满分", "✅": "完成 正确 对勾", "❌": "叉 错误",
    "👩‍💻": "女程序员 开发", "🇨🇳": "中国 国旗",
}
STATE = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "niriflow/emoji.json"


@dataclass(frozen=True)
class Item:
    char: str
    name: str
    terms: tuple
    group: int


def record(row):
    if len(row) == 6:
        points, en, name, keywords, local, group = row
    else:
        points, name, local, group = row
        en, keywords = name, []
    # GTK uses a modifier slot in skin-tone variants. The base character has
    # no modifier. Keep variation selectors, flag pairs and ZWJ sequences.
    char = "".join(chr(cp or 0xFE0F) for cp in points if not 0x1F3FB <= cp <= 0x1F3FF)
    if not char or any(ord(c) < 32 or ord(c) == 127 for c in char):
        return None
    words = [name, en, *ALIASES.get(char, "").split(), *local, *keywords]
    return Item(char, name if LANG == "zh" else en, tuple(dict.fromkeys(w.casefold() for w in words if w)), group)


def catalogue():
    from gi.repository import GLib, Gio
    for locale in ("zh", "en"):
        try:
            path = f"/org/gtk/libgtk/emoji/{locale}.data"
            if locale == "zh":
                res = Gio.Resource.load("/usr/share/gtk-4.0/emoji/zh.gresource")
                data = res.lookup_data(path, 0)
            else:
                data = Gio.resources_lookup_data(path, 0)
            for schema in ("a(aussasasu)", "a(ausasu)"):
                rows = GLib.Variant.new_from_bytes(GLib.VariantType.new(schema), data, False)
                if rows.is_normal_form() and rows.n_children():
                    items = (record(row) for row in rows.unpack())
                    return {it.char: it for it in items if it}
        except (GLib.Error, ValueError, TypeError, OverflowError):
            continue
    return {c: Item(c, names.split()[0] if LANG == "zh" else c, tuple(names.casefold().split()), 0)
            for c, names in ALIASES.items()}


def matches(items, query):
    words = query.casefold().split()[:8]
    if not words:
        return list(items)

    def rank(it, word):
        if word == it.char or word in ALIASES.get(it.char, "").casefold().split():
            return 0
        if word in it.terms:
            return 1
        if any(t.startswith(word) for t in it.terms):
            return 2
        if any(word in t for t in it.terms):
            return 3
        return 99

    # For synonyms such as 爱心, prefer the common red heart over decorated variants.
    priority = {char: i for i, char in enumerate(ALIASES)}
    ranked = []
    for i, it in enumerate(items.values()):
        scores = [rank(it, word) for word in words]
        if max(scores) < 99:
            ranked.append((sum(scores), priority.get(it.char, len(priority) + i), it.char))
    return [char for _, _, char in sorted(ranked)]


class History:
    def __init__(self, items, path=STATE):
        self.path = path
        self.items = items
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            raw = {}

        def read(key):
            values = raw.get(key) if isinstance(raw, dict) else None
            if not isinstance(values, list):
                return []
            return list(dict.fromkeys(c for c in values if isinstance(c, str) and c in items))

        self.recent = read("recent")[:36]
        self.favorites = read("favorites")

    def update(self, action, char=None):
        if action == "clear":
            self.recent.clear()
        elif char not in self.items:
            return
        elif action == "use":
            self.recent = [char] + [c for c in self.recent if c != char][:35]
        elif action == "star":
            if char in self.favorites:
                self.favorites.remove(char)
            else:
                self.favorites.insert(0, char)
        else:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
            path = Path(tmp) / "emoji.json"
            path.write_text(json.dumps({"recent": self.recent, "favorites": self.favorites},
                                       ensure_ascii=False), encoding="utf-8")
            path.chmod(0o600)
            os.replace(path, self.path)


def focused():
    """Keep only the window identity. Never activate a window on the user's behalf."""
    try:
        p = subprocess.run(["niri", "msg", "-j", "focused-window"], timeout=0.35,
                           capture_output=True, text=True, check=True)
        window = json.loads(p.stdout)
        if isinstance(window, dict) and type(window.get("id")) is int and window.get("is_focused"):
            return window["id"], window.get("pid")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def type_into(target, char):
    if not target or focused() != target:
        return False
    try:
        subprocess.run(["wtype", "--", char], timeout=2, check=True, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
