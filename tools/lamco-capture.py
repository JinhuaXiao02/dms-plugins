"""Patch the verified, vendored Lamco 1.4.6 tree. Run only via the build script."""
import hashlib
import json
from pathlib import Path

portal = Path('vendor/xdg-desktop-portal-generic/src/wayland')
pipe = Path('vendor/lamco-pipewire/src')
server = Path('src/server')
modified = {}


def edit(path, before, after, count=1):
    text = modified.get(path, path.read_text())
    if text.count(before) != count:
        raise SystemExit(f"Unexpected Lamco source: {path}: {before[:60]}")
    modified[path] = text.replace(before, after)


# Only continuous, direct-channel captures in the Niri process are registered.
# The Wayland thread owns all proxies. The RDP threads only see generations.
module = portal / 'mod.rs'
gate = Path(__file__).with_name('capture_gate.rs').read_text()
edit(module, 'pub mod dispatch;', 'pub mod dispatch;\npub mod recovery {\n' + gate + '\n}\n')

ext = portal / 'ext_capture.rs'
edit(ext, 'pub struct ExtCaptureState {', '''pub struct ExtCaptureState {
    // Stable connector, cursor mode, last registry ID, generation, removed.
    pub(super) bindings: HashMap<u32, super::recovery::Binding>,''')
edit(ext, 'impl ExtCaptureState {', '''impl ExtCaptureState {
    pub(super) fn unplug(&mut self, global: u32) {
        for (&node, binding) in &mut self.bindings {
            if binding.global == global && !binding.removed {
                binding.removed = true;
                super::recovery::invalidate(node);
                tracing::warn!(node, global, "DMS capture: output removed, blocking stale frames and input");
            }
        }
    }
''')
edit(ext, 'pub fn on_session_stopped(&mut self, node_id: u32) {', '''pub fn on_session_stopped(&mut self, node_id: u32) {
        if let Some(binding) = self.bindings.get(&node_id) {
            if !binding.removed { super::recovery::invalidate(node_id); }
        }''')
edit(module, '                                self.state.ext_capture.start_capture(', '''                                if self.state.ext_capture.frame_tx.is_some()
                                    && std::env::var_os("NIRI_SOCKET").is_some()
                                    && let Some(name) = self.state.outputs.iter().find_map(|(_, info)| {
                                        let info = info.lock().ok()?;
                                        (info.global_name == output_global_name).then(|| info.name.clone()).flatten()
                                    }) {
                                    let generation = recovery::invalidate(node_id);
                                    tracing::info!(node_id, %name, generation, "DMS capture: tracking connector");
                                    self.state.ext_capture.bindings.insert(node_id,
                                        recovery::Binding { name, cursor: paint_cursors, global: output_global_name, generation, removed: false, parked: true });
                                    // Defer even the first capture until a display stream exists.
                                    continue;
                                }
                                self.state.ext_capture.start_capture(''')
edit(module, 'CaptureCommand::StopCapture { node_id } => {', '''CaptureCommand::StopCapture { node_id } => {
                    if self.state.ext_capture.bindings.remove(&node_id).is_some() {
                        recovery::forget(node_id);
                    }''')
edit(module, '            // Flush outgoing requests\n            match self.connection.flush()', '''            self.recover_outputs();
            // Flush outgoing requests
            match self.connection.flush()''')
edit(module, '    /// Check if the ext-image-copy-capture protocol is available.', '''    // A stopped session alone is not permission to resume. Rebind after a real
    // removal + reappearance of the same connector, or refresh a live session
    // on a new authenticated connection. Never substitute the laptop panel.
    fn recover_outputs(&mut self) {
        let ext = &mut self.state.ext_capture;
        if ext.bindings.is_empty() { return; }
        if !recovery::watching() {
            // Park only sessions that WE are releasing. If the compositor
            // stopped a live stream, a new client cannot undo that decision.
            let active: Vec<_> = ext.bindings.keys().copied()
                .filter(|node| ext.captures.contains_key(node)).collect();
            for node in active {
                ext.stop_capture(node);
                if let Some(b) = ext.bindings.get_mut(&node) { b.parked = true; }
                tracing::info!(node, "DMS capture: released idle stream");
            }
            return;
        }
        let pending: Vec<_> = ext.bindings.iter().filter_map(|(&node, b)| {
            let generation = recovery::generation(node);
            (b.parked || generation != b.generation).then(|| (node, b.clone(), generation))
        }).collect();
        for (node, mut b, generation) in pending {
            let live = ext.captures.contains_key(&node);
            let Some((output, id)) = self.state.outputs.iter().find_map(|(output, info)| {
                let info = info.lock().ok()?;
                (info.width > 0 && info.height > 0 &&
                    b.accepts(info.name.as_deref(), info.global_name, live))
                    .then(|| (output.clone(), info.global_name))
            }) else { continue; };
            ext.stop_capture(node);
            b.global = id;
            b.generation = generation;
            b.removed = false;
            b.parked = false;
            tracing::info!(node, name = %b.name, id, generation, "DMS capture: binding fresh stream");
            ext.start_capture(&self.queue_handle, output, id, node, b.cursor);
            ext.bindings.insert(node, b);
        }
    }

    /// Check if the ext-image-copy-capture protocol is available.''')
dispatch = portal / 'dispatch.rs'
edit(dispatch, '                    let (output, info) = state.outputs.remove(idx);', '''                    state.ext_capture.unplug(name);
                    let (output, info) = state.outputs.remove(idx);''')
