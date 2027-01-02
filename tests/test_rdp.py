"""Exercise the RDP control path without touching systemd or a live session."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "remoteDesktop"
spec = importlib.util.spec_from_file_location("rdp", PLUGIN / "rdp.py")
rdp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rdp)


class TestRdp(unittest.TestCase):
    def setUp(self):
        self.running = False
        self.enabled = True
        self.clients = 0
        self.client_id = "rdp-test"
        self.disconnect_mode = "close"
        self.requests = []
        self.socket = False
        self.calls = []
        self.changes = []
        mock = patch.object(rdp, "run", side_effect=self.fake)
        mock.start()
        self.addCleanup(mock.stop)

    def fake(self, cmd, *args, **kwargs):
        self.calls.append(cmd)
        if cmd == "systemctl":
            self.assertEqual(args[0], "--user")
            if args[1] == "show":
                return (f"Id={rdp.UNIT}\nLoadState=loaded\nMainPID=123\n"
                        f"ActiveState={'active' if self.running else 'inactive'}\n"
                        f"UnitFileState={'enabled' if self.enabled else 'disabled'}\n\n"
                        f"Id={rdp.SOCKET}\nActiveState={'active' if self.socket else 'inactive'}")
            self.assertEqual(args[2:], (rdp.UNIT,))
            self.changes.append(args[1])
            if args[1] in ("start", "stop"):
                self.running = args[1] == "start"
            else:
                self.enabled = args[1] == "enable"
            return ""
        if cmd == "busctl":
            self.assertIn("--auto-start=no", args)
            if self.clients is None:
                raise RuntimeError("no dbus")
            if args[-1] == "GetConnections":
                rows = [[self.client_id, "private-address", "private-user", 12]] * self.clients
                return json.dumps({"type": "a(ssst)", "data": [rows]})
            if "DisconnectClient" in args:
                self.assertEqual(args[-3:-1], ("ss", self.client_id))
                self.requests.append(self.client_id)
                if self.disconnect_mode == "refuse":
                    return "b false"
                if self.disconnect_mode == "close":
                    self.clients = 0
                elif self.disconnect_mode == "replace":
                    self.client_id = "rdp-new"
                return "b true"
            return f'u {self.clients}\ns "[::]:3398"'
        if cmd == "ss":
            return 'LISTEN 0 128 *:1234 *:* users:(("other",pid=1234,fd=4))\nLISTEN 0 128 *:3398 *:* users:(("lamco",pid=123,fd=5))'
        if cmd == "ip":
            return json.dumps([{"ifname": name, "addr_info": [{"local": ip, "scope": "global"}]}
                               for name, ip in (("eth0", "192.0.2.1"), ("tailscale0", "192.0.2.2"))])
        self.fail(cmd)

    def test_status_does_not_start_server(self):
        self.assertFalse(rdp.dispatch("status")["running"])
        self.assertEqual(self.calls, ["systemctl"])
        self.assertFalse(self.changes)

    def test_runtime_and_login_are_independent(self):
        active = rdp.dispatch("start")
        self.assertTrue(active["listening"])
        self.assertEqual(active["endpoints"][0]["value"], "192.0.2.2:3398")
        self.assertFalse(rdp.dispatch("disable")["autostart"])
        self.assertTrue(self.running)
        self.assertFalse(rdp.dispatch("stop")["running"])
        self.assertTrue(rdp.dispatch("enable")["autostart"])
        self.assertFalse(self.running)
        self.assertEqual(self.changes, ["start", "disable", "stop", "enable"])

    def test_disconnect_requires_confirmation(self):
        self.running = True
        for self.clients in (1, None):
            self.assertTrue(rdp.dispatch("stop")["confirm"])
            self.assertFalse(self.changes)
        self.assertFalse(rdp.dispatch("confirm-stop")["running"])

    def test_socket_and_invalid_actions(self):
        self.socket = True
        for action in ("stop", "confirm-stop", "restart"):
            with self.assertRaises(ValueError):
                rdp.dispatch(action)
        self.assertFalse(self.changes)

    def test_loopback_does_not_offer_external_ips(self):
        self.assertEqual(rdp.addresses("127.0.0.1", "3389"),
                         [{"label": rdp.tr("Local only", "仅本机"), "value": "127.0.0.1:3389"}])
        self.assertFalse(self.calls)

    @patch.object(rdp.time, "sleep")
    def test_disconnect_one_preserves_listener_and_login(self, _sleep):
        self.running, self.clients = True, 1
        before = rdp.status()
        self.assertEqual(before["connection"], self.client_id)
        self.assertNotIn("private-", json.dumps(before))
        after = rdp.dispatch("disconnect", before["connection"])
        self.assertEqual(after["clients"], 0)
        self.assertTrue(after["running"] and after["listening"] and after["autostart"])
        self.assertEqual(self.changes, [])
        self.assertEqual(self.requests, ["rdp-test"])

    def test_skip_ambiguous_missing_or_replaced_client(self):
        self.running = True
        for self.clients, target in [(1, None), (0, "rdp-test"), (1, "old"), (2, "rdp-test")]:
            self.assertIn("error", rdp.dispatch("disconnect", target))
        self.assertEqual(self.changes, [])
        self.assertEqual(self.requests, [])

    @patch.object(rdp.time, "sleep")
    def test_never_disconnect_replacement(self, _sleep):
        self.running, self.clients = True, 1
        self.disconnect_mode = "replace"
        response = rdp.dispatch("disconnect", self.client_id)
        self.assertIn("warning", response)
        self.assertEqual(response["connection"], "rdp-new")
        self.assertEqual(self.requests, ["rdp-test"])
        self.assertEqual(self.changes, [])

    @patch.object(rdp.time, "sleep")
    def test_disconnect_error_never_stops_service(self, _sleep):
        self.running, self.clients = True, 1
        self.disconnect_mode = "refuse"
        self.assertIn("error", rdp.dispatch("disconnect", self.client_id))
        self.disconnect_mode = "timeout"
        with patch.object(rdp.time, "monotonic", side_effect=[0, 1, 36]):
            result = rdp.dispatch("disconnect", self.client_id)
        self.assertIn("warning", result)
        self.assertNotIn("error", result)
        self.assertEqual(self.requests, [self.client_id, self.client_id])
        self.assertEqual(self.changes, [])
        self.assertTrue(self.running)

    def test_slow_disconnect_is_not_a_failure(self):
        for duration in (5.0, 5.9, 25.1):
            with self.subTest(duration=duration):
                self.running, self.clients = True, 1
                self.disconnect_mode = "slow"
                self.requests.clear()
                elapsed = 0.0

                def sleep(delay):
                    nonlocal elapsed
                    elapsed += delay
                    if elapsed >= duration:
                        self.clients = 0

                with patch.object(rdp.time, "sleep", side_effect=sleep), \
                        patch.object(rdp.time, "monotonic", side_effect=lambda: elapsed):
                    result = rdp.dispatch("disconnect", self.client_id)
                self.assertEqual(self.requests, [self.client_id])
                self.assertEqual(result["clients"], 0)
                self.assertNotIn("error", result)
                self.assertNotIn("warning", result)
                self.assertTrue(result["running"] and result["listening"])
                self.assertLess(elapsed, duration + 1.01)

    def test_bar_and_control_center(self):
        manifest = json.loads((PLUGIN / "plugin.json").read_text())
        self.assertEqual(set(manifest["capabilities"]), {"control-center", "dankbar-widget"})


if __name__ == "__main__":
    unittest.main()
