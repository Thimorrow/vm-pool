# Native Linux worker

The controller and worker are the same Blood executable. On Linux the worker runs as the account that owns the checkout. Install the matching Linux build before taking a template snapshot or suspending a dedicated machine. Older templates that only had Python need this upgrade.

## Install

Choose the Linux archive matching the worker CPU, verify its checksum against your trusted build, and unpack it. Alternatively build from the same commit using Blood 0.0.23 on Linux and run these commands from the source directory.

```sh
./scripts/build.sh
install -Dm755 dist/vm-pool "$HOME/.local/bin/vm-pool-worker"
"$HOME/.local/bin/vm-pool-worker" --help
```

A controller built for macOS cannot run on a Linux worker. On Heaven install under `/home/user` as `user`, on InstaBox under `/data/home`. On Boat use the same account as T3. Keep the executable outside the checkout. Before building, install Git, Bash, curl, the SQLite CLI (`sqlite3`), jq, tar, procps and coreutils. Python is only needed for development tests.

## Operation

The controller invokes `vm-pool-worker worker ACTION JSON` over the provider's command channel. Each operation returns JSON. The worker checks T3 health and activity, creates the checkout and exports changes. It generates binary diffs with Git using a temporary index, computes the patch digest and serves chunks to the controller. An unreadable T3 database blocks automatic cleanup. The pool verifies the downloaded size and digest before accepting a patch.

Use a dedicated account and trusted machines. Local jobs and state should never be shared with another controller. Stop writing to a checkout before collection and inspect the resulting patch.
