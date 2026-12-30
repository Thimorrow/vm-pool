# Temporary Prized workers

Prized runs one sandbox per scratch job. Use Python 3.9 or newer on the controller, Git, T3 and [Tailscale](tailscale.md). The pool does not sync your computer, sign in to a coding agent or accept repositories on this cloud.

1. Check your [credit and billing settings](https://prized.dev/dashboard/billing). Running sandboxes use credit. Paused storage may still cost money.
2. Use a [Prized key](https://prized.dev/dashboard/workspace/api-keys) with Sandboxes Write access. Save the key alone in `~/.config/vm-pool/prized.key` with mode 0600, or set `PRIZED_API_KEY` for the controller and its background service.
3. Set `VM_POOL_PRIZED_DRIVER` to the absolute path of [driver.py](prized/driver.py) in both environments. Keep [setup.sh](prized/setup.sh) alongside it. The script installs T3 and the checksummed worker under the unprivileged user's home. When sqlite3 is missing it installs a small read-only wrapper for the worker's activity query.
4. Keep an existing Tailscale pool. For a new standalone pool use `vm-pool init --cloud prized --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_PRIZED_DRIVER="$PWD/docs/prized/driver.py"
vm-pool start --cloud prized --no-login @scratch - codex
```

Check the linked T3 project at `/home/prized/projects/@scratch`. Use the returned job ID with `pause`, `reconnect`, `collect` and `close`. After a lost create response, reconnect the same job. The pool looks up its labels without creating another sandbox. Resume a paused job before collecting. Review the patch before closing. Close deletes the sandbox and waits for confirmation.

The [sandbox API](https://prized.dev/docs/sandboxes-api) receives a 60-minute runtime limit, a 15-minute idle pause and no automatic deletion timer for paused sandboxes. Provider activity tracking differs from T3 activity. A running sandbox is deleted at its deadline. Keep the controller and its sweep service awake to save a patch and pause after five idle minutes or about ten minutes before expiry. After a deadline pause, reconnect only to finish collecting and closing. Save important work early.
