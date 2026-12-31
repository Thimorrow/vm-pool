# Temporary Quiet Robot workers

[Quiet Robot Sandboxes](https://quietrobot.ai/) runs one microVM per scratch job. Use Python 3.9 or newer on the controller. Choose API-only jobs for limited internet access or T3 with [Tailscale](tailscale.md) for interactive agent sessions. The pool does not sync your computer, sign in to a coding agent or accept repositories on this cloud.

1. Create an API key in the Quiet Robot dashboard. Save the key alone in `~/.config/vm-pool/quietrobot.key` with mode 0600, or set `QR_API_KEY` for the controller and its background service.
2. Set `VM_POOL_QUIETROBOT_DRIVER` to the absolute path of [driver.py](quietrobot/driver.py) in both environments. Keep [setup.sh](quietrobot/setup.sh) alongside it. Both modes install the checksummed worker under the sandbox user's home.

## API-only jobs

Free accounts can use the sandbox API without a payment card. A Free key expires within seven days. Rotate it before expiry if jobs are still open. Set the driver path in the controller and background service. For a new standalone pool, initialize once with `vm-pool init --cloud quietrobot`. Skip initialization if you already have a pool.

```sh
export VM_POOL_QUIETROBOT_DRIVER="$PWD/docs/quietrobot/driver.py"
vm-pool start --cloud quietrobot --no-login --api-only @scratch - codex
# Replace JOB with the returned job ID.
vm-pool qr-exec JOB 'node --version'
vm-pool pause JOB
vm-pool reconnect JOB
vm-pool collect JOB
# Review the collected patch before closing.
vm-pool close JOB
```

The provider argument records the intended agent. No agent starts and no T3 environment is linked. Each command runs in a new Bash process in the job checkout with a 240-second timeout. The response includes `ok`, `stdout` and `stderr`. Keep credentials out of commands. The network policy allows selected GitHub, npm and PyPI hosts. The pool saves a patch and pauses idle workers. Close jobs when finished to release storage.

## T3 over Tailscale

Keep an existing Tailscale pool. For a new standalone pool use `vm-pool init --cloud quietrobot --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_QUIETROBOT_DRIVER="$PWD/docs/quietrobot/driver.py"
vm-pool start --cloud quietrobot --no-login @scratch - codex
```

Check the linked T3 project at `/home/sandbox/boat-pool/JOB/scratch`. The sandbox has the Codex and Claude CLIs; sign in on the worker. Use the returned job ID with `pause`, `reconnect`, `collect` and `close`. After a lost create response, reconnect the same job. The pool looks up its metadata without creating another sandbox.

T3 jobs request 2 vCPUs, 4 GB of memory and the open outbound network required for Tailscale. If your account only allows a restricted network (no card on file), the pool deletes the sandbox again and says so.

Running time is billed. Each session lasts an hour, and a sweep starts a new hour while the agent is busy. At the time limit the sandbox pauses and keeps its files; it is not deleted. A paused sandbox has no CPU or memory charge, but its disk is billed as storage until you `close` the job. See [pricing](https://quietrobot.ai/pricing). Memory and running programs are kept for a limited time, after which the sandbox wakes with its files only, and `reconnect` starts T3 again.

A command held by one of your organization's [approval rules](https://quietrobot.ai/docs/sandboxes/approvals) fails with a message rather than waiting.
