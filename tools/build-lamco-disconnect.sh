#!/usr/bin/env bash
# Optional local build for the vendored Lamco 1.4.6 release archive.
# Run unprivileged, outside the desktop session's plugin directory.
set -euo pipefail
if (( EUID == 0 || $# != 1 )); then
    echo 'Usage as a regular user: build-lamco-disconnect.sh /path/to/lamco-rdp-server-1.4.6.tar.xz' >&2
    exit 1
fi
tools=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
umask 077
mkdir -p "${XDG_CACHE_HOME:-$HOME/.cache}"
work=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/dms-lamco.XXXXXXXX")
echo "Build directory: $work"
cp -- "$1" "$work/source.tar.xz"
cd "$work"
echo 'cfd616713a2577c44e530fee3fb76ba4663bb4585e55021efd7aebc5795c6d6c  source.tar.xz' | sha256sum --check --strict -
tar -xJf source.tar.xz --strip-components=1
python3 - <<'PY'
from pathlib import Path
import hashlib
import json

# Match FreeRDP's peer.Close order for an administrative disconnect only.
# Never deactivate during a session takeover or a failed login.
crate = Path("vendor/ironrdp-server")
p = crate / "src/server.rs"
manifest = crate / ".cargo-checksum.json"
checks = json.loads(manifest.read_text())
if checks["files"]["src/server.rs"] != hashlib.sha256(p.read_bytes()).hexdigest():
    raise SystemExit("Unexpected vendored server source")
s = p.read_text()
marker = "ServerEvent::Disconnect(error) => {"
if s.count(marker) != 1:
    raise SystemExit("Unexpected disconnect handler")
p.write_text(s.replace(marker, marker + """
                    if error == ErrorInfo::ProtocolIndependentCode(ProtocolIndependentCode::RpcInitiatedDisconnect) {
                        deactivate_all(io_channel_id, user_channel_id, writer).await?;
                        tracing::info!(errinfo = conn.client_supports_errinfo, "Desktop disconnect: Deactivate All queued");
                    }"""))

# Record only the edited source in the verified archive's vendor manifest.
checks["files"]["src/server.rs"] = hashlib.sha256(p.read_bytes()).hexdigest()
manifest.write_text(json.dumps(checks))

p = Path("src/main.rs")
s = p.read_text()
if s.count("let handle = server.rdp_handle();") != 1 or s.count("if handle.quit(reason).is_err() {") != 1:
    raise SystemExit("Unexpected source version")
s = s.replace("let handle = server.rdp_handle();", "let events = server.shutdown_sender();")
s = s.replace("if handle.quit(reason).is_err() {", """use ironrdp_pdu::rdp::server_error_info::{ErrorInfo, ProtocolIndependentCode};
                            let info = ErrorInfo::ProtocolIndependentCode(
                                ProtocolIndependentCode::RpcInitiatedDisconnect,
                            );
                            if events.send(ironrdp_server::ServerEvent::Disconnect(info)).is_err() {""")
p.write_text(s)
PY
python3 -I "$tools/lamco-capture.py"
python3 -I "$tools/lamco-cursor.py"
python3 -I "$tools/lamco-desktop.py"
export CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=12
export CARGO_PROFILE_RELEASE_OPT_LEVEL=2 CARGO_PROFILE_RELEASE_DEBUG=0
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4} RUSTFLAGS="-C linker=cc"
cargo build --frozen --release --bin lamco-rdp-server --no-default-features \
    --features "pam-auth,h264,vaapi,nvenc,vulkan-video,opus-libopus,wayland,libei,wl-clipboard,portal-generic,metrics-server"
target/release/lamco-rdp-server --version
grep -aFq 'DMS capture: fresh frame sent' target/release/lamco-rdp-server
grep -aFq 'DMS capture: released idle stream' target/release/lamco-rdp-server
grep -aFq 'Desktop disconnect: Deactivate All queued' target/release/lamco-rdp-server
grep -aFq 'NiriFlow pointer' target/release/lamco-rdp-server
grep -aFq 'NiriFlowDesktop' target/release/lamco-rdp-server
echo "Built: $work/target/release/lamco-rdp-server"
