# Temporary Cubicle workers

Cubicle is opt-in. It uses an existing pool with [Tailscale](tailscale.md), a dedicated clean snapshot and the [Cubicle CLI](https://cubicle.sh/docs/cli/install/). It accepts only scratch jobs with explicit `--no-login`. The pool does not supply agent accounts. Check provider availability in T3 before assigning work.

## Prepare a snapshot

1. Install the CLI on the controller, run `cubicle login` and check `cubicle whoami`. Use a single organization or configure a scoped CLI key outside the worker. Check [pricing](https://cubicle.sh/pricing/) and available credit first. **Creating or resuming a Box can incur charges.** The pool does not enforce a Cubicle spending cap.
2. On a clean `small` Linux Box as `cubicle`, install the [native worker](worker.md), its dependencies, T3 at `~/.local/bin/t3` and the desired provider CLIs. Keep project files, provider logins, T3 state, cloud credentials and Tailscale identities off the template. Do not attach an environment.
3. [Create a snapshot](https://cubicle.sh/docs/cli/boxes/) and verify its state is `complete`. Pause the source Box separately. Use the snapshot UUID, not the Box ID. The pool boots clones from disk without restoring memory.
4. Configure Tailscale for the controller. An existing Tailscale-enabled pool needs no reinitialization. For a new standalone pool use `vm-pool init --cloud cubicle --tailscale /absolute/path/to/tailscale.env`. Set the snapshot for the start command.

```sh
export VM_POOL_CUBICLE_SNAPSHOT='your-snapshot-uuid'
vm-pool start --cloud cubicle --no-login @scratch - codex
```

Record the job ID. Check the T3 environment, project and provider. Use the job ID for `pause`, `reconnect`, `collect` and `close`. Review the collected patch before closing. Close deletes the temporary Box and its disk. The source snapshot stays intact.

The pool requests a 900-second idle pause. This is not a wall-clock limit. After a provider pause, reconnect before collecting. If a create response is lost, check `cubicle boxes get t3-JOB --json` and use `vm-pool reconnect JOB` to recover the existing Box. Avoid a second start. The pool checks the Box UUID, name, pool and job labels, snapshot, size and attached environment before destructive actions. If the Box cannot be identified, inspect the account before retrying.
