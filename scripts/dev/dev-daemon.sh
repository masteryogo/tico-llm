set -euo pipefail
source "$(dirname "$0")/_common.sh"

kill_old_daemon

# Primeiro plano: os logs aparecem aqui e Ctrl+C encerra o daemon.
exec uv run tico serve --port "$PORT"
