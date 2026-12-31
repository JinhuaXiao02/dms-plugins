"""Bounded arithmetic, unit conversions, and local-only URL suggestions."""

import ast
import math
import operator
import re
from urllib.parse import quote_plus

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "log": math.log10,
    "ln": math.log,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "round": round,
}


def evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.Name) and node.id in ("pi", "e"):
        value = getattr(math, node.id)
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = evaluate(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
    elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = evaluate(node.left), evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) > 100:
            raise ValueError()
        value = OPS[type(node.op)](a, b)
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in FUNCS
        and len(node.args) == 1
        and not node.keywords
    ):
        value = FUNCS[node.func.id](evaluate(node.args[0]))
    else:
        raise ValueError()
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1e100:
        raise ValueError()
    return value


# Each row has a common base. Decimal storage units and binary units are distinct.
UNITS = [
    {
        "mm": 0.001,
        "cm": 0.01,
        "m": 1,
        "km": 1000,
        "mi": 1609.344,
        "in": 0.0254,
        "ft": 0.3048,
        "yd": 0.9144,
    },
    {"mg": 0.000001, "g": 0.001, "kg": 1, "t": 1000, "lb": 0.45359237, "oz": 0.028349523125, "斤": 0.5},
    {"ms": 0.001, "s": 1, "min": 60, "h": 3600, "day": 86400},
    {
        "b": 1,
        "kb": 1000,
        "mb": 1e6,
        "gb": 1e9,
        "tb": 1e12,
        "kib": 1024,
        "mib": 1024**2,
        "gib": 1024**3,
        "tib": 1024**4,
    },
    {"ml": 0.001, "l": 1, "m3": 1000},
    {"m2": 1, "cm2": 0.0001, "km2": 1e6, "ha": 10000},
    {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704},
]
ALIASES = {
    "毫米": "mm",
    "厘米": "cm",
    "米": "m",
    "公里": "km",
    "千米": "km",
    "英里": "mi",
    "英寸": "in",
    "英尺": "ft",
    "公斤": "kg",
    "千克": "kg",
    "克": "g",
    "磅": "lb",
    "吨": "t",
    "毫升": "ml",
    "升": "l",
    "平方公里": "km2",
    "平方米": "m2",
    "秒": "s",
    "分钟": "min",
    "小时": "h",
    "天": "day",
    "摄氏度": "c",
    "华氏度": "f",
    "开尔文": "k",
    "℃": "c",
    "℉": "f",
    "字节": "b",
}


def unit(name):
    name = name.lower().replace("°", "").replace("²", "2").replace("³", "3")
    return ALIASES.get(name, name)


def convert(value, a, b):
    if a in ("c", "f", "k") and b in ("c", "f", "k"):
        c = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[a]
        return {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[b]
    for group in UNITS:
        if a in group and b in group:
            return value * group[a] / group[b]
    raise ValueError()


def answer(query):
    text = query.removeprefix("=").strip()
    if not text or len(text) > 120:
        return None
    try:
        m = re.fullmatch(
            r"([+-]?(?:\d+\.?\d*|\.\d+))\s*([^\s=→转]+?)\s*(?:->|→|换算成|转为|转|=|\s+to\s+|\s+in\s+)\s*(\S+)",
            text,
            re.I,
        )
        if m:
            n, a, b = m.groups()
            value = convert(float(n), unit(a), unit(b))
            if math.isfinite(value):
                return f"{value:.12g} {b}"
            return None
        if not query.startswith("=") and not re.search(r"\d\s*[-+*/÷×%^]|\w+\(", text):
            return None
        text = text.replace("×", "*").replace("÷", "/").replace("^", "**").replace("π", "pi")
        if not re.fullmatch(r"[\d\s().+\-*/%a-zA-Z]+", text):
            return None
        val = evaluate(ast.parse(text, mode="eval").body)
        return str(val) if type(val) is int else f"{val:.12g}"
    except (ValueError, SyntaxError, ArithmeticError, RecursionError):
        return None


def url(template, term):
    return template.replace("{query}", quote_plus(term))
