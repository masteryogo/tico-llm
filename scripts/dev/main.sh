# Ponto de entrada: sobe o daemon (se preciso) e abre o(s) cliente(s).
#   bash scripts/dev/main.sh terminal   daemon + chat
#   bash scripts/dev/main.sh desktop    daemon + app
#   bash scripts/dev/main.sh all        daemon + app + chat
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
source "$DIR/_common.sh"

MODE="${1:-}"
case "$MODE" in
  terminal|desktop|all) ;;
  *) echo "Uso: bash scripts/dev/main.sh {terminal|desktop|all}" >&2; exit 2 ;;
esac

LOGS="${TMPDIR:-${TEMP:-/tmp}}"
DAEMON_LOG="$LOGS/tico-dev-daemon-$PORT.log"
DESKTOP_LOG="$LOGS/tico-dev-desktop-$PORT.log"
DAEMON_PID=""
DESKTOP_PID=""

# Encerra a árvore inteira (uv -> python, npm -> vite/cargo/app) pelo PID do Windows.
kill_tree() {
  local winpid
  winpid=$(cat "/proc/$1/winpid" 2>/dev/null || true)
  [ -n "$winpid" ] && taskkill //PID "$winpid" //T //F >/dev/null 2>&1 || true
}

# Só encerra o que este script subiu; um daemon que já existia é deixado em paz.
cleanup() {
  trap - EXIT
  [ -n "$DESKTOP_PID" ] && kill_tree "$DESKTOP_PID"
  [ -n "$DAEMON_PID" ] && kill_tree "$DAEMON_PID"
  return 0
}
trap cleanup EXIT
trap 'exit 130' INT TERM

if curl -sf "$TICO_URL/health" >/dev/null; then
  echo "Reutilizando o daemon já em execução em $TICO_URL (não será encerrado ao sair)."
else
  kill_old_daemon
  echo "Subindo o daemon (log: $DAEMON_LOG)..."
  uv run tico serve --port "$PORT" >"$DAEMON_LOG" 2>&1 &
  DAEMON_PID=$!
  ready=0
  for _ in $(seq 1 60); do
    if ! kill -0 "$DAEMON_PID" 2>/dev/null; then break; fi
    if curl -sf "$TICO_URL/health" >/dev/null; then ready=1; break; fi
    sleep 1
  done
  if [ "$ready" != 1 ]; then
    echo "O daemon não ficou pronto. Fim do log:" >&2
    tail -n 15 "$DAEMON_LOG" >&2
    exit 1
  fi
  echo "Daemon pronto em $TICO_URL."
fi

case "$MODE" in
  terminal)
    bash "$DIR/dev-terminal.sh"
    ;;
  desktop)
    bash "$DIR/dev-desktop.sh"
    ;;
  all)
    echo "Abrindo o desktop em segundo plano (log: $DESKTOP_LOG)..."
    bash "$DIR/dev-desktop.sh" >"$DESKTOP_LOG" 2>&1 &
    DESKTOP_PID=$!
    bash "$DIR/dev-terminal.sh" || true
    if kill -0 "$DESKTOP_PID" 2>/dev/null; then
      echo "Chat encerrado. O desktop segue aberto; feche-o ou use Ctrl+C para encerrar tudo."
      wait "$DESKTOP_PID" || true
    fi
    ;;
esac
