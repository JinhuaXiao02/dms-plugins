"""Apply after the verified Lamco 1.4.6 NiriFlow capture and pointer patches."""
from pathlib import Path
login = Path("src/login/mod.rs")
manager = Path("src/dbus/manager.rs")
def insert(file, anchor, value):
    src = file.read_text()
    if src.count(anchor) != 1:
        raise SystemExit(f"Unexpected Lamco code: {anchor}")
    file.write_text(src.replace(anchor, anchor + value))

insert(login, '    connection: AtomicU64,', '''
    identified_for: AtomicU64,
    last_desktop: AtomicU64,''')
insert(login, '            connection: AtomicU64::new(0),', '''
            identified_for: AtomicU64::new(0),
            last_desktop: AtomicU64::new(0),''')
insert(login, '    pub fn connection_identified(&self, auto_reconnect: bool) {', '''
        self.identified_for.store(self.connection.load(Ordering::SeqCst), Ordering::SeqCst);
        self.note_desktop();''')
insert(login, '    fn refresh_open(&self) {', '''
        self.note_desktop();''')
insert(login, '    pub fn is_open(&self) -> bool {\n        *self.open.borrow()\n    }', '''

    // Transport acceptance alone does not grant desktop access. Remember
    // the most recent activated, admitted session even after it goes away.
    fn note_desktop(&self) {
        let id = self.connection.load(Ordering::SeqCst);
        if id != 0 && self.identified_for.load(Ordering::SeqCst) == id
            && self.is_admitted() && self.desktop_ready() {
            self.last_desktop.fetch_max(id, Ordering::SeqCst);
        }
    }

    pub(crate) fn desktop_epoch(&self) -> (u64, bool) {
        let last = self.last_desktop.load(Ordering::SeqCst);
        (last, last != 0 && self.connection.load(Ordering::SeqCst) == last)
    }''')
insert(manager, '    async fn active_connections(&self) -> u32 {\n        self.state.read().await.active_connections\n    }', '''

    /// Non-identifying session counter and whether its connection remains.
    #[zbus(name = "NiriFlowDesktop")]
    async fn niri_flow_desktop(&self) -> (u64, bool) {
        crate::login::gate().desktop_epoch()
    }''')
