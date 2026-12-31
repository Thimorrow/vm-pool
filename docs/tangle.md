# Tangle scratch workers

The [Tangle](https://tangle.tools/) adapter starts one temporary sandbox per command. It accepts only `--no-login @scratch -`. The controller does not copy a repository, model login or local environment to the worker. Each sandbox requests 2 vCPUs, 4 GB of memory and 20 GB of disk, with open outbound access for Tailscale.

## Setup

Use Node.js 22.19 or later on the controller. From the repository root, install the pinned SDK and point the controller at the adapter.

```sh
npm ci --prefix docs/tangle --ignore-scripts --omit=optional --legacy-peer-deps
export VM_POOL_TANGLE_DRIVER="$PWD/docs/tangle/driver.mjs"
```

Save a sandbox-only API key in `~/.config/vm-pool/tangle.key` with permissions `0600`. Set a monthly limit on the key in Tangle. Keep the driver directory available to the background service. If the service is already installed, reinstall it with the driver variable set.

Use an existing [Tailscale pool](tailscale.md) or initialize a standalone pool once.

```sh
vm-pool init --cloud tangle --tailscale /absolute/path/to/tailscale.env
```

## Start and clean up

Creating or resuming a worker requires an active account with at least USD 0.10 in credit, overage disabled and explicit spending permission. Each create request sets a lifetime spend cap of USD 0.10. A command can consume prepaid credit.

```sh
VM_POOL_TANGLE_ALLOW_SPEND=1 vm-pool start --cloud tangle --no-login @scratch - codex
vm-pool pause JOB
VM_POOL_TANGLE_ALLOW_SPEND=1 vm-pool reconnect JOB
vm-pool collect JOB
# Review the collected patch before closing.
vm-pool close JOB
```

Replace JOB with the returned job ID. Check the linked T3 environment and checkout before sending a task. After a lost create response, reconnect that same job. The adapter uses job metadata to find the original sandbox. Close unused workers to release storage.

## Verification

Run `node --test docs/tangle/test.mjs` after installing the SDK. The offline CLI tests cover startup, pause, reconnect, patch collection and cleanup using a stand-in. The initial integration verified the subscription and list APIs. A funded sandbox and its Tailscale connection have yet to be verified.
