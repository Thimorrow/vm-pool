#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) target=macos-arm64 ;;
  Linux-aarch64) target=linux-arm64 ;;
  Linux-x86_64) target=linux-x86_64 ;;
  *) echo "Unsupported build host" >&2; exit 1 ;;
esac
blood -V | grep -F 'blood 0.0.23 ' >/dev/null || { echo 'Expected Blood 0.0.23' >&2; exit 1; }
mkdir -p dist
blood build --release -o dist/vm-pool
ln -sf vm-pool dist/boat-pool
ln -sf vm-pool dist/vm-pool-worker
dist/vm-pool --help
archive="vm-pool-$target.tar.gz"
tar --exclude=node_modules --exclude=__pycache__ --exclude="*.pyc" -czf "dist/$archive" -C dist vm-pool vm-pool-worker boat-pool -C .. LICENSE README.md AGENTS.md docs
(cd dist && shasum -a 256 "$archive" > "$archive.sha256")
