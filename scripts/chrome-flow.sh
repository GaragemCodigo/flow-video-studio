#!/bin/bash
set -euo pipefail

# Wrapper do browser-harness para conectar ao Chrome principal do aluno via CDP
# (mantendo a sessao autenticada do Google Flow) com fallback automatico.

RT="$HOME/.config/browser-harness/runtime"
DEBUG="${FLOW_CHROME_DEBUG:-0}"

log() { [ "$DEBUG" = "1" ] && echo "[chrome-flow] $*" >&2 || true; }

export BU_NAME="${FLOW_DAEMON_NAME:-agente-flow}"

# Descobre o arquivo DevToolsActivePort nos caminhos padrao de macOS, Linux e Windows
DP=""
CANDIDATES=()
if [ -n "${FLOW_CHROME_PROFILE:-}" ]; then
  CANDIDATES+=("$FLOW_CHROME_PROFILE/DevToolsActivePort")
fi
CANDIDATES+=(
  "$HOME/Library/Application Support/Google/Chrome/DevToolsActivePort"
  "$HOME/.config/google-chrome/DevToolsActivePort"
)
if [ -n "${LOCALAPPDATA:-}" ]; then
  CANDIDATES+=("$LOCALAPPDATA/Google/Chrome/User Data/DevToolsActivePort")
fi

for cand in "${CANDIDATES[@]}"; do
  if [ -f "$cand" ]; then
    DP="$cand"
    break
  fi
done

fallback_notice() {
  echo "chrome-flow: depuracao remota do Chrome nao detectada (seguindo com browser-harness padrao)." >&2
  echo "  Para reutilizar seu Chrome ja logado no Google Flow:" >&2
  echo "  1. Abra chrome://inspect/#remote-debugging no Chrome e ative a depuracao remota." >&2
  echo "  2. No macOS, se o sistema pedir aprovacao, rode: browser-harness mac-approve" >&2
}

if [ -z "$DP" ]; then
  fallback_notice
  exec browser-harness "$@"
fi

port="$(head -1 "$DP")"
path="$(sed -n 2p "$DP")"
ws="ws://127.0.0.1:${port}${path}"

ws_vivo() {
  python3 - "$port" <<'PY' >/dev/null 2>&1
import socket, sys, time
port = int(sys.argv[1])
for _ in range(4):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            sys.exit(0)
    except Exception:
        time.sleep(0.5)
sys.exit(1)
PY
}

if ! ws_vivo; then
  fallback_notice
  exec browser-harness "$@"
fi

STATE="$RT/${BU_NAME}.ws"
prev=""
[ -f "$STATE" ] && prev="$(cat "$STATE" 2>/dev/null || true)"

if [ "$prev" != "$ws" ]; then
  log "WS mudou (Chrome reiniciou) -> reapontando daemon $BU_NAME"
  BU_CDP_WS="$ws" browser-harness --reload >/dev/null 2>&1 || true
  mkdir -p "$RT"
  printf '%s' "$ws" > "$STATE"
  sleep 1
fi

export BU_CDP_WS="$ws"
log "daemon=$BU_NAME ws=$ws"
exec browser-harness "$@"
