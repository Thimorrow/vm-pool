# Temporary KookaBox workers

[KookaBox](https://kookabox.dev/) runs one isolated Linux box per scratch job. The pool connects it to T3 over [Tailscale](tailscale.md). It does not sync your computer, sign in to a coding agent or accept repositories on this cloud. Use Python 3.9 or newer on the controller.

1. Create an API key in the KookaBox dashboard. Save the key alone in `~/.config/vm-pool/kookabox.key` with mode 0600, or set `KOOKABOX_API_KEY` for the controller and its background service.
2. Set `VM_POOL_KOOKABOX_DRIVER` to the absolute path of [driver.py](kookabox/driver.py) in both environments. Keep [setup.sh](kookabox/setup.sh) alongside it.
3. Keep an existing Tailscale pool. For a new standalone pool use `vm-pool init --cloud kookabox --tailscale /absolute/path/to/tailscale.env`.

```sh
export VM_POOL_KOOKABOX_DRIVER="$PWD/docs/kookabox/driver.py"
vm-pool start --cloud kookabox --no-login @scratch - codex
```

Check the linked T3 project at `/home/sandbox/boat-pool/JOB/scratch`. The box has the Codex and Claude CLIs; sign in on the worker. Use the returned job ID with `pause`, `reconnect`, `collect` and `close`. After a lost create response, reconnect the same job. The pool looks up its labels without creating another box.

## Size and limits

Workers get 1 vCPU, 2 GB of memory and 2.5 GB of disk. Choose another size for new jobs with whole numbers:

```sh
export VM_POOL_KOOKABOX_CPU=2
export VM_POOL_KOOKABOX_MEMORY_MB=4096
```

A free account can run boxes with 2 GB of memory in total, so one worker of the usual size at a time. A worker that the pool paused does not count towards the memory, because its programs are saved to disk or the box is stopped. Its disk still counts. See [limits](https://docs.kookabox.dev/good-to-know/limits). The pool reports a refused start and does not try a smaller size.

## Pausing and cost

A paused box keeps its files and usually its running programs. If the server has no room to save the programs, the pool stops the box instead, so that it is not billed as running, and `reconnect` starts T3 again.

A box falls asleep after an hour without use, which works like a pause. An agent that waits for its model does not count as use. A sweep keeps a busy worker awake with a small command, also with the [persistent channel](tailscale.md), so [run the background service](../README.md#pause-and-resume) for long jobs. Use `reconnect` to wake a sleeping worker.

Each session lasts four hours, and a sweep starts a new one while the agent is busy. At the time limit the box stops and keeps its files; it is not deleted. Running boxes are free during the open beta and will be billed later. See [pricing](https://kookabox.dev/pricing). Close jobs when finished to release storage.
