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
    "sind": lambda x: math.sin(math.radians(x)),
    "cosd": lambda x: math.cos(math.radians(x)),
    "tand": lambda x: math.tan(math.radians(x)),
    "asind": lambda x: math.degrees(math.asin(x)),
    "acosd": lambda x: math.degrees(math.acos(x)),
    "atand": lambda x: math.degrees(math.atan(x)),
    "rint": round,
    "rad": math.radians,
    "deg": math.degrees,
    "fact": lambda x: math.gamma(x + 1),
    "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x),
    **{
        k: getattr(math, k)
        for k in (
            "log2",
            "log10",
            "exp",
            "floor",
            "ceil",
            "asin",
            "acos",
            "atan",
            "sinh",
            "cosh",
            "tanh",
            "asinh",
            "acosh",
            "atanh",
        )
    },
}
BINARY = {"fmod": math.fmod, "hypot": math.hypot, "min": min, "max": max, "pow": math.pow}
CONSTANTS = {
    "pi": math.pi,
    "e": math.e,
    "phi": (1 + math.sqrt(5)) / 2,
}


def evaluate(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        value = node.value
    elif isinstance(node, ast.Name) and node.id in CONSTANTS:
        value = CONSTANTS[node.id]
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
        and (
            (node.func.id in FUNCS and len(node.args) == 1)
            or (node.func.id in BINARY and len(node.args) == 2)
        )
        and not node.keywords
    ):
        func = FUNCS if len(node.args) == 1 else BINARY
        value = func[node.func.id](*(evaluate(arg) for arg in node.args))
    else:
        raise ValueError()
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 1e100:
        raise ValueError()
    return value


