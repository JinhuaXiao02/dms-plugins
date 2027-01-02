"""Apply to the NiriFlow-patched Lamco 1.4.6 build directory, before cargo build."""
from pathlib import Path
import hashlib, json
modified = {}
def edit(path,before,after):
    s=modified.get(path,path.read_text())
    if s.count(before)!=1: raise SystemExit(f"unexpected {path}: {before}")
    modified[path]=s.replace(before,after)

iron=Path("vendor/ironrdp-server/src/server.rs")
gate=Path("vendor/xdg-desktop-portal-generic/src/wayland/mod.rs")
inp=Path("src/server/input_handler.rs")
disp=Path("src/server/display_handler.rs")
rec="xdg_desktop_portal_generic::wayland::recovery"
edit(iron,'pub struct ConnectionInfo {','''pub struct ConnectionInfo {
    /// RDP General capability set, for pointer presentation only.
    pub pointer_platform: rdp::capability_sets::MajorPlatformType,''')
edit(iron,'            keyboard_layout,\n            keyboard_type,\n            keyboard_subtype: 0,','''            pointer_platform: rdp::capability_sets::MajorPlatformType::UNSPECIFIED,
            keyboard_layout,
            keyboard_type,
            keyboard_subtype: 0,''')
edit(iron,'h.on_connection_info(&ConnectionInfo {','''h.on_connection_info(&ConnectionInfo {
                    pointer_platform: result.capabilities.iter().find_map(|cap| match cap {
                        CapabilitySet::General(g) => Some(g.major_platform_type),
                        _ => None,
                    }).unwrap_or(rdp::capability_sets::MajorPlatformType::UNSPECIFIED),''')

edit(gate,'    viewers: usize,','    viewers: usize,\n    paint: Option<bool>,')
edit(gate,'outputs: BTreeMap::new(), viewers: 0','outputs: BTreeMap::new(), viewers: 0, paint: None')
edit(gate,'''pub fn reconnect() {
    for gate in STATE.lock().unwrap().outputs.values_mut() {''','''#[cfg(test)]
pub fn reconnect() { client_connected(None); }

pub fn client_connected(paint: Option<bool>) {
    let mut state = STATE.lock().unwrap();
    state.paint = paint;
    for gate in state.outputs.values_mut() {''')
edit(gate,'pub fn generation(node: u32) -> u64 {','''pub fn client_paint() -> Option<bool> {
    STATE.lock().unwrap().paint
}

pub fn capture_plan(node: u32, default: bool) -> (u64, bool) {
    let state = STATE.lock().unwrap();
    let generation = state.outputs.get(&node).map_or(0, |g| g.generation);
    (generation, default && state.paint.unwrap_or(true))
}

pub fn generation(node: u32) -> u64 {''')
edit(gate,'''let generation = recovery::generation(node);
            (b.parked || generation != b.generation).then(|| (node, b.clone(), generation))''','''let (generation, paint) = recovery::capture_plan(node, b.cursor);
            (b.parked || generation != b.generation).then(|| (node, b.clone(), generation, paint))''')
edit(gate,'for (node, mut b, generation) in pending {','for (node, mut b, generation, paint) in pending {')
edit(gate,'ext.start_capture(&self.queue_handle, output, id, node, b.cursor);','ext.start_capture(&self.queue_handle, output, id, node, paint);')
edit(inp,rec+'::reconnect();','''// Opt-in direct Niri capture. The handshake is a visual hint only.
        use ironrdp_pdu::rdp::{capability_sets::MajorPlatformType as Os, client_info::PerformanceFlags as Flags};
        let paint = if std::env::var("NIRIFLOW_RDP_CURSOR").as_deref() == Ok("platform")
            && std::env::var_os("NIRI_SOCKET").is_some() {
            let platform = info.pointer_platform;
            let flags = info.performance_flags;
            // Some clients advertise the desktop OS of their RDP library.
            // Use the observed phone profile only as a compatibility hint.
            let phone_hint = info.device_scale_factor == Some(180)
                && info.desktop_scale_factor.is_some_and(|v| v >= 200)
                && flags.contains(Flags::DISABLE_CURSORSETTINGS)
                && !flags.contains(Flags::ENABLE_DESKTOP_COMPOSITION);
            let chosen = match platform {
                Os::ANDROID | Os::IOS => Some(true),
                _ if phone_hint => Some(true),
                Os::UNIX | Os::WINDOWS | Os::MACINTOSH | Os::OSX | Os::CHROMEOS => Some(false),
                _ if flags.contains(Flags::ENABLE_DESKTOP_COMPOSITION)
                    && info.device_scale_factor == Some(100) => Some(false),
                _ => None,
            };
            let mode = match chosen { Some(true) => "embedded", Some(false) => "client", None => "configured" };
            info!(?platform, mode, "NiriFlow pointer");
            chosen
        } else { None };
        '''+rec+'''::client_connected(paint);''')
edit(inp,'        self.session_handle.capture_cursor_mode()','''        use crate::session::strategy::CursorMode;
        match self.session_handle.capture_cursor_mode() {
            Some(CursorMode::Embedded) if '''+rec+'''::client_paint() == Some(false)
                => Some(CursorMode::Hidden),
            mode => mode,
        }''')
edit(disp,'''        self.cursor_strategy
            .lock()
            .await
            .reset_for_new_client(ctx.pointer_cache_size);''','''        {
            let mut strategy = self.cursor_strategy.lock().await;
            strategy.reset_for_new_client(ctx.pointer_cache_size);
            if self.config.cursor.mode == "painted" {
                use crate::cursor::CursorMode;
                let local = '''+rec+'''::client_paint() == Some(false);
                strategy.set_mode(if local { CursorMode::Metadata } else { CursorMode::Painted });
            }
        }''')
edit(disp,'''        if !matches!(self.config.cursor.mode.as_str(), "painted" | "hidden") {''','''        if self.config.cursor.mode == "painted" && '''+rec+'''::client_paint() == Some(false) {
            return;
        }
        if !matches!(self.config.cursor.mode.as_str(), "painted" | "hidden") {''')

# Runtime overrides only. Never rewrite the user's TOML, credentials, or display configuration.
anchor = "let mut config = config.with_overrides(args.listen.clone(), args.port);"
edit(Path("src/main.rs"), anchor, anchor + """
    if std::env::var("NIRIFLOW_RDP_CURSOR").as_deref() == Ok("platform")
        && std::env::var_os("NIRI_SOCKET").is_some() {
        config.video.cursor_mode = "embedded".into();
        config.cursor.mode = "painted".into();
    }""")

for p,s in modified.items():
    if p.parts[0]=='vendor':
        manifest=Path(*p.parts[:2])/'.cargo-checksum.json'
        checks=json.loads(manifest.read_text())
        name='/'.join(p.parts[2:])
        if checks["files"][name] != hashlib.sha256(p.read_bytes()).hexdigest():
            raise SystemExit(f"Source checksum mismatch: {p}")
        checks["files"][name]=hashlib.sha256(s.encode()).hexdigest()
        manifest.write_text(json.dumps(checks))
    p.write_text(s)
print("NiriFlow cursor patch applied")
