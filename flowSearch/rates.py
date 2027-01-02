"""Convert locally using one dated public ECB reference table. Never send query text."""

import datetime as dt
from decimal import Decimal, InvalidOperation, localcontext
import http.client
import os
import re
import tempfile
import time
from urllib.request import urlopen
import xml.etree.ElementTree as ET

import documents as docs
from nf_language import tr

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
CODES = set(
    "EUR USD JPY BGN CZK DKK GBP HUF PLN RON SEK CHF ISK NOK TRY AUD BRL CAD CNY HKD IDR ILS INR KRW MXN MYR NZD PHP SGD THB ZAR".split()
)
ALIASES = {
    "人民币": "CNY",
    "RMB": "CNY",
    "元": "CNY",
    "￥": "CNY",
    "¥": "CNY",
    "块钱": "CNY",
    "美元": "USD",
    "美金": "USD",
    "美刀": "USD",
    "$": "USD",
    "欧元": "EUR",
    "€": "EUR",
    "英镑": "GBP",
    "£": "GBP",
    "日元": "JPY",
    "日币": "JPY",
    "港币": "HKD",
    "港元": "HKD",
    "韩元": "KRW",
    "加元": "CAD",
    "加币": "CAD",
    "澳元": "AUD",
    "澳币": "AUD",
    "新加坡元": "SGD",
    "新币": "SGD",
    "泰铢": "THB",
    "瑞士法郎": "CHF",
    "卢比": "INR",
    "新西兰元": "NZD",
    "马币": "MYR",
    "马来西亚林吉特": "MYR",
    "印尼盾": "IDR",
}
AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
PAIR = re.compile(
    rf"(?:(?P<amount>{AMOUNT})\s*)?(?P<base>[A-Z]{{3}}|[\u4e00-\u9fff]+?|[$¥￥€£])"
    rf"(?:\s*(?P<prefix>{AMOUNT}))?\s*(?:换算成|兑换成?|换成|转为?|换|兑|→|->|=|/|\s+TO\s+|\s+IN\s+)\s*"
    r"(?P<quote>[A-Z]{3}|[\u4e00-\u9fff]+|[$¥￥€£])"
)


def parse(text):
    match = PAIR.fullmatch(text.upper().removeprefix("=").removesuffix("汇率").removesuffix(" EXCHANGE RATE").strip())
    if not match or (match["amount"] and match["prefix"]):
        return
    base, quote = (ALIASES.get(match[k], match[k]) for k in ("base", "quote"))
    raw = (match["amount"] or match["prefix"] or "1").replace(",", "")
    if base in CODES and quote in CODES and base != quote and len(raw) <= 22:
        return Decimal(raw), base, quote


def table(raw):
    if len(raw) > 65536 or b"<!" in raw or b"\x00" in raw:
        raise ValueError("invalid ECB data")
    node = ET.fromstring(raw).find(".//{*}Cube[@time]")
    if node is None:
        raise ValueError("no reference date")
    date = dt.date.fromisoformat(node.attrib["time"])
    rates = {"EUR": Decimal(1)}
    for child in node:
        code = child.get("currency")
        value = Decimal(child.get("rate", ""))
        if code in CODES and value.is_finite() and 0 < value < 10**9:
            rates[code] = value
    if not {"CNY", "USD"} <= rates.keys() or date > dt.datetime.now(dt.timezone.utc).date():
        raise ValueError("invalid reference table")
    return date, rates


ERRORS = (OSError, ValueError, ET.ParseError, InvalidOperation, http.client.HTTPException)


def load():
    path = docs.CACHE / "ecb.xml"
    cached = None
    try:
        cached = table(path.read_bytes())
        if 0 <= time.time() - path.stat().st_mtime < 3600:
            return (*cached, False)
    except ERRORS:
        pass
    try:
        try:
            with urlopen(URL, timeout=3) as response:
                raw = response.read(65537)
        except (OSError, http.client.HTTPException):
            # A usable cache is preferable to a long wait on a poor connection.
            if cached and (dt.datetime.now(dt.timezone.utc).date() - cached[0]).days <= 7:
                return (*cached, True)
            with urlopen(URL, timeout=6) as response:
                raw = response.read(65537)
        current = table(raw)
        if cached and cached[0] > current[0]:
            return (*cached, True)
        docs.CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=docs.CACHE, delete=False) as file:
            file.write(raw)
        os.replace(file.name, path)
        return (*current, False)
    except ERRORS:
        if cached:
            return (*cached, True)
        raise ValueError(tr("Exchange rates unavailable. Check the connection and try again.")) from None


def quote(pair):
    amount, base, target = pair
    date, rates, offline = load()
    if (dt.datetime.now(dt.timezone.utc).date() - date).days > 7:
        raise ValueError(tr("Exchange rates expired. Connect to refresh."))
    if base not in rates or target not in rates:
        raise ValueError(tr("No reference rate for this currency on that date"))
    with localcontext() as ctx:
        ctx.prec = 40
        rate = rates[target] / rates[base]
        total = rate * amount
        # Retain significant digits for one-unit queries and tiny amounts.
        value = f"{total:.8g}" if amount == 1 or total < 1 else f"{total:.2f}"
        label = f"{value} {target}"
        detail = tr("{0} {1} · 1 {1} ≈ {2:.6g} {3} · ECB {4}").format(amount, base, rate, target, date)
        if offline:
            detail += tr(" · offline cache")
        return label, detail
