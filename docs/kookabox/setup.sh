set -euo pipefail
umask 077
export PATH="$HOME/.local/bin:$PATH"
if test -x ~/.local/bin/vm-pool-worker && test -x ~/.local/bin/t3 && command -v sqlite3 >/dev/null && command -v jq >/dev/null && command -v claude >/dev/null; then exit 0; fi
mkdir -p ~/.local/bin
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
(curl -fsSL https://t3.codes/install.sh -o t3.sh &&
T3CODE_VERSION=0.1.18-nightly.20261223.6670 sh t3.sh) & install_t3=$!
# The image has Codex. Claude is the other CLI that T3 can use here.
npm install --global --prefix ~/.local --no-fund --no-audit @anthropic-ai/claude-code >/dev/null & install_claude=$!
curl -fsSL https://github.com/Thimorrow/vm-pool/releases/download/v0.6.0/vm-pool-linux-x86_64.tar.gz -o vm.tar.gz
echo '08eb4e6a89dc91a22b061156107a74ed3de6182f255fb5644cace34e3a6eb079  vm.tar.gz' | sha256sum -c -
tar -xOzf vm.tar.gz vm-pool > worker
curl -fsSL https://github.com/jqlang/jq/releases/download/jq-1.7.1/jq-linux-amd64 -o jq
echo '5942c9b0934e510ee61eb3e30273f1b3fe2590df93933a93d7c58b81d19c8ff5  jq' | sha256sum -c -
chmod 700 worker jq
mv jq ~/.local/bin/jq
mv worker ~/.local/bin/vm-pool-worker
# Populate the verified Tailscale cache while T3 installs, without starting a daemon.
~/.local/bin/vm-pool-worker worker tailscale_install '{}' >/dev/null & cache_ts=$!
wait "$install_t3"
wait "$install_claude"
wait "$cache_ts"
if ! command -v sqlite3 >/dev/null; then
  cat > ~/.local/bin/sqlite3 <<'SQL'
#!/usr/bin/env python3
import sqlite3, sys
from pathlib import Path
db = sqlite3.connect(Path(sys.argv[-2]).as_uri() + '?mode=ro', uri=True, timeout=10)
for row in db.execute(sys.argv[-1]):
    print('|'.join(map(str, row)))
SQL
  chmod 700 ~/.local/bin/sqlite3
fi
~/.local/bin/t3 --version
~/.local/bin/vm-pool-worker --help >/dev/null
