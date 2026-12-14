set -euo pipefail
source "$(dirname "$0")/_common.sh"

require_daemon
uv run tico chat --url "$TICO_URL"
