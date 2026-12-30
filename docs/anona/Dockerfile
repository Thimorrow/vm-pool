# Clean vm-pool worker for Anona Compute. No logins, no T3 state, no project files.
FROM node:24-bookworm-slim
ARG T3_VERSION=0.1.18-nightly.20261223.6670
ARG WORKER_VERSION=v0.5.0
ARG WORKER_SHA256=96f1cdc805caef7e166c76e5c5ef59d3253a5fff5ed2c87137bbc53e2eb07bb9
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash ca-certificates curl git iproute2 jq lsof openssh-client perl procps sqlite3 tar \
 && rm -rf /var/lib/apt/lists/* \
 && userdel -r node && useradd -m -u 1000 -s /bin/bash user \
 && npm install -g @openai/codex @anthropic-ai/claude-code && npm cache clean --force
USER user
ENV PATH=/home/user/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN mkdir -p ~/.local/bin && cd /tmp \
 && curl -fsSL https://t3.codes/install.sh -o t3.sh && T3CODE_VERSION=$T3_VERSION sh t3.sh \
 && curl -fsSL "https://github.com/Thimorrow/vm-pool/releases/download/$WORKER_VERSION/vm-pool-linux-x86_64.tar.gz" -o vm.tar.gz \
 && echo "$WORKER_SHA256  vm.tar.gz" | sha256sum -c - \
 && tar -xOzf vm.tar.gz vm-pool > ~/.local/bin/vm-pool-worker && chmod 700 ~/.local/bin/vm-pool-worker \
 && rm t3.sh vm.tar.gz && t3 --version && vm-pool-worker --help >/dev/null \
 && test ! -e ~/.t3/userdata/statev2.sqlite && test ! -e ~/.codex/auth.json && test ! -e ~/.claude/.credentials.json

# Cache verified tools only. Each job gets a fresh Tailscale identity.
RUN set -eu; mkdir -p "$HOME/.local/boat-ts"; cd "$HOME/.local/boat-ts"; \
    archive=tailscale_1.106.6_amd64; \
    curl -fsSL --retry 2 "https://pkgs.tailscale.com/stable/$archive.tgz" -o ts.tgz; \
    echo 'c5913f5e0ffe507759df6bdc318c6668b808dd798dd48ccdb085403c3b702eb7  ts.tgz' | sha256sum -c -; \
    tar -xzf ts.tgz --strip-components=1 "$archive/tailscale" "$archive/tailscaled"; \
    rm ts.tgz; chmod 700 tailscale tailscaled; sha256sum tailscale tailscaled > binaries.sha256; \
    shasum -a 256 -c binaries.sha256; ./tailscale version | grep -q '^1.106.6'; \
    test ! -e "$HOME/.t3/userdata/statev2.sqlite"; test ! -e "$HOME/.boat-pool"; test ! -e "$HOME/projects"
