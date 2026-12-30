# Dedicated InstaBox workers

Use a private Linux machine per concurrent agent. Each machine belongs to one pool and one provider. Only use these machines for trusted scratch tasks. Anyone who can run code there may be able to read previous files or use the signed-in account. Keep each pool under one local state directory on one computer. Reservations are local.

## Set up the pool

Install the InstaBox and T3 CLIs locally. Sign in with `instabox login` and check `instabox usage`. If you already use Boat, keep your current config. For an InstaBox-only installation run this once:

```sh
vm-pool init --cloud instabox
```

Set `POOL` to the generated `pool` value in the output or your existing private config. The default access is `approval-required`. The two clouds use the same local job list and ten-worker limit.

## Prepare a machine

Creating machines consumes credit. Check disk and compute allowances first. Paused machines still occupy their allocated disk. Choose a unique name and one provider per machine. Repeat only for the concurrency you need.

```sh
: "${POOL:?Set POOL to your pool ID}"
BOX=vm-codex-1
PROVIDER=codex
instabox create --name "$BOX" --template agent-browser \
  --meta "vm-pool=$POOL" --meta "provider=$PROVIDER" \
  --no-vault --secrets none --auto-suspend 15m --max-run-minutes 120
instabox ssh "$BOX"
```

In that SSH session, install a compatible T3 CLI as in the [template guide](setup.md). Verify `~/.local/bin/t3 --version`, [the native worker](worker.md) and sqlite3, Bash and Git. Use a fresh home without projects or T3 state. Install your selected provider's official CLI and complete its own sign-in on this machine.

| Provider tag | Sign in on the machine | Verify |
| --- | --- | --- |
| `codex` | `codex login --device-auth` | `codex login status` |
| `claudeAgent` | `claude auth login` | `claude auth status` |
| `antigravity` | `~/.local/bin/agy login --no-browser` | `~/.local/bin/agy login --status` |

Keep credentials and confirmation codes private. Exit SSH and suspend the machine from your computer.

```sh
instabox suspend "$BOX"
vm-pool instabox-workers
```

## Run and release

```sh
vm-pool start --cloud instabox @scratch - codex
```

Use the returned job ID and checkout path. The pool checks for enough suspended machines before reserving the batch. It requires at least USD 0.10 remaining included credit per requested worker. This check cannot cap spending. T3 uses a local SSH tunnel by default. Enable [Tailscale](tailscale.md) for a direct private address. Check the provider and model in T3 before assigning work.

- `vm-pool pause JOB` backs up an idle job and keeps its reservation.
- `vm-pool reconnect JOB` continues that job. For expired logins, sign in on the same machine and reconnect.
- `vm-pool collect JOB` saves a verified patch. Inspect it and save any other artifacts you need.
- `vm-pool close JOB` checks the patch again, unlinks T3, stops the job's T3 server, archives its T3 data and suspends the machine. The next job gets a fresh checkout. Old checkouts and archives remain on disk under `~/boat-pool` and `~/.boat-pool`. Plan for disk use.

If a start fails, inspect `vm-pool status` and `vm-pool instabox-workers`. Even paused jobs retain their machine until closed. Never share a pool across independent controllers or assign untrusted repositories to signed-in workers.
