"""Exercise local search with temporary roots only. Never open a browser or real app."""

import datetime as dt
import io
import os
import json
from pathlib import Path
import shutil
import socket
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
import appearance
import dms_bridge
import emojis


class EmojiTests(unittest.TestCase):
    def setUp(self):
        rows = [
            ([0x1f496], "sparkling heart", "闪亮的心", [], ["心"], 0),
            ([0x2764, 0xfe0f], "red heart", "红心", [], ["心"], 0),
            ([0x1f602], "face with tears of joy", "笑哭了", ["joy"], ["开心"], 0),
            ([0x1f44d, 0x1f3fb], "thumbs up", "拇指向上", ["approve"], ["同意"], 1),
            ([0x1f469, 0x1f3fb, 0x200d, 0x1f4bb], "woman technologist", "女程序员", [], ["开发"], 1),
            ([0x270c, 0], "victory hand", "胜利手势", [], ["胜利"], 1),
            ([0x1F1E8, 0x1F1F3], "flag: China", "旗: 中国", [], ["中国"], 9),
        ]
        self.items = {item.char: item for item in map(emojis.record, rows)}

    def test_aliases_localized_names_and_sequences(self):
        for query, result in [("爱心", "❤️"), ("笑哭", "😂"), ("点赞", "👍"), ("同意", "👍"),
                              ("Woman 开发", "👩‍💻"), ("胜利", "✌️"), ("中国", "🇨🇳")]:
            self.assertEqual(emojis.matches(self.items, query)[0], result)
        self.assertFalse(emojis.matches(self.items, "not a real keyword"))
        self.assertIsNone(emojis.record(([13], "invalid", [], 0)))

    def test_recents_and_favorites_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state/emoji.json"
            state = emojis.History(self.items, path)
            state.update("star", "👩‍💻")
            for key in ("👍", "😂", "👍"):
                state.update("use", key)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            state = emojis.History(self.items, path)
            self.assertEqual(state.recent, ["👍", "😂"])
            state.update("clear")
            self.assertEqual(emojis.History(self.items, path).favorites, ["👩‍💻"])
            self.assertFalse(emojis.History(self.items, path).recent)
            state.update("star", "👩‍💻")
            self.assertFalse(emojis.History(self.items, path).favorites)
            path.write_text('{"favorites":["bad", 2, "👍", "👍"], "recent":"bad"}')
            self.assertEqual(emojis.History(self.items, path).favorites, ["👍"])
            path.write_text('invalid')
            self.assertEqual(emojis.History(self.items, path).recent, [])

    def test_input_requires_original_window(self):
        with patch.object(emojis, "focused", return_value=(10, 300)), patch.object(emojis.subprocess, "run") as run:
            for old in (None, (10, 400), (9, 300)):
                self.assertFalse(emojis.type_into(old, "😂"))
            run.assert_not_called()
            self.assertTrue(emojis.type_into((10, 300), "👩‍💻"))
            self.assertEqual(run.call_args.args[0], ["wtype", "--", "👩‍💻"])
            run.side_effect = FileNotFoundError
            self.assertFalse(emojis.type_into((10, 300), "🇨🇳"))


