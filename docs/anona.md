# Temporary Anona workers

Anona Compute is opt-in. It uses an existing pool with [Tailscale](tailscale.md), your own worker template and the [Anona CLI](https://github.com/anonalabs/anona-compute-sdk/releases). It accepts only scratch jobs with explicit `--no-login`. The pool does not supply agent accounts. Check provider availability in T3 before assigning work.

## Prepare a template

1. Install the CLI on the controller and run `anona-compute login`. Check your plan and credit in the dashboard first. **Running workers and template builds use credit.** The pool does not enforce a spending cap.
2. Build the template from [the Dockerfile](anona/Dockerfile). It contains T3, Codex, Claude Code and the [native worker](worker.md), and no logins.

   ```sh
   anona-compute template build docs/anona --name t3-lean --cpu 2 --memory 4096 --disk 10240
   ```

   Your own template needs the user `user` and `iproute2`. Anona gives workers only a link-local IPv4 address, which Tailscale treats as offline. The pool adds a private address as root before it starts Tailscale.
3. Configure Tailscale for the controller. An existing Tailscale-enabled pool needs no reinitialization. For a new standalone pool use `vm-pool init --cloud anona --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_ANONA_TEMPLATE='t3-lean'
vm-pool start --cloud anona --no-login @scratch - codex
```

Record the job ID. Check the T3 environment, project and provider. Use the job ID for `pause`, `reconnect`, `collect` and `close`. Reconnect a paused worker before you collect or close it. Review the collected patch before closing. Close deletes the sandbox and its disk. The template stays.

## Limits

Workers use the `medium` size. Anona pauses each one two hours after its last start or resume, even during a turn. Memory and files are kept. Use `vm-pool reconnect JOB` to continue. `vm-pool sweep` pauses idle workers earlier. The plan limits how many sandboxes run at once and how long paused ones are kept, so collect patches promptly.

If a create response is lost, use `vm-pool reconnect JOB` to recover the existing sandbox. Avoid a second start. The pool checks the sandbox ID, pool and job metadata and template before destructive actions.
