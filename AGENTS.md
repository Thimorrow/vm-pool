# Using vm-pool with a coding agent

If someone asks to try vm-pool, use one scratch worker. Have an agent create a file in T3 Code, bring the patch back and verify the file locally. Leave the user's projects alone.

If you're editing vm-pool itself, use the [offline tests](README.md#tests). If you're already on a worker, do the assigned task in its checkout. Neither case needs another sandbox.

Check that [the native Linux worker](docs/worker.md) is installed on the template or dedicated machine. Keep worker binaries outside project checkouts.

With [Tailscale](docs/tailscale.md) enabled, verify the worker's MagicDNS address in T3 on any cloud. Leave active SSH jobs connected until their next reconnect.

## Use the requested cloud

Boat remains the default. Keep the provider, cloud and access level the user selected. Never fall back to another cloud. For trusted scratch work on InstaBox follow [the setup guide](docs/instabox.md). Check `vm-pool status` and `vm-pool instabox-workers`, then use `vm-pool start --cloud instabox @scratch - PROVIDER`. A suspended machine with an active job is reserved. Use only the returned job ID for job commands.

Match the T3 environment, access, checkout and model as described below. Keep provider logins on the worker. Use `pause JOB` to retain a job and `reconnect JOB` to continue it. After patch review, `close JOB` releases the machine and keeps its files. Never put untrusted code on signed-in workers. For Heaven, follow [the snapshot guide](docs/heaven.md). Check the configured project, snapshot, source and wallet before starting. Use `vm-pool start --cloud heaven --no-login @scratch - PROVIDER` or a public GitHub repository and full SHA. Verify the T3 checkout and provider availability before delegating. Do not transfer sign-ins or local code. A paused job can be reconnected. After collecting and reviewing the patch, close only your own temporary sandbox and verify deletion.

The remaining setup and deletion instructions apply to Boat.

## Check what's already there

1. Check `git --version`, `boat --version`, `t3 --version` and `t3 environment link --help`. Look in `~/.t3/bin` and `~/.local/bin` for missing tools.
2. Check `command -v vm-pool` and `vm-pool --help`. Keep existing wrappers intact. If needed, [build from source](README.md#install) for this OS and CPU. For a trial, put the built binary in a temporary directory on this shell's PATH.
3. Check `boat limits --all`. A fork uses Boat time immediately. The CLI checks for two included hours per running or requested worker. A turn also uses the chosen provider's quota. Respect the user's budget and provider choice.
4. Run `vm-pool status`. Note existing jobs. If the pool isn't configured, follow the setup below. Investigate other errors before changing anything.

## Set up only what's missing

Use a private, stopped template with a verified snapshot, T3 installed and no saved T3 state. Never run tasks on the template. Forks of a development box could inherit credentials, projects and a shared T3 identity.

Check `boat env list` for a dedicated worker environment. Keep secrets, Boat credentials, extra repositories and GitHub access out of the scratch environment. Only pass agent logins the user has authorized for workers. Keep tokens out of prompts and logs.

Reuse a suitable pool as is. If a template or environment is missing, follow [the setup guide](docs/setup.md) with fresh names. A trial doesn't need Tailscale or a background service.

For a new pool, set `TEMPLATE` to the sandbox ID and `WORKERS` to the Boat environment name.

```sh
vm-pool init --template "$TEMPLATE" --environment "$WORKERS"
```

The defaults use a local port forward and `approval-required` access. Don't use `--force` to get past a configuration mismatch. It resets omitted options.

## Try one worker

```sh
vm-pool start @scratch - codex
```

Use `claudeAgent` or `antigravity` instead when requested. Save `jobs[0].job` from the start result as `JOB`. Check that `ok` is true and the job's `phase` is `ready`. On failure, [check for an existing job](#recover-without-starting-a-duplicate).

**Starting a worker doesn't send it a task.** If T3 delegation is available and authorized, use these steps.

1. Match the job's `environment` to a reachable `environmentId` in `t3_environment_links`. The job's `sandbox` is the cloud machine ID.
2. Call `t3_project_list` for that environment. Match `workspaceRoot` to the job's `checkout`. For a repository, check its identity and starting commit too.
3. Check `orchestrator_capabilities` there. Set `target.environmentId`, `target.projectId`, `target.driverKind` and `target.model` in `delegate_task`. Use the prepared checkout and stay within the link's access. If the requested model is missing, report it.

Otherwise, give the user the linked environment, project and prompt to open in T3 Code. Wait for the turn to finish before collecting.

> Create only `hello.txt` in the checkout root. Write exactly `hello from vm-pool` followed by a newline. Don't commit or start another worker.

Once the turn finishes, run `vm-pool collect "$JOB"`. Set `PATCH` to the returned `patch` path. Inspect the diff and verify it in a fresh directory.

```sh
CHECK=$(mktemp -d) &&
  git init -q "$CHECK" &&
  git -C "$CHECK" apply --check "$PATCH" &&
  git -C "$CHECK" apply "$PATCH" &&
  printf 'hello from vm-pool\n' | cmp - "$CHECK/hello.txt"
```

If the patch contains only the expected file, run `vm-pool close "$JOB"` and confirm `closed` in `vm-pool status`. Closing deletes the fork. Report the patch path, what passed and any resources left behind. Never close someone else's job.

## Use it on a project

In the user's checkout, set `OWNER_REPO` to the trusted GitHub repository's `owner/name`. Verify that GitHub has the commit and the worker can read it. Local edits stay local. This example starts two workers at the same commit.

```sh
vm-pool start "$OWNER_REPO" "$(git rev-parse HEAD)" codex claudeAgent
```

Repeat the T3 steps for each entry in `jobs`, with one task per worker. Collect and review each patch separately. A review can produce an empty patch. Run `git apply --check "$PATCH"` in the intended checkout before applying approved changes. Test the result. Save ignored files and artifacts outside the checkout separately before closing.

## Recover without starting a duplicate

After an interruption or partial start, check `vm-pool status` and the existing T3 task first. Run `vm-pool reconnect "$JOB"` for a paused or disconnected worker. Recheck the link before sending anything. If collection fails, changes are unexpected or the worker is busy, preserve it and report the job ID and any continuing usage.

For ongoing use, offer [Tailscale](docs/tailscale.md) and [automatic patch backups and pausing](README.md#pause-and-resume). The optional service runs on the user's machine and also refreshes the template. After an automatic backup, reconnect and collect manually before closing.
