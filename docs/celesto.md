# Temporary Celesto workers

[Celesto](https://celesto.ai) is opt-in. It uses an existing pool with [Tailscale](tailscale.md) and the Celesto API. It accepts only scratch jobs with explicit `--no-login`. The pool does not supply agent accounts. Check provider availability in T3 before assigning work.

## Set up

1. Create an account and check the [prices](https://celesto.ai/pricing), your credit and whether automatic top-up is off. **Running workers use credit.** The pool does not enforce a spending cap.
2. Save the default key from the [API key page](https://celesto.ai/api-key). Either install the [CLI](https://celesto.ai/docs/cloud/cli.md) and run `celesto auth login`, or set `CELESTO_API_KEY` for the pool and its background service. The key never reaches a worker.
3. Point the pool to [the setup script](celesto/setup.sh). It installs T3, Codex, Claude Code and the [native worker](worker.md) on every new computer. A custom template is not needed, because Celesto builds those only for paid accounts.
4. Configure Tailscale for the controller. An existing Tailscale-enabled pool needs no reinitialization. For a new standalone pool use `vm-pool init --cloud celesto --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_CELESTO_SETUP="$PWD/docs/celesto/setup.sh"
vm-pool start --cloud celesto --no-login @scratch - codex
```

Record the job ID. Check the T3 environment, project and provider. Use the job ID for `pause`, `reconnect`, `collect` and `close`. Reconnect a paused worker before you collect or close it. Review the collected patch before closing. Close deletes the computer and its disk.

## Limits

Workers use the `standard` size with 2 vCPUs and 4 GB of memory. `pause` stops the computer. Files stay, running processes end, and `reconnect` starts T3 again. Celesto deletes the disk of a stopped computer after a while, so collect patches promptly.

**Celesto has no deadline that stops a forgotten computer.** Only `vm-pool sweep` pauses idle workers. While the controller is off or asleep, a worker keeps running and using credit. Install the background service, and leave automatic top-up off if the credit is your limit.

Celesto has no labels. The pool finds a computer by the ID from its own create request and checks size and template before destructive actions. If a create response is lost, use `vm-pool reconnect JOB`. It repeats the request with the same key and gets the same computer.
