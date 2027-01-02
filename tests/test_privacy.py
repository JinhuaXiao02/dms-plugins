"""The service must not unlock or reveal a desktop while waiting for DMS."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"remoteDesktop"))
import privacy as p


class Privacy(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path=Path(tmp.name)
        for name,val in dict(ROOT=path, RUNTIME=path, LEASE=path/"lease", STATE=path/"state", ACTIVE=path/"active",
                             REQUEST=path/"request", DISABLED=path/"disabled").items():
            self.enterContext(patch.object(p,name,val))
        self.enterContext(patch.dict(os.environ,NIRI_SOCKET="test"))
        self.enterContext(patch.object(p,"compositor",return_value=42))
        self.enterContext(patch.object(p,"can_mask",return_value=True))
        for sig in (p.signal.SIGTERM,p.signal.SIGINT):
            self.addCleanup(p.signal.signal,sig,p.signal.getsignal(sig))

    def test_default_on_privacy_per_login(self):
        self.assertFalse(p.DISABLED.exists())
        p.set_mode("watch")
        with patch.dict(os.environ,NIRI_SOCKET="new"):
            self.assertEqual(p.requested(),"off")

    def test_session_identity_and_expiry(self):
        with patch.object(p.time, "monotonic_ns", return_value=1):
            p.publish((101, 7, True))
            self.assertTrue(p.heartbeat_live())
            self.assertEqual(p.LEASE.stat().st_mode & 0o777, 0o600)
            with patch.object(p, "compositor", return_value=43):
                self.assertFalse(p.heartbeat_live())
        with patch.object(p.time, "monotonic_ns", return_value=1_500_000_001):
            self.assertFalse(p.heartbeat_live())
        p.publish()
        self.assertFalse(p.LEASE.exists())

    def test_explicit_wake_does_not_leave_permission(self):
        with patch.object(p, "local_control", return_value=True), patch.object(p, "run", side_effect=OSError):
            with self.assertRaises(OSError):
                p.load(p.SESSION)
        self.assertFalse(p.LEASE.exists())

    def test_idle_probe_restart_and_short_session(self):
        self.assertFalse(p.ended(None,(8,1,False)))
        self.assertFalse(p.ended((5,0,False),(5,0,False)))
        self.assertFalse(p.ended((5,2,False),(8,0,False)))
        self.assertTrue(p.ended((5,1,False),(5,3,False)))
        self.assertTrue(p.ended((5,3,True),(0,0,False)))
        self.assertTrue(p.ended((5,3,True),(5,5,True)))
        self.assertFalse(p.ended((5,3,True),(5,3,True)))

    def test_lock_requires_compositor_ack(self):
        for flags, ok in [({"shouldLock":True,"loginctlLocked":True},False),
                          ({"sessionLockLocked":True},False),
                          ({"sessionLockLocked":True,"sessionLockSecure":True,"releasing":True},False),
                          ({"sessionLockLocked":True,"sessionLockSecure":True},True)]:
            with patch.object(p,"run",return_value=json.dumps(flags)):
                self.assertEqual(p.secure(),ok)

    def test_watched_file_requires_ack(self):
        p.ACTIVE.touch()
        with patch.object(p,"run"),patch.object(p.time,"sleep"),patch.object(p,"journal") as log:
            log.return_value=f'loaded config from "{p.ACTIVE}"'
            p.load(p.MASK)
            self.assertEqual(p.ACTIVE.read_text(),'include "privacy.kdl"\n')
            log.return_value=""
            with self.assertRaises(RuntimeError):
                p.load(p.SESSION)

    def simulate(self, mode, samples, replies=(True,)):
        idle=(42,1,False)
        now=[0]
        events=[]
        it=iter(samples)
        acks=iter(replies)
        def query():
            try:
                return next(it)
            except StopIteration:
                p.signal.raise_signal(p.signal.SIGTERM)
                return idle
        def tick(n):
            now[0]+=3
        def locker():
            events.append("lock")
            return next(acks)
        with patch.object(p,"Connections") as bus,patch.object(p,"secure",return_value=False), \
                patch.object(p,"load",side_effect=lambda path:events.append(path.name)), \
                patch.object(p,"lock",side_effect=locker),patch.object(p.time,"sleep",side_effect=tick), \
                patch.object(p.time,"monotonic",side_effect=lambda:now[0]):
            bus.return_value.query.side_effect=query
            p.set_mode(mode)
            p.worker()
        return events

    def test_default_protects_lock_transition(self):
        self.assertEqual(self.simulate("off",[(42,1,True),(42,1,False)]),["privacy.kdl","lock","session.kdl"])

    def test_mask_held_until_confirmed(self):
        self.assertEqual(self.simulate("watch",[(42,1,True)]+[(42,1,False)]*5,[False,True]),
                         ["privacy.kdl","lock","lock","session.kdl"])

    def test_preview_does_not_lock(self):
        self.assertEqual(self.simulate("preview",[(42,1,False)]*6),["privacy.kdl","session.kdl"])

    def test_disable_persists(self):
        with patch.object(p,"run"):
            p.control("lock-off")
        self.assertTrue(p.DISABLED.exists())
        self.assertEqual(self.simulate("watch",[(42,1,True),(42,1,False)]),["privacy.kdl","session.kdl"])
        with patch.object(p,"run"):
            p.control("lock-on")
        self.assertFalse(p.DISABLED.exists())

    def test_reconnect_during_lock(self):
        self.assertEqual(self.simulate("watch",[(42,1,True),(42,1,False),(42,3,True)]+[(42,3,False)]*3,
                                       [True,True]),["privacy.kdl","lock","lock","session.kdl"])

    def test_hotkey_preview_only(self):
        with patch.object(p,"requested",return_value="preview"),patch.object(p,"Connections") as bus, \
                patch.object(p,"run") as run,patch.object(p,"set_mode") as mode:
            p.control("emergency")
            mode.assert_called_once_with("off")
            run.assert_not_called()
            bus.assert_not_called()

    def test_hotkey_when_idle_is_inert(self):
        for connected in ((42, 2, False),(0, 0, False)):
            with patch.object(p,"requested",return_value="watch"),patch.object(p,"Connections") as bus, \
                    patch.object(p,"run") as run,patch.object(p,"set_mode") as mode:
                bus.return_value.query.return_value=connected
                p.control("emergency")
                run.assert_not_called()
                mode.assert_not_called()

    def test_hotkey_single_session_and_replacement(self):
        import rdp
        current=(42, 1, True)
        for enabled in ("off", "watch"):
            for ids, second, expected in ((["a"], current, 1), ([], current, 0),
                    (["a","b"], current, 0), (["b"], (42, 3, True), 0),
                    (["a"], (88, 1, True), 0)):
                with patch.object(p,"requested",return_value=enabled),patch.object(p,"Connections") as bus, \
                        patch.object(p,"run") as run,patch.object(p,"set_mode") as mode, \
                        patch.object(rdp,"connections",return_value=ids),patch.object(rdp,"disconnect",return_value={}) as end:
                    bus.return_value.query.side_effect=[current,second]
                    p.control("emergency")
                    self.assertEqual(end.call_count,expected)
                    if expected:
                        end.assert_called_with("a")
                    run.assert_not_called()
                    mode.assert_not_called()

    def test_hotkey_error_never_stops_listener(self):
        import rdp
        with patch.object(p,"requested",return_value="watch"),patch.object(p,"Connections") as bus, \
                patch.object(p,"run") as run,patch.object(p,"set_mode") as mode, \
                patch.object(rdp,"connections",return_value=["a"]),patch.object(rdp,"disconnect",return_value={"error":"failed"}):
            bus.return_value.query.return_value=(42,1,True)
            with self.assertRaises(RuntimeError):
                p.control("emergency")
            run.assert_not_called()
            mode.assert_not_called()

    def test_epoch_persists_only_in_this_session(self):
        p.checkpoint((17, 3, True), True, False)
        self.assertEqual(p.resume(), ((17, 3, True), True, False))
        with patch.dict(os.environ, NIRI_SOCKET="different-session"):
            self.assertEqual(p.resume(), (None, False, False))
        (p.RUNTIME / "checkpoint.json").write_text("{")
        self.assertEqual(p.resume(), (None, False, False))

    def test_crash_missed_end(self):
        p.checkpoint((42, 1, True), False, False)
        self.assertEqual(self.simulate("off", [(42, 1, False)] * 4),
                         ["privacy.kdl", "lock", "session.kdl"])
        self.assertEqual(p.resume(), ((42, 1, False), False, False))
        self.assertEqual(self.simulate("off", [(42, 1, False)] * 2), [])

    def test_pending_resume_precedes_unmask(self):
        p.checkpoint((42, 1, False), True, False)
        p.ACTIVE.write_text('include "privacy.kdl"')
        self.assertEqual(self.simulate("off", [(42, 1, False)] * 4, [False, True]),
                         ["lock", "lock", "session.kdl"])

    def test_preview_does_not_write_watch(self):
        observed = self.simulate("preview", [(42,1,True)] * 3 + [(42,1,False)] * 4)
        self.assertEqual(observed, ["privacy.kdl","lock","session.kdl"])
        self.assertEqual(p.requested(), "off")
        self.assertFalse(p.resume()[2])

    def test_cleanup_preserves_manual_service_state(self):
        with patch.object(p,"Connections") as bus, patch.object(p,"run") as run, \
                patch.object(p,"disconnect_failed_session") as end, patch.object(p,"lock") as lock:
            bus.return_value.query.return_value=(0,0,False)
            p.cleanup(True)
            run.assert_not_called()
            end.assert_not_called()
            lock.assert_not_called()

    def test_crash_with_lock_failure_never_exposes_display(self):
        current=(42,1,True)
        p.checkpoint(current,False,False)
        with patch.object(p,"Connections") as bus, patch.object(p,"run") as run, \
                patch.object(p,"disconnect_failed_session") as end, patch.object(p,"lock",return_value=False), \
                patch.object(p,"load") as load:
            bus.return_value.query.return_value=current
            p.cleanup(True)
            end.assert_called_once_with(current)
            load.assert_called_once_with(p.MASK)
            self.assertTrue(p.status()["masked"])
            self.assertTrue(p.resume()[1])
            run.assert_not_called()

    def test_clean_restart_keeps_mask_and_connection(self):
        p.ACTIVE.write_text('include "privacy.kdl"')
        with patch.object(p,"Connections") as bus,patch.object(p,"load") as load, \
                patch.object(p,"disconnect_failed_session") as end:
            bus.return_value.query.return_value=(42,1,True)
            p.cleanup(False)
            load.assert_not_called()
            end.assert_not_called()
            self.assertTrue(p.status()["masked"])

    def test_cleanup_does_not_target_new_session(self):
        import rdp
        with patch.object(p,"Connections") as bus,patch.object(rdp,"connections",return_value=["B"]), \
                patch.object(rdp,"request_disconnect") as end:
            bus.return_value.query.return_value=(42,3,True)
            p.disconnect_failed_session((42,1,True))
            end.assert_not_called()

    def test_official_niri_keeps_lock_without_shader(self):
        with patch.object(p,"can_mask",return_value=False):
            self.assertTrue(p.status()["managed"])
            self.assertFalse(p.status()["ready"])
            with self.assertRaises(ValueError):
                p.control("privacy-on")
            self.assertEqual(self.simulate("watch",[(42,1,True),(42,1,False)]),["lock"])


if __name__ == "__main__":
    unittest.main()