class Search(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.home = Path(td.name)
        self.root = self.home / "资料 文件"
        self.root.mkdir()
        env = patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home))
        env.start()
        self.addCleanup(env.stop)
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

    def test_window_size_upgrade_and_persistence(self):
        docs.CONF.parent.mkdir()
        docs.CONF.write_text(json.dumps({
            "launcher": {"iconSize": 0, "files": 10},
            "folders": {str(self.root): "names"},
        }))
        before = docs.config()
        self.assertEqual((before["launcher"]["width"], before["launcher"]["rows"]), (560, 5))
        docs.CACHE.mkdir()
        docs.DB.write_bytes(b"existing index")
        docs.change("option", "width", "512")
        docs.change("option", "rows", "3")
        before["launcher"].update(width=512, rows=3)
        self.assertEqual(docs.config(), before)
        self.assertEqual(docs.DB.read_bytes(), b"existing index")
        for key, value in [("width", 399), ("width", 1001), ("width", "640px"),
                           ("rows", 0), ("rows", 11), ("rows", "3.5")]:
            with self.assertRaises(ValueError):
                docs.change("option", key, value)
        self.assertEqual(docs.config(), before)

    def test_window_size_respects_monitor(self):
        for width in (400, 460, 560, 710, 1000):
            prefs = {"width": docs.option("width", str(width))}
            self.assertEqual(appearance.panel_size(prefs, 1920, 1080)[0], width)
            actual, top, available = appearance.panel_size(prefs, 524, 460)
            self.assertEqual(actual, min(width, 488))
            self.assertLess(top + available, 460)
        self.assertEqual(docs.option("rows", "1"), 1)
        self.assertEqual(docs.option("rows", "10"), 10)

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
        self.assertIn(search.tr(" · offline cache"), search.query("美元兑人民币", [])[0]["comment"])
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

    def test_dsearch_scoped_live_and_duplicate_hits(self):
        chosen = self.root / "Test.txt"
        outside = self.home / "Test-other.txt"
        hidden = self.root / ".Test"
        denied = self.root / "denied/Test.txt"
        denied.parent.mkdir()
        for path in (chosen, outside, hidden, denied):
            path.write_text("fixture")
        link = self.root / "Test-link"
        link.symlink_to(outside)
        docs.change("add", str(self.root), "names")
        docs.change("hidden", "off")
        docs.change("add", str(denied.parent), "exclude")
        reply = {
            "hits": [
                {"id": str(p)}
                for p in (chosen, outside, hidden, denied, link, chosen, self.root / "Test-missing")
            ]
        }
        with (
            patch.object(dms_bridge, "request", return_value=reply) as call,
            patch.object(docs, "live", side_effect=AssertionError("walk")),
        ):
            self.assertEqual([r["name"] for r in search.query("f Test", [])], ["Test.txt"])
            self.assertEqual(call.call_args.args[0:2], ("dsearch", "search"))
            payload = call.call_args.args[2]
            self.assertNotIn("content_type", payload)
            self.assertEqual((payload["field"], payload["folder"]), ("filename", str(self.root)))
            docs.index()
            self.assertEqual(len(search.query("f Test", [])), 1)
        with patch.object(dms_bridge, "request", side_effect=AssertionError("body sent to service")):
            self.assertFalse(search.query("doc fixture", [])[0].get("snippet"))
            self.assertEqual(len(search.query(str(self.root) + "/Test", [])), 1)
        with patch.object(dms_bridge, "request", return_value=None):
            self.assertEqual(search.query("f Test", [])[0]["name"], "Test.txt")

    def test_dms_settings_and_no_command_dispatch(self):
        data = [
            {"action": "settings_nav:3:wallpaper", "name": "壁纸", "comment": "外观"},
            {"action": "command:bad", "name": "bad"},
        ]
        with patch.object(dms_bridge, "shell", return_value=json.dumps(data)):
            for rows in [palette.results("? 壁纸", []), palette.results("壁纸", [], "settings")]:
                self.assertEqual([r["target"] for r in rows], ["settings_nav:3:wallpaper"])
        with patch.object(dms_bridge, "shell", return_value=None):
            self.assertEqual(palette.results("? 壁纸", [])[0]["kind"], "settings_search")

    def test_clipboard_is_explicit_and_not_saved(self):
        reply = {"entries": [{"id": 5, "preview": "private fixture", "isImage": False}]}
        with (
            patch.object(dms_bridge, "request", return_value=reply) as call,
            patch.object(search, "windows", return_value=[]),
        ):
            palette.results("mock", [])
            call.assert_not_called()
            with patch.object(
                search, "query", side_effect=AssertionError("clipboard sent to other providers")
            ):
                for rows in (palette.results("cb mock", []), palette.results("mock", [], "clip")):
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]["target"], 5)
                    self.assertEqual(rows[0]["name"], "private fixture")
                    palette.record(rows[0])
                self.assertFalse((docs.CACHE / "usage.json").exists())
                call.return_value = {"success": True}
                dms_bridge.copy_clip(5)
                self.assertEqual(call.call_args.args[2], {"id": 5})
                call.return_value = None
                self.assertEqual(palette.results("mock", [], "clip")[0]["kind"], "clipboard")
                with self.assertRaises(ValueError):
                    dms_bridge.copy_clip(5)

    def test_optional_pinyin_uses_local_desktop_entries_only(self):
        apps = [("test-app", "计算器", "计算器", ())]
        with patch.object(dms_bridge, "pinyin", return_value={"test-app": 97, "unknown": 98}):
            self.assertEqual([r["target"] for r in palette.results("jisq", apps, "app")], ["test-app"])
            self.assertEqual(search.query("app jisq", apps), [])

    def test_theme_and_legacy_settings(self):
        docs.CONF.parent.mkdir()
        custom = "https://example.invalid/my?q={query}"
        docs.CONF.write_text(
            json.dumps(
                {
                    "engines": {"gpt": custom},
                    "launcher": {"selection": "#246bce", "foreground": "#ffffff"},
                }
            )
        )
        cfg = docs.config()
        self.assertEqual(cfg["engines"]["gpt"], custom)
        self.assertNotIn("web", cfg["engines"])
        self.assertIn("cl", cfg["engines"])
        self.assertEqual(cfg["launcher"]["selection"], "auto")
        docs.change("unengine", "cl")
        self.assertNotIn("cl", docs.config()["engines"])
        docs.change("option", "selection", "#223344")
        with patch.object(
            dms_bridge,
            "shell",
            return_value='{"mode":"light","primary":"#123456","on_surface":"invalid"}',
        ):
            colors = appearance.colors(docs.config()["launcher"])
            self.assertFalse(colors["dark"])
            self.assertEqual((colors["accent"], colors["selected"]), ("#123456", "#223344"))
            self.assertNotIn("invalid", appearance.stylesheet(colors))

    def test_web_scope_and_ai_url(self):
        with patch("subprocess.Popen", side_effect=AssertionError("opened external program")):
            self.assertEqual(palette.results("abc & def", [], "web")[0]["engine"], "web")
            self.assertEqual(
                palette.results("gpt a & b", [])[0]["target"], "https://chatgpt.com/?q=a+%26+b"
            )
            self.assertEqual(palette.results("cl abc", [])[0]["target"], "https://claude.ai/new?q=abc")
            self.assertTrue(all(row["kind"] == "prefix" for row in palette.results("", [], "web")))
            self.assertEqual(palette.results("emoji", [])[0]["kind"], "emoji")
            self.assertFalse(palette.results("gpt abc", [], "app"))

    def test_clipboard_session_isolation(self):
        sock = self.home / f"dms-{os.getpid()}.sock"
        with (
            socket.socket(socket.AF_UNIX) as server,
            patch.dict(os.environ, WAYLAND_DISPLAY="wayland-test"),
        ):
            server.bind(str(sock))
            self.assertIsNone(dms_bridge._endpoint("dms"))
            sock.with_suffix(".session").write_text("wayland-other")
            self.assertIsNone(dms_bridge._endpoint("dms"))
            sock.with_suffix(".session").write_text("wayland-test")
            self.assertEqual(dms_bridge._endpoint("dms"), sock)

    def test_no_index_or_clipboard_service(self):
        with patch("subprocess.Popen", side_effect=AssertionError("unexpected launch")):
            self.assertIsNone(dms_bridge.clipboard("fixture"))
            self.assertEqual(list(dms_bridge.filenames({}, "foo", "all", 8, "loose")), [])
            self.assertFalse((self.home / ".cache/dsearch").exists())
            self.assertEqual(search.query("=2+3", [])[0]["target"], "5")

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
