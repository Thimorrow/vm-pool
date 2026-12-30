# Connect through Tailscale

Boat, Heaven and InstaBox share the same Tailscale configuration. By default each worker needs a port forward from your machine. With Tailscale, a worker joins your private network instead. Its T3 address then also works from your other devices in the tailnet, for example your phone. Each device still has to pair with T3.

## 1. Prepare the tailnet

- Enable MagicDNS.
- Add the tag `tag:boat` and allow your own devices to reach it on TCP port 3773. Do not give the tag access to your other devices.
- Create an OAuth client that may write auth keys for `tag:boat`.

A matching part of the policy file:

```json
"tagOwners": { "tag:boat": ["autogroup:admin"] },
"grants": [{ "src": ["autogroup:member"], "dst": ["tag:boat"], "ip": ["tcp:3773"] }]
```

## 2. Store the credentials

Create a file outside any repository and make it private with `chmod 600`:

```sh
TS_CLIENT_ID=...
TS_CLIENT_SECRET=...
TS_TAILNET_ID=...
# TS_TAG=tag:boat
```

With Tailscale connected on your machine, this prints the tailnet ID:

```sh
tailscale status --json | jq -r .CurrentTailnet.StableID
```

## 3. Turn it on

```sh
vm-pool init --force --template "$TEMPLATE" --environment pool-workers --tailscale "$HOME/.config/boat-pool/tailscale.env"
```

For a standalone pool choose one of the following instead. Omit `--force` when setting up a new pool. When changing a configuration, repeat the access level and other options that you want to keep.

```sh
vm-pool init --cloud heaven --tailscale "$HOME/.config/boat-pool/tailscale.env" --force
vm-pool init --cloud instabox --tailscale "$HOME/.config/boat-pool/tailscale.env" --force
```

All new workers use Tailscale. Existing SSH links keep working until you run `reconnect JOB` on Heaven or InstaBox. That command unlinks the old address and reconnects through MagicDNS. Wait for active turns to finish first. A failed tailnet connection does not silently fall back to a local port forward. To go back, close the Tailscale jobs before removing the option.

In T3, check that the address contains the worker's MagicDNS name and port 3773. There should be no local tunnel PID. The phone needs Tailscale and its own T3 pairing. While a worker is running its T3 connection does not depend on a Mac port forward. The controller still handles starts, automatic backups and idle pauses.

## What reaches the worker

The OAuth credentials stay on your machine. For each worker, vm-pool requests a key that works once and expires after five minutes. On Heaven and InstaBox it travels over standard input. Boat uses its private file channel. The worker reads it from a file that is deleted right after sign-in. The node is ephemeral and keeps its state in memory, so it leaves the tailnet when the worker is closed or paused. Tailscale runs in user space and forwards only port 3773.

Workers need the x86-64 build of Tailscale 1.106.6. vm-pool downloads it and checks its SHA-256. To save that step on every start, keep the binaries in your template under `~/.local/boat-ts`, together with a `binaries.sha256` file made by `sha256sum tailscale tailscaled`. Do not sign in on the template.

## Persistent worker channel

For repeated patch transfers and activity checks, install Node.js 22 or later on both machines. Set the following variable on the controller and in its sweep service. Use an absolute path to the trusted files bundled with this release.

```sh
export VM_POOL_CHANNEL_DIR="$PWD/docs/channel"
```

Allow the controller to reach the worker on TCP 3774 in your tailnet. T3 still uses TCP 3773. Do not expose either port publicly. Start a new job or reconnect an existing one and check `vm-pool channel JOB`. A ready channel reports `ready: true` and a request counter that includes internal checks.

The controller keeps an ephemeral signing key in memory and sends the public key to the worker. The worker accepts one authenticated connection. It can check activity, generate a patch for the recorded checkout, calculate its digest and read blocks. It does not accept shell commands or arbitrary paths. Provider controls still handle machine identity, start, pause and deletion. The controller verifies the size and SHA-256 of every collected patch.

When the channel is unavailable, the pool uses the normal provider transport. Reconnect to restore it. A pause or close ends the channel. To disable it for future jobs, unset the variable. Existing jobs can finish on the prior transport.
