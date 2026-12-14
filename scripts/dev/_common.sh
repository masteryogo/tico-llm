# Base compartilhada pelos scripts de dev (use com `source`). Não é executável.
#
#   scripts/dev/dev-daemon.sh    sobe o daemon (um terminal, logs na tela)
#   scripts/dev/dev-terminal.sh  abre o chat no terminal (cliente)
#   scripts/dev/dev-desktop.sh   abre o app desktop (cliente)

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
PORT="${TICO_PORT:-8000}"
# O app desktop descobre o daemon por TICO_URL; mantém tudo alinhado com a porta.
export TICO_URL="http://127.0.0.1:$PORT"

# Os clientes não sobem daemon: se não houver um respondendo, param aqui. Sem
# isso o Tauri subiria o `tico` do PATH (a versão instalada, não o código de dev).
require_daemon() {
  if ! curl -sf "$TICO_URL/health" >/dev/null; then
    echo "Nenhum daemon respondendo em $TICO_URL." >&2
    echo "Suba antes, em outro terminal: bash scripts/dev/dev-daemon.sh" >&2
    exit 1
  fi
}

# Mata o daemon antigo, que pode estar rodando código anterior às mudanças.
kill_old_daemon() {
  local old
  old=$(netstat -ano | grep -E "127\.0\.0\.1:$PORT .*LISTENING" | awk '{print $5}' | head -1 || true)
  if [ -n "${old:-}" ]; then
    echo "Encerrando daemon antigo (PID $old)..."
    taskkill //PID "$old" //F >/dev/null || true
    sleep 1
  fi
}
