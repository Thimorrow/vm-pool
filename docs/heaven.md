# Temporary Heaven workers

Each job gets a new medium sandbox cloned from a private snapshot. The controller checks credit, snapshot identity and machine labels. T3 uses a local SSH tunnel by default. Enable [Tailscale](tailscale.md) for a direct private address. Keep the same Heaven project selected until the jobs are closed.

## Prepare a snapshot once

Install `hvn`, OpenSSH and T3 Code on the controller. Authenticate with Heaven, select the project and run `hvn sandbox ssh --setup`. Check that the generated config is at `~/.config/heaven/ssh/config`. Set `HEAVEN_PROJECT_ID` in your shell.

Prepare a clean medium Linux sandbox in that project. The setup machine consumes credit. It needs Bash, [the native worker](worker.md) and sqlite3, Git, `runuser`, `timeout` and an unprivileged user named `user` with home `/home/user`. Install T3 at `/home/user/.local/bin/t3` and install the provider CLIs you plan to use. Check their versions. Leave projects, T3 state, cloud credentials and provider sign-ins out of the image. Never snapshot an authenticated worker.

Stop the setup machine and save its disk. Replace the source ID with your own.

```sh
export VM_POOL_HEAVEN_SOURCE=sb_REPLACE_ME
export VM_POOL_HEAVEN_SNAPSHOT=t3-clean
hvn sandbox snapshot "$VM_POOL_HEAVEN_SOURCE" "$VM_POOL_HEAVEN_SNAPSHOT"
hvn sandbox snapshots --json
hvn sandbox wallet --json
```

For each start, export all three variables. The source must match the ready snapshot reported by Heaven. The CLI refuses to manage the source sandbox as a worker.

## Start a job

On a fresh installation run `vm-pool init --cloud heaven`. Keep your existing configuration if you already use Boat or InstaBox.

```sh
vm-pool start --cloud heaven --no-login @scratch - codex
vm-pool status
```

For a public GitHub checkout use `vm-pool start --cloud heaven OWNER/REPO SHA codex` with a full lowercase commit ID. The worker fetches that commit directly from GitHub. No controller files or GitHub credentials are copied. The public CLI never provisions provider credentials. It accepts `--no-login` to make this choice explicit. A ready T3 link does not imply a provider login. For trusted work sign in directly on the worker as `user` through the provider's own flow. Never sign in on a worker running untrusted code.

Match the environment, checkout and provider in T3 before assigning work. The initial credit check requires 65,000 millionths of a dollar per requested machine. This is a minimum balance check, not a spending cap. Each start or resume sets a two-hour stop timer, including during active work. A local `sweep` can back up and pause idle jobs earlier.

## Finish or recover

Use the returned job ID. `pause JOB` backs up an idle checkout. `reconnect JOB` restores the link and resumes a paused or stopped machine. If creation times out, inspect `status` and reconnect the original job. The controller looks up its labels before doing anything else. Do not start a duplicate.

Run `collect JOB`, inspect the patch, and save ignored files and other artifacts separately. After review, `close JOB` checks the machine identity, activity and patch again and deletes the temporary sandbox. Closing removes the worker's local sign-ins and all files on its disk. The collected patch stays on the controller.
