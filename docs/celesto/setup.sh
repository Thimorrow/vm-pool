#!/bin/bash
# Prepares a fresh Celesto computer as a vm-pool worker. Runs as root, once per computer.
# No logins, no T3 state, no project files.
set -euo pipefail
T3_VERSION=0.1.18-nightly.20261223.6670
WORKER_VERSION=v0.5.0
WORKER_SHA256=96f1cdc805caef7e166c76e5c5ef59d3253a5fff5ed2c87137bbc53e2eb07bb9

id user >/dev/null 2>&1 || useradd -m -s /bin/bash user
packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -qy --no-install-recommends ca-certificates curl git jq lsof openssh-client perl procps sqlite3 tar
}
agents() { npm install -g --no-fund --no-audit @openai/codex @anthropic-ai/claude-code; }
worker() {
  cat > /tmp/vm-pool-worker.sh <<'WORKER'
set -euo pipefail
cd "$(mktemp -d)"
mkdir -p ~/.local/bin
(curl -fsSL https://t3.codes/install.sh -o t3.sh &&
T3CODE_VERSION=$1 sh t3.sh) & install_t3=$!
curl -fsSL "https://github.com/Thimorrow/vm-pool/releases/download/$2/vm-pool-linux-x86_64.tar.gz" -o vm.tar.gz
echo "$3  vm.tar.gz" | sha256sum -c -
tar -xOzf vm.tar.gz vm-pool > ~/.local/bin/vm-pool-worker
chmod 700 ~/.local/bin/vm-pool-worker
# Populate the verified Tailscale cache while T3 installs, without starting a daemon.
~/.local/bin/vm-pool-worker worker tailscale_install '{}' >/dev/null &
cache_ts=$!
wait "$install_t3"
wait "$cache_ts"
WORKER
  runuser -u user -- env HOME=/home/user USER=user PATH="/home/user/.local/bin:$PATH" \
    bash /tmp/vm-pool-worker.sh "$T3_VERSION" "$WORKER_VERSION" "$WORKER_SHA256"
}
packages & one=$!
agents & two=$!
worker & three=$!
wait $one; wait $two; wait $three
runuser -u user -- env HOME=/home/user bash -c \
  'cd; for tool in ~/.local/bin/t3 codex claude node git sqlite3; do echo "$tool $($tool --version | head -1)"; done; ~/.local/bin/vm-pool-worker --help >/dev/null'
