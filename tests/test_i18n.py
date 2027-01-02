"""Check native DMS catalogs, CLI helpers, and language-independent search."""
import ast
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "flowSearch"))
import nf_language
import search
import rates
import binding


class Localization(unittest.TestCase):
    def test_native_catalogs(self):
        for plugin in ("displayOutput", "flowSearch", "flowUpdate", "remoteDesktop"):
            path = ROOT / plugin
            data = json.loads((path / "translations/zh.json").read_text())
            found = set()
            for f in (*path.rglob("*.qml"), *path.rglob("*.js")):
                for key, text in re.findall(r'\.trFor\("([^"]+)", ("[^"]+")\)', f.read_text()):
                    self.assertEqual(key, plugin)
                    term = json.loads(text)
                    self.assertTrue(data[key][term], (f, term))
                    found.add(term)
                    self.assertEqual(sorted(re.findall(r"%\d+", term)),
                                     sorted(re.findall(r"%\d+", data[key][term])))
            self.assertGreater(len(found), 10)
            self.assertEqual(set(data[plugin]), found)

    def test_search_catalog(self):
        translation = nf_language.messages("zh")
        for f in (ROOT / "flowSearch").glob("*.py"):
            for n in ast.walk(ast.parse(f.read_text())):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr"
                        and isinstance(n.args[0], ast.Constant)):
                    key = n.args[0].value
                    self.assertTrue(translation[key], key)
                    self.assertEqual(sorted(re.findall(r"{[^}]+}", key)),
                                     sorted(re.findall(r"{[^}]+}", translation[key])))
        self.assertEqual(nf_language.tr("Missing message"), "Missing message")

    def test_precedence(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, {"XDG_STATE_HOME": folder, "LANG": "fr_FR.UTF-8"}, clear=True
        ):
            self.assertEqual(nf_language.language(), "en")
            session = Path(folder) / "dms/session.json"
            session.parent.mkdir()
            session.write_text('{"locale":"zh_CN"}')
            self.assertEqual(nf_language.language(), "zh")
            os.environ["NIRIFLOW_LANG"] = "en_US"
            self.assertEqual(nf_language.language(), "en")

    def test_app_names_and_aliases(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, {"XDG_DATA_HOME": folder, "XDG_DATA_DIRS": folder}
        ):
            app = Path(folder) / "applications/example.desktop"
            app.parent.mkdir()
            app.write_text("[Desktop Entry]\nType=Application\nName=Files\nName[zh_CN]=文件\n")
            for lang, expected in (("en", "Files"), ("zh", "文件")):
                with patch.object(search, "LANG", lang):
                    item, = search.apps()
                    self.assertEqual(item[1], expected)
                    for alias in ("Files", "文件"):
                        self.assertIn(alias, item[2])
        self.assertEqual(rates.parse("人民币转美元汇率"), rates.parse("CNY to USD"))
        for rule in binding.TITLES:
            self.assertEqual(binding.PATTERN.fullmatch("Ctrl+space " + rule)[2], "Ctrl+space")


if __name__ == "__main__":
    unittest.main()
