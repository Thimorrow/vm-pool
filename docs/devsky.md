# Devsky scratch jobs

The adapter reserves an existing free Small VM from your [Devsky account](https://devsky.cloud/account). It never creates, resizes or stops a VM. If you are in the queue, wait for the account dashboard to show a running free machine. A paid machine does not qualify.

Use a VM dedicated to trusted work. Commands run as the existing Devsky user and can access that user's files. Jobs have separate directories but share the same VM. Only one job per pool can hold the reservation.

## Setup

Install Git on the VM. The controller needs Python 3 and a Devsky Agent API key with VM read and command access. Save the key alone in `~/.config/vm-pool/devsky.key` with permissions `0600`. Set the driver path before installing the background service. If a pool already exists, skip initialization.

```sh
export VM_POOL_DEVSKY_DRIVER="$PWD/docs/devsky/driver.py"
vm-pool init --cloud devsky
vm-pool start --cloud devsky --no-login @scratch - codex
```

The provider argument records the intended agent. No agent signs in and no T3 or Tailscale connection is created. Replace JOB with the returned job ID. Each command runs in a fresh shell in the scratch directory. Keep secrets out of command arguments.

```sh
vm-pool devsky-exec JOB 'uname -a'
vm-pool collect JOB
vm-pool pause JOB
vm-pool reconnect JOB
vm-pool collect JOB
# Review the patch before releasing the reservation.
vm-pool close JOB
```

Pause saves a patch and blocks further pool commands for the job. The VM and any existing processes keep running. Close releases the reservation and leaves the directory in place. Collect frequently because the provider can reclaim free capacity. The adapter verifies the VM name and job marker on reconnect.

The lifecycle tests run against a simulated Agent API. A live VM test is pending allocation.
