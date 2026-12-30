# House scratch workers

Use a personal [House](https://house.dev/) account on free hours with the official CLI, Python 3.9 or later and [Tailscale](tailscale.md). This adapter accepts one small scratch worker at a time with explicit `--no-login`. It refuses paid plans, trials, concurrent houses and starts with fewer than six free minutes remaining.

## Create a clean snapshot

Run `house login`, then check `house billing --summary --json` and `house snapshot list --json`. Check [snapshot costs](https://docs.house.dev/cli/snapshot) before saving. Only use an included slot. From the repository root, start an empty machine and note its address.

```sh
house --org personal start --size small --environment none --no-inbound --included-start-only --ttl 15m
house --org personal exec ADDRESS --private -- bash -s < docs/house/setup.sh
house --org personal snapshot save ADDRESS --name vm-pool-clean
house --org personal snapshot list --json
```

Replace ADDRESS with the new machine's address. The script installs T3 and a checksummed worker, prepares Tailscale without signing in and adds a read-only SQLite helper when needed. Never snapshot a personal development machine. Keep logins, environment files, repository contents and T3 state out of the image. Once the snapshot is ready, verify the source address with `house info ADDRESS` and delete that empty source with `house delete ADDRESS`.

## Start a job

Set these variables for both the CLI and the sweep service. Keep the driver and setup script together in a trusted directory.

```sh
export VM_POOL_HOUSE_DRIVER="$PWD/docs/house/driver.py"
export VM_POOL_HOUSE_SNAPSHOT="snap_REPLACE_ME"
# Only for a new pool
vm-pool init --cloud house --tailscale /absolute/path/to/tailscale.env
vm-pool start --cloud house --no-login @scratch - codex
```

Check the T3 project and provider availability before assigning work. Use the returned job ID with `pause`, `reconnect`, `collect` and `close`. After a lost reply, reconnect the same job. House can reuse street addresses, so the pool also checks the immutable UID and passes the expected creation time on deletion.

House stops the VM after at most an hour or 15 minutes of provider-defined inactivity. A stopped VM keeps its disk. The controller must be awake to collect changes before its own idle pause. Resume before collecting, review the patch, then close the job to delete the VM.
