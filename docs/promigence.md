# Temporary Promigence workers

[Promigence](https://www.promigence.ai) is opt-in. It uses an existing pool with [Tailscale](tailscale.md), your own worker snapshot and the Promigence CLI. It accepts only scratch jobs with explicit `--no-login`. The pool does not supply agent accounts. Check provider availability in T3 before assigning work.

## Prepare a snapshot

1. Create an account. Promigence asks for an invite code. Check the [prices](https://www.promigence.ai/#pricing) and your credit. **Running workers and snapshot builds use credit.**
2. Install the CLI on the controller with `npm install -g promigence` and run `promigence login`. It needs Node.js 22 or later, also for the background service.
3. Build the snapshot from [the Dockerfile](anona/Dockerfile) that Anona workers use too. It contains T3, Codex, Claude Code and the [native worker](worker.md), and no logins.

   ```sh
   promigence snapshot create --dockerfile docs/anona/Dockerfile --tier small --alias t3-lean \
     --verify 'test -x /home/user/.local/bin/t3 && test -x /home/user/.local/bin/vm-pool-worker' --wait --wait-timeout 15m
   ```

   Your own snapshot must have the size `small` and run commands as a normal user with a home directory.
4. Configure Tailscale for the controller. An existing Tailscale-enabled pool needs no reinitialization. For a new standalone pool use `vm-pool init --cloud promigence --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_PROMIGENCE_SNAPSHOT='t3-lean'
vm-pool start --cloud promigence --no-login @scratch - codex
```

Record the job ID. Check the T3 environment, project and provider. Use the job ID for `pause`, `reconnect`, `collect` and `close`. Reconnect a paused worker before you collect or close it. Review the collected patch before closing. Close ends the sandbox and deletes its files. The snapshot stays.

## Limits

**A worker runs for one hour in total, then Promigence deletes it with its files.** Paused time does not count. New accounts cannot get more. When less than ten minutes are left, `vm-pool sweep` saves the patch and pauses the worker once, even during a turn. Reconnect it to collect the result, and start a new worker for more work. Without the background service nothing saves the files in time.

Workers use the `small` size with 2 vCPUs and 4 GB of memory. The pool starts each one with a spending cap of $0.25, which covers the full hour. `sweep` also pauses idle workers. Promigence deletes a paused worker after 30 days.

If a create response is lost, use `vm-pool reconnect JOB` to recover the existing sandbox. Avoid a second start. The pool checks the sandbox ID, pool and job labels and snapshot before destructive actions.
