"""Exercise local search with temporary roots only. Never open a browser or real app."""

import datetime as dt
import io
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "flowSearch"))
import search
import documents as docs
import quick
import palette
import rates
import binding


class Search(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.home = Path(td.name)
        self.root = self.home / "资料 文件"
        self.root.mkdir()
        cache = self.home / "cache"
        replacements = patch.multiple(
            docs,
            HOME=self.home,
            CONF=self.home / "config/search.json",
            CACHE=cache,
            DB=cache / "index.db",
        )
        replacements.start()
        self.addCleanup(replacements.stop)

    def test_scope_and_rebuild(self):
        paths = [
            self.root / "规划.txt",
            self.root / "分组/清单.txt",
            self.root / ".hidden/hidden.txt",
            self.root / "private/私有.txt",
            self.home / "external.txt",
            self.root / "id.pem",
        ]
        for path in paths:
            path.parent.mkdir(exist_ok=True)
            path.write_text("项目预算 中国测试 ready")
        (self.root / "shortcut.txt").symlink_to(paths[4])
        self.assertEqual(docs.config()["folders"], {})
        docs.index()
        self.assertFalse(docs.DB.exists())
        docs.change("add", str(self.root), "names")
        docs.index()
        self.assertEqual(docs.status()["count"], 5)
        self.assertEqual(len(search.query("f TXT", [])), 3)
        self.assertEqual(len(search.query("d 分组", [])), 1)
        self.assertEqual(search.query("doc 中国测试", [])[0]["kind"], "settings")
        docs.change("add", str(self.root), "content")
        docs.change("add", str(self.root / "分组"), "exclude")
        docs.index()
        for text in ["项目预算", "中国", "READY"]:
            result = search.query("doc " + text, [])
            self.assertEqual([r["name"] for r in result], ["规划.txt"])
        paths[0].write_text("更新后")
        docs.index()
        self.assertEqual(search.query("doc 中国", []), [])
        self.assertEqual(len(search.query("doc 更新后", [])), 1)
        paths[0].unlink()
        self.assertEqual(search.query("f 规划", []), [])
        docs.change("remove", str(self.root))
        self.assertFalse(docs.DB.exists())

    def test_hidden_names_only(self):
        for name in (
            ".config/niri/settings.txt",
            ".hello.md",
            ".git/HEAD",
            ".cache/file.txt",
            ".ssh/config",
            ".env.local",
            ".gnupg/settings.txt",
            "keyrings/a.txt",
            ".config/skip/invisible.txt",
            ".config/keys.pem",
            ".config/app/.env",
        ):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("hidden body")
        (self.root / ".config/link").symlink_to(self.home)
        docs.change("add", str(self.root), "content")
        docs.change("add", str(self.root / ".config/skip"), "exclude")
        with patch.object(docs, "extract", side_effect=AssertionError("read hidden body")):
            docs.index()
        self.assertEqual(docs.status()["count"], 5)
        self.assertEqual(search.query("f hello", [])[0]["name"], ".hello.md")
        self.assertEqual(search.query("d .config", [])[0]["name"], ".config")
        self.assertEqual(len(search.query("f settings", [])), 1)
        self.assertFalse(search.query("doc hidden", []))
        docs.change("hidden", "off")
        self.assertFalse(docs.DB.exists())
        docs.index()
        self.assertEqual(docs.status()["count"], 0)
        docs.change("remove", str(self.root))
        docs.change("add", str(self.root / ".config"), "content")
        docs.index()
        self.assertEqual(docs.status()["count"], 0)
        docs.change("hidden", "on")
        docs.index()
        self.assertFalse(search.query("doc hidden", []))
        self.assertEqual(len(search.query("f settings", [])), 1)
        with self.assertRaises(ValueError):
            docs.change("add", str(self.root / ".ssh"), "names")

    def test_live_scope_and_completion(self):
        base = self.root
        (base / "Reports").mkdir()
        (base / "Reports/AnnualMeetingDraft.md").write_text("Example content 摘要内容")
        (base / "Reports/.project").write_text("secret")
        (base / "Reports/PrivateArea").mkdir()
        (base / "Reports/PrivateArea/denied.txt").touch()
        outside = self.home / "other"
        outside.mkdir()
        (outside / "denied.txt").touch()
        (base / "Reports/shortcut").symlink_to(outside)
        docs.change("add", str(base), "content")
        docs.change("add", str(base / "Reports/PrivateArea"), "exclude")
        docs.index()
        (base / "Reports/FreshRecord.txt").touch()
        self.assertEqual(search.query("f FreshRecord", [])[0]["name"], "FreshRecord.txt")
        self.assertEqual(search.query("f AnMeDr", [])[0]["name"], "AnnualMeetingDraft.md")
        self.assertEqual(search.query("f reports/ann", [])[0]["name"], "AnnualMeetingDraft.md")
        self.assertIn("摘要内容", search.query("doc 摘要", [])[0]["comment"])
        self.assertFalse(search.query("doc secret", []))
        self.assertEqual(search.query("~/资料 文件/Rep", [])[0]["name"], "Reports")
        self.assertEqual(
            {r["name"] for r in search.query("~/资料 文件/Reports/", [])},
            {"AnnualMeetingDraft.md", ".project", "FreshRecord.txt"},
        )
        for q in (
            "~/other/",
            "~/资料 文件/../other/",
            "~/资料 文件/Reports/PrivateArea/",
            "~/资料 文件/Reports/shortcut/",
            "f denied",
        ):
            self.assertEqual(search.query(q, []), [], q)
        self.assertEqual(search.query("~/资料 文件/Reports/.", [])[0]["name"], ".project")
        docs.change("option", "fuzzy", "off")
        self.assertEqual(search.query("f AnMeDr", []), [])
        docs.change("hidden", "off")
        self.assertFalse(search.query("~/资料 文件/Reports/.", []))

    @patch.object(rates, "urlopen")
    def test_currency(self, get):
        today = dt.datetime.now(dt.timezone.utc).date()
        xml = f'<Cube><Cube time="{today}"><Cube currency="USD" rate="1.2"/><Cube currency="CNY" rate="8"/></Cube></Cube>'.encode()
        get.return_value = io.BytesIO(xml)
        for q in ["100人民币转美元", "100 CNY to USD", "100元换美金", "100 RMB/USD", "￥100兑美元"]:
            result = palette.results(q, [])[0]
            self.assertEqual(result["target"], "15.00 USD", q)
            self.assertIn(str(today), result["comment"])
        self.assertEqual(search.query("美元兑人民币", [])[0]["kind"], "copy")
        self.assertEqual(search.query("$30换人民币", [])[0]["name"], "200.00 CNY")
        self.assertIsNone(rates.parse("foo/bar"))
        get.assert_called_once_with(rates.URL, timeout=3)
        path = docs.CACHE / "ecb.xml"
        os.utime(path, (0, 0))
        get.side_effect = OSError()
        self.assertIn("离线缓存", search.query("美元兑人民币", [])[0]["comment"])
        path.write_bytes(xml.replace(str(today).encode(), str(today - dt.timedelta(days=9)).encode()))
        self.assertEqual(search.query("人民币转美元", [])[0]["kind"], "notice")
        path.unlink()
        self.assertEqual(palette.results("人民币转美元", [])[0]["kind"], "notice")
        get.side_effect = [TimeoutError(), io.BytesIO(xml)]
        self.assertEqual(search.query("100人民币转美元", [])[0]["target"], "15.00 USD")
        self.assertEqual(get.call_args.kwargs["timeout"], 6)
        docs.change("option", "currency", "false")
        get.reset_mock()
        self.assertEqual(search.query("人民币转美元", [])[0]["kind"], "settings")
        get.assert_not_called()

    def test_shortcut(self):
        with patch.object(binding, "NIRI", self.home), patch.object(binding.subprocess, "run") as run:
            path = self.home / binding.BIND
            path.parent.mkdir()
            path.write_text("binds {\n Ctrl+space " + binding.RULE + "\n}\n")
            (self.home / "config.kdl").write_text(
                'include "dms/binds.kdl"\nbinds {\n Mod+D { spawn "dms"; }\n}\n'
            )
            orig = path.read_text()
            for key in ("Mod+D", "Super+D", "Z", 'Ctrl+Z";', "Ctrl+Ctrl+X"):
                with self.assertRaises(ValueError):
                    binding.update(key)
            run.return_value.returncode = 1
            with self.assertRaises(ValueError):
                binding.update("Ctrl+Alt+Z")
            self.assertEqual(path.read_text(), orig)
            run.return_value.returncode = 0
            binding.update("Ctrl+Alt+Z")
            self.assertEqual(binding.current(), "Ctrl+Alt+Z")
            self.assertEqual(path.with_name(".niriflow-binds.previous").read_text(), orig)

    def test_app_context_cache(self):
        with patch.object(
            search, "apps", return_value=[("test", "Desk", "Desk", "paint graphics")]
        ) as apps:
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.home)}):
                (self.home / "applications").mkdir()
                index = search.app_index()
                self.assertEqual(search.query("app graphics", index)[0]["target"], "test")
                self.assertEqual(search.query("app paint", search.app_index())[0]["target"], "test")
                apps.assert_called_once()

    def test_word(self):
        with zipfile.ZipFile(self.root / "论文.docx", "w") as f:
            f.writestr(
                "word/document.xml",
                '<w:document xmlns:w="urn:example"><w:p><w:t>算法</w:t><w:t>分析</w:t></w:p></w:document>',
            )
        with zipfile.ZipFile(self.root / "坏.docx", "w") as f:
            f.writestr("word/document.xml", "<!DOCTYPE test><test/>")
        docs.change("add", str(self.root), "content")
        docs.index()
        self.assertEqual(search.query("doc 算法分析", [])[0]["name"], "论文.docx")
        self.assertEqual(search.query("doc test", []), [])

    @patch.object(search, "windows", return_value=[])
    def test_palette(self, _):
        apps = [("test", "编辑器", "编辑器 visual studio code", ())]
        for term in ("vsc", "vs", "vscode"):
            self.assertEqual(palette.results(term, apps)[0]["kind"], "app")
        docs.change("option", "fuzzy", "off")
        self.assertNotIn("app", [r["kind"] for r in palette.results("vsc", apps)])
        self.assertEqual(palette.results("显示器", [])[0]["target"], "displays")
        self.assertEqual(palette.results("github.com/test", [])[0]["target"], "https://github.com/test")
        self.assertEqual(palette.results("127.0.0.1:5000", [])[0]["target"], "http://127.0.0.1:5000")
        for text in [
            "file:///etc/hosts",
            "javascript:test",
            "a@site.com",
            "x.pdf",
            ".config",
            "https://a:bad",
        ]:
            self.assertFalse(palette.address(text))
        with patch("subprocess.Popen", side_effect=AssertionError("ran command during search")):
            self.assertEqual(palette.results("echo hello", [])[0]["kind"], "command")
            self.assertEqual(palette.command_args('echo "a b" ; ls')[1:], ["a b", ";", "ls"])
            self.assertIsNone(palette.command_args("/bin/echo hello"))
            docs.change("option", "commands", "false")
            self.assertNotIn("command", [r["kind"] for r in palette.results("echo hello", [])])
        with self.assertRaises(ValueError):
            docs.change("option", "foreground", "#ffff; }")
        with self.assertRaises(ValueError):
            docs.change("option", "files", "2000")

    @patch.object(search, "windows", return_value=[])
    def test_history_and_fallback(self, _):
        for word in ("alpha", "bravo", "charlie"):
            (self.root / (word + ".txt")).write_text("alpha body")
        docs.change("add", str(self.root), "content")
        docs.index()
        rows = palette.results("txt", [])
        self.assertEqual(rows[0]["name"], "alpha.txt")
        palette.record(rows[1])
        self.assertEqual(palette.results("txt", [])[0]["name"], "bravo.txt")
        self.assertNotIn("bravo", (docs.CACHE / "usage.json").read_text())
        self.assertEqual(sum(i["kind"] == "local" for i in palette.results("alpha", [])), 1)
        self.assertEqual(sum(i["kind"] == "local" for i in palette.results("body", [])), 3)
        docs.change("option", "files", 1)
        self.assertEqual(sum(i["kind"] == "local" for i in palette.results("body", [])), 1)

    def test_calculator(self):
        for q, v in [
            ("=2^8", "256"),
            ("hypot(3,4)", "5"),
            ("5!", "120"),
            ("(3+2)!", "120"),
            ("7 mod 3", "1"),
            ("12+3=", "15"),
            ("50%", "0.5"),
            ("sind(30)", "0.5"),
            ("cosd(60)", "0.5"),
            ("10 meters per second to mph", "22.3693629205 mph"),
            ("cup to qt", "0.25 qt"),
            ("2 ft in in", "24 in"),
            ("sin(rad(30))", "0.5"),
            ("=sqrt(81) + 3", "12"),
            ("1.5km to m", "1500 m"),
            ("10公里转米", "10000 米"),
            ("32 F to C", "0 C"),
            ("1 GiB to MiB", "1024 MiB"),
            ("200 × 15 / 100", "30"),
        ]:
            self.assertEqual(quick.answer(q), v)
        for q in (
            "=__import__('os')",
            "=3**99999999",
            "1/0",
            "=x.y",
            "1kg to km",
            "=True",
            "=2^2^1000",
        ):
            self.assertIsNone(quick.answer(q))

    def test_engines(self):
        docs.change("engine", "lab", "https://example.org/?q={query}")
        with patch("subprocess.run", side_effect=AssertionError("unexpected process")):
            item = search.query("lab a & b", [])[0]
        self.assertEqual(item["target"], "https://example.org/?q=a+%26+b")
        for template in ("file:///{query}", "https://{query}/a", "http://alt/{query}", "https://test/"):
            with self.assertRaises(ValueError):
                docs.change("engine", "alt", template)
        docs.change("unengine", "lab")
        self.assertNotIn("lab", docs.config()["engines"])

    @unittest.skipUnless(shutil.which("uconv"), "requires ICU")
    def test_pinyin(self):
        labels = search.romanize(["文件管理器"])
        self.assertEqual(labels["文件管理器"], ("wenjianguanliqi", "wjglq"))
        rows = [("test", "文件管理器", "文件管理器", labels["文件管理器"])]
        for q in ("wjglq", "wenjianguanliqi", "wenjianguanliqu"):
            self.assertEqual(search.query("app " + q, rows)[0]["target"], "test")

    @patch.object(search, "windows", return_value=[{"id": 27, "title": "Research", "app_id": "kitty"}])
    def test_window(self, _):
        self.assertEqual(search.query("win research", [])[0]["target"], "27")

    def test_server(self):
        args = [sys.executable, "-IB", str(Path(search.__file__)), "serve"]
        result = subprocess.run(
            args,
            env={"HOME": str(self.home), "PATH": "/usr/bin:/bin", "XDG_DATA_DIRS": str(self.home)},
            input='{"seq":1,"text":"=3*7"}\n{"seq":2,"text":"web foo"}\n',
            capture_output=True,
            text=True,
            timeout=8,
            check=True,
        )
        lines = list(map(json.loads, result.stdout.splitlines()))
        self.assertEqual([row["seq"] for row in lines], [1, 2])
        self.assertEqual(lines[0]["results"][0]["target"], "21")
        self.assertEqual(lines[1]["results"][0]["kind"], "url")


if __name__ == "__main__":
    unittest.main()