# Each row has a common base. Decimal storage units and binary units are distinct.
UNITS = [
    {
        "mm": 0.001,
        "nm": 1e-9,
        "um": 1e-6,
        "nmi": 1852,
        "cm": 0.01,
        "m": 1,
        "km": 1000,
        "mi": 1609.344,
        "in": 0.0254,
        "ft": 0.3048,
        "yd": 0.9144,
    },
    {
        "mg": 0.000001,
        "g": 0.001,
        "kg": 1,
        "t": 1000,
        "lb": 0.45359237,
        "oz": 0.028349523125,
        "斤": 0.5,
        "st": 6.35029318,
    },
    {"ms": 0.001, "s": 1, "min": 60, "h": 3600, "day": 86400, "week": 604800, "year": 31557600},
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
    {
        "ml": 0.001,
        "l": 1,
        "m3": 1000,
        "cl": 0.01,
        "cup": 0.2365882365,
        "pt": 0.473176473,
        "qt": 0.946352946,
        "gal": 3.785411784,
        "tbsp": 0.01478676478125,
        "tsp": 0.00492892159375,
    },
    {
        "m2": 1,
        "cm2": 0.0001,
        "km2": 1e6,
        "ha": 10000,
        "ft2": 0.3048**2,
        "in2": 0.0254**2,
        "yd2": 0.9144**2,
        "acre": 4046.8564224,
    },
    {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "knot": 1852 / 3600, "ft/s": 0.3048},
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


for symbol, words in {
    "nm": "nanometer",
    "um": "micrometer µm μm micron",
    "mm": "millimeter",
    "m": "meter metre",
    "cm": "centimeter",
    "km": "kilometer kilometre",
    "in": "inch inches",
    "ft": "foot feet",
    "mi": "mile",
    "yd": "yard",
    "g": "gram",
    "lb": "pound",
    "kg": "kilogram",
    "mg": "milligram",
    "oz": "ounce",
    "st": "stone",
    "l": "liter litre",
    "ml": "milliliter",
    "gal": "gallon",
    "pt": "pint",
    "qt": "quart",
    "tbsp": "tablespoon",
    "tsp": "teaspoon",
    "s": "second sec",
    "min": "minute",
    "h": "hour hr",
    "year": "yr",
    "ms": "millisecond",
    "b": "byte",
    "kb": "kilobyte",
    "mb": "megabyte",
    "gb": "gigabyte",
    "tb": "terabyte",
    "ha": "hectare",
    "c": "celsius centigrade",
    "k": "kelvin",
    "f": "fahrenheit",
    "km/h": "kph kmh",
    "m/s": "mps",
    "ft/s": "fps",
    "knot": "kn",
}.items():
    for alias in words.split():
        ALIASES[alias] = symbol
        ALIASES[alias + "s"] = symbol
for group in UNITS:
    for name in group:
        if len(name) > 2 and name.isalpha():
            ALIASES.setdefault(name + "s", name)


def unit(name):
    name = name.lower().replace("°", "").replace("²", "2").replace("³", "3")
    units = {
        "meters per second": "m/s",
        "meter per second": "m/s",
        "miles per hour": "mph",
        "mile per hour": "mph",
        "kilometers per hour": "km/h",
        "kilometer per hour": "km/h",
        "nautical miles": "nmi",
        "nautical mile": "nmi",
        "feet per second": "ft/s",
        "foot per second": "ft/s",
        "degrees celsius": "c",
        "degrees fahrenheit": "f",
    }
    if name in units:
        return units[name]
    if name.startswith(("square ", "sq ")):
        return unit(name.split(" ", 1)[1]) + "2"
    return ALIASES.get(name, name)


def convert(value, a, b):
    if a in ("c", "f", "k") and b in ("c", "f", "k"):
        c = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[a]
        return {"c": c, "f": c * 9 / 5 + 32, "k": c + 273.15}[b]
    for group in UNITS:
        if a in group and b in group:
            return value * group[a] / group[b]
    raise ValueError()


def postfix(text):
    """Translate postfix percent and factorial on literals, calls or parentheses."""
    for _ in range(24):
        match = re.search(r"!(?!=)|%(?!\s*[\w.(])", text)
        if not match:
            return text
        left = text[: match.start()].rstrip()
        if left.endswith(")"):
            depth = 0
            for start in range(len(left) - 1, -1, -1):
                depth += (left[start] == ")") - (left[start] == "(")
                if not depth:
                    break
            if depth:
                raise ValueError()
            while start and left[start - 1].isalpha():
                start -= 1
        else:
            token = re.search(r"(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$|[a-z]+$", left)
            if not token:
                raise ValueError()
            start = token.start()
        arg = left[start:]
        value = f"fact({arg})" if match[0] == "!" else f"({arg}/100)"
        text = left[:start] + value + text[match.end() :]
    raise ValueError()


def answer(query):
    text = query.removeprefix("=").removesuffix("=").strip()
    if not text or len(text) > 120:
        return None
    try:
        m = re.fullmatch(
            r"(?:convert\s+)?([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)?\s*"
            r"([\w°µ℃℉/²³]+(?: [\w]+){0,2})\s*(?:->|→|换算成|转为|转|=|\s+(?:to|in|as|into)\s+)\s*"
            r"([\w°µ℃℉/²³]+(?: [\w]+){0,2})",
            text,
            re.I,
        )
        if m:
            n, a, b = m.groups()
            value = convert(float(n or 1), unit(a), unit(b))
            if math.isfinite(value):
                return f"{value:.12g} {b}"
            return None
        if (
            not query.startswith("=")
            and not query.endswith("=")
            and not re.search(r"\d\s*[-+*/÷×%^]|\w+\(|[)\d]!|\bmod\b|\b(?:pi|phi)\b|π", text)
        ):
            return None
        text = text.replace("×", "*").replace("÷", "/").replace("^", "**").replace("π", "pi")
        text = postfix(re.sub(r"\bmod\b", "%", text.lower()))
        if not re.fullmatch(r"[\d\s().,+\-*/%a-zA-Z]+", text):
            return None
        val = evaluate(ast.parse(text, mode="eval").body)
        return str(val) if type(val) is int else f"{val:.12g}"
    except (ValueError, SyntaxError, ArithmeticError, RecursionError):
        return None


def url(template, term):
    return template.replace("{query}", quote_plus(term))