for typ, check in [('session', '&cap.session == _proxy'), ('frame', 'cap.pending_frame.as_ref() == Some(_proxy)')]:
    marker = f'        match event {{\n            ext_image_copy_capture_{typ}_v1::Event::'
    edit(dispatch, marker, '''        if !state.ext_capture.captures.get(&node_id).is_some_and(|cap| ''' + check + ''') {
            return; // late event for an object from a retired generation
        }
''' + marker)

# Carry the generation through every queue, including the pre-EGFX cache.
raw = portal / 'screencopy.rs'
edit(raw, 'pub struct RawFrame {', 'pub struct RawFrame {\n    pub capture_generation: u64,')
edit(raw, 'let frame = RawFrame {', 'let frame = RawFrame {\n                    capture_generation: 0,')
edit(ext, 'let frame = super::screencopy::RawFrame {', '''let frame = super::screencopy::RawFrame {
                    capture_generation: self.bindings.get(&node_id).map_or(0, |b| b.generation),''')
edit(Path('src/session/strategies/portal_generic.rs'), 'let converted = lamco_pipewire::frame::RawFrameData {',
     'let converted = lamco_pipewire::frame::RawFrameData {\n                        capture_generation: raw.capture_generation,')
for name in ('RawFrameData', 'VideoFrame'):
    marker = f'pub struct {name} {{'
    edit(pipe/'frame.rs', marker, marker + '\n    pub capture_generation: u64,')
edit(pipe/'frame.rs', '            capture_time: SystemTime::now(),', '            capture_generation: 0,\n            capture_time: SystemTime::now(),', 2)
edit(pipe/'pw_thread.rs', 'let frame = VideoFrame {', 'let frame = VideoFrame { capture_generation: 0,', 4)
edit(pipe/'pw_thread.rs', 'let frame = VideoFrame { capture_generation: 0,\n                        frame_id:', 'let frame = VideoFrame { capture_generation: raw.capture_generation,\n                        frame_id:')

recover = 'xdg_desktop_portal_generic::wayland::recovery'
inp = server / 'input_handler.rs'
edit(inp, '        crate::login::gate().set_keyboard_layout(info.keyboard_layout);', f'''        {recover}::reconnect();
        crate::login::gate().set_keyboard_layout(info.keyboard_layout);''')
edit(inp, '                    Some(event) = input_rx.recv() => {', '''                    Some(event) = input_rx.recv() => {
                        if !xdg_desktop_portal_generic::wayland::recovery::input_ready() {
                            keyboard_batch.clear();
                            mouse_batch.clear();
                            touch_batch.clear();
                            continue;
                        }''')
edit(inp, 'if !session_handle_clone.is_session_valid() {',
     'if !session_handle_clone.is_session_valid() || !xdg_desktop_portal_generic::wayland::recovery::input_ready() {')
edit(server/'mod.rs', 'let can_unlock = config.server.unlock_on_sign_in', '''let can_unlock = std::env::var_os("NIRI_SOCKET").is_none()
            && config.server.unlock_on_sign_in''')
display = server / 'display_handler.rs'
edit(display, 'struct DisplayUpdatesStream {',
     f'struct DisplayUpdatesStream {{\n    _viewer: {recover}::Viewer,')
edit(display, '        Self { receiver }',
     f'        Self {{ receiver, _viewer: {recover}::viewer() }}')
edit(display, 'let mut cached_frame: Option<crate::pipewire::VideoFrame> = None;', '''use xdg_desktop_portal_generic::wayland::recovery;
        let current = |f: &VideoFrame| f.capture_generation == recovery::generation(f.monitor_index);
        let mut last_generation = 0;
        let mut cached_frame: Option<crate::pipewire::VideoFrame> = None;''')
edit(display, '            let mut frame = match frame {\n                Some(f) => {\n                    cached_is_login', '''            if cached_frame.as_ref().is_some_and(|f| !current(f)) {
                cached_frame = None;
                paced_frame_pending = false;
            }
            let mut frame = match frame.filter(current) {
                Some(f) => {
                    cached_is_login''')
edit(display, '            // The init replay must reach', '''            if !current(&frame) { continue; }
            let capture_node = frame.monitor_index;
            let capture_generation = frame.capture_generation;
            let fresh_capture = capture_generation != last_generation;
            if fresh_capture {
                last_generation = capture_generation;
                force_first_frame = true;
                no_h264.reset();
                if let Some(ref mut detector) = damage_detector_opt { detector.invalidate(); }
            }
            // The init replay must reach''')
edit(display, 'let should_process = replayed_init', 'let should_process = fresh_capture || replayed_init')
edit(display, 'egfx_frames_sent += 1;', 'egfx_frames_sent += 1; recovery::sent(capture_node, capture_generation);', 4)
edit(display, 'warn!("Graphics queue full - frame dropped (QoS policy)");', '''warn!("Graphics queue full - frame dropped (QoS policy)");
                    } else {
                        recovery::sent(capture_node, capture_generation);''')
edit(display, 'error!("Failed to send display update: {}", e);\n                        return;\n                    }', '''error!("Failed to send display update: {}", e);
                        return;
                    }
                    recovery::sent(capture_node, capture_generation);''')

manifests = {}
for path, text in modified.items():
    if path.parts[0] == "vendor":
        crate = Path(*path.parts[:2])
        file = str(path.relative_to(crate))
        manifest = crate/'.cargo-checksum.json'
        if manifest not in manifests:
            manifests[manifest] = json.loads(manifest.read_text())
        files = manifests[manifest]["files"]
        if files[file] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise SystemExit(f"Source checksum mismatch: {path}")
        files[file] = hashlib.sha256(text.encode()).hexdigest()
for path, text in modified.items():
    path.write_text(text)
for path, checks in manifests.items():
    path.write_text(json.dumps(checks))
