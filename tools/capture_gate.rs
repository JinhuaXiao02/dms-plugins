// Included in the embedded Wayland backend. No Wayland objects cross threads.
// The display pipeline may open input only for its current stream generation.
use std::collections::BTreeMap;
use std::sync::Mutex;

#[derive(Default)]
struct Gate {
    generation: u64,
    sent: bool,
}

struct State {
    outputs: BTreeMap<u32, Gate>,
    viewers: usize,
}

static STATE: Mutex<State> = Mutex::new(State { outputs: BTreeMap::new(), viewers: 0 });

// Bind capture to the lifetime of the actual RDP display stream. Authentication
// probes never get a stream. Drop runs for normal closure and transport errors.
pub struct Viewer(());

pub fn viewer() -> Viewer {
    STATE.lock().unwrap().viewers += 1;
    Viewer(())
}

pub fn watching() -> bool {
    STATE.lock().unwrap().viewers != 0
}

impl Drop for Viewer {
    fn drop(&mut self) {
        let mut state = STATE.lock().unwrap();
        state.viewers -= 1;
        if state.viewers == 0 {
            for gate in state.outputs.values_mut() {
                gate.sent = false;
                gate.generation += 1;
            }
        }
    }
}

pub fn invalidate(node: u32) -> u64 {
    let mut gates = STATE.lock().unwrap();
    let gate = gates.outputs.entry(node).or_default();
    gate.sent = false;
    gate.generation += 1;
    gate.generation
}

pub fn forget(node: u32) {
    STATE.lock().unwrap().outputs.remove(&node);
}

pub fn reconnect() {
    for gate in STATE.lock().unwrap().outputs.values_mut() {
        gate.sent = false;
        gate.generation += 1;
    }
}

pub fn generation(node: u32) -> u64 {
    STATE.lock().unwrap().outputs.get(&node).map_or(0, |g| g.generation)
}

pub fn input_ready() -> bool {
    STATE.lock().unwrap().outputs.values().all(|g| g.sent)
}

pub fn sent(node: u32, generation: u64) {
    if let Some(g) = STATE.lock().unwrap().outputs.get_mut(&node)
        && generation == g.generation && !g.sent {
        #[cfg(not(test))]
        tracing::info!(node, generation, "DMS capture: fresh frame sent");
        g.sent = true;
    }
}

#[derive(Clone)]
pub struct Binding {
    pub name: String,
    pub cursor: bool,
    pub global: u32,
    pub generation: u64,
    pub removed: bool,
    pub parked: bool,
}

impl Binding {
    pub fn accepts(&self, name: Option<&str>, id: u32, live: bool) -> bool {
        name == Some(self.name.as_str()) && if self.removed {
            id != self.global
        } else {
            (live || self.parked) && id == self.global
        }
    }
}

#[test]
fn stale_completion_cannot_open_input() {
    assert!(input_ready());
    assert!(!watching());
    let client = viewer();
    let first = invalidate(11);
    assert!(!input_ready());
    sent(11, first);
    assert!(input_ready());
    let returned = invalidate(11);
    sent(11, first);
    assert!(!input_ready());
    reconnect();
    sent(11, returned);
    assert!(!input_ready());
    sent(11, generation(11));
    assert!(input_ready());
    invalidate(12);
    assert!(!input_ready());
    forget(12);
    let replacement = viewer();
    drop(client);
    assert!(watching());
    assert!(input_ready());
    let previous = generation(11);
    drop(replacement);
    assert!(!watching());
    sent(11, previous);
    assert!(!input_ready());
    let fresh = viewer();
    reconnect();
    assert!(!input_ready());
    sent(11, generation(11));
    assert!(input_ready());
    drop(fresh);
    forget(11);
    assert!(input_ready());
}

#[test]
fn reconnect_only_to_authorized_output() {
    let mut b = Binding {
        name: "HDMI-A-2".into(), cursor: false, global: 54, generation: 1, removed: false, parked: false,
    };
    assert!(b.accepts(Some("HDMI-A-2"), 54, true));
    assert!(!b.accepts(Some("HDMI-A-2"), 54, false));
    b.parked = true;
    assert!(b.accepts(Some("HDMI-A-2"), 54, false));
    assert!(!b.accepts(Some("eDP-1"), 54, false));
    b.removed = true;
    assert!(!b.accepts(Some("HDMI-A-2"), 54, false));
    assert!(!b.accepts(Some("eDP-1"), 56, true));
    assert!(!b.accepts(None, 56, true));
    assert!(b.accepts(Some("HDMI-A-2"), 57, false));
}
