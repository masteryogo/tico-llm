set -euo pipefail
source "$(dirname "$0")/_common.sh"

require_daemon

# O LLVM-MinGW do PATH não tem libgcc; o host windows-gnu padrão falha no link.
export RUSTUP_TOOLCHAIN="${RUSTUP_TOOLCHAIN:-stable-x86_64-pc-windows-gnullvm}"

cd desktop
[ -d node_modules ] || npm install
npm run tauri dev
