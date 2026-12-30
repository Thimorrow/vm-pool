"""Scratch-only House support. CLI owns user authentication."""

import os
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path


def cli(*args, stdin="", timeout=100, raw=False):
    p = subprocess.run(
        ["house", "--org", "personal", *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if raw:
        return p
    if p.returncode:
        # Never relay an exec command or its arguments into the pool's job log.
        sys.exit(
            "House "
            + args[0]
            + " failed. Check house status and house billing --summary"
        )
    return json.loads(p.stdout)


def budget():
    data = cli("billing", "--summary", "--json")
    if (
        data.get("plan")
        or data.get("trialing")
        or data.get("payment_failed")
        or data.get("awaiting_payment")
    ):
        sys.exit("House needs an account on free hours without a plan")
    if data.get("running_slots_left", 1) < 1 or data.get("running", 0):
        sys.exit("House needs a free slot with no other running houses")
    left = data.get("free_seconds_left", 0)
    if left < 360 or "small" not in data.get("eligible_sizes", []):
        sys.exit("Insufficient free House hours")
    return [
        "--included-start-only",
        "--ttl",
        str(min(3600, int(left) - 60)) + "s",
        "--idle",
        "15m",
    ]


def address(pool, job):
    tag = hashlib.sha256((pool + "-" + job).encode()).hexdigest()[:20]
    return (
        "377-"
        + tag.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
        + "-st"
    )


def info(addr):
    r = cli("info", addr, "--json", raw=True)
    if r.returncode:
        data = cli("list", "--all", "--json")
        rows = data.get("houses") if isinstance(data, dict) else data
        if isinstance(rows, list) and all(row["id"] != addr for row in rows):
            return None
        sys.exit("House info failed")
    row = json.loads(r.stdout)
    return row.get("house", row)


def validate(row, addr, uid=None):
    if (
        row["id"] != addr
        or row["size"] != "small"
        or row.get("access") == "view"
        or not re.fullmatch("hse_[a-zA-Z0-9]+", row["uid"])
        or (uid is not None and row["uid"] != uid)
        or not row["created_at"]
    ):
        sys.exit("House ownership mismatch")
    return "house_" + addr + "_" + row["uid"]


def main(action, ref, pool, job, seconds):
    if action == "plan":
        budget()
        return {}
    if action in ("create", "find"):
        addr = address(pool, job)
        if action == "create":
            snap = os.getenv("VM_POOL_HOUSE_SNAPSHOT", "")
            if not re.fullmatch(r"snap_[a-z0-9]+", snap):
                sys.exit("House requires a clean snapshot")
            candidates = cli("snapshot", "list", "--json")["snapshots"]
            if not any(
                x["id"] == snap and x["state"] == "ready" and x["size"] == "small"
                for x in candidates
            ):
                sys.exit("House snapshot is missing or not ready")
            cli(
                "start",
                "--size",
                "small",
                "--from",
                snap,
                "--environment",
                "none",
                "--no-inbound",
                "--address",
                addr,
                "--request-id",
                pool + "-" + job,
                *budget(),
                "--json",
                timeout=170,
            )
        row = info(addr)
        if not row:
            if action == "find":
                return {}
            sys.exit("House start unconfirmed")
        return {"id": validate(row, addr)}
    match = re.fullmatch(r"house_([0-9]+-[a-z]+-st)_(hse_[a-zA-Z0-9]+)", ref)
    if not match:
        sys.exit("Bad House ID")
    addr, uid = match.groups()
    if pool and addr != address(pool, job):
        sys.exit("Unexpected House address")
    row = info(addr)
    if not row and action == "state":
        return {"gone": True}
    validate(row, addr, uid)
    if action == "state":
        return {
            "state": {"ready": "idle", "stopped": "archived"}.get(
                row["state"], row["state"]
            )
        }
    if action in ("pause", "resume", "delete"):
        target = {"pause": "stopped", "resume": "ready", "delete": "deleted"}[action]
        if row["state"] == target:
            return {}
        if action == "resume":
            cli("resume", addr, *budget(), "--json", timeout=150)
        elif action == "pause":
            cli("stop", addr, "--json")
        else:
            cli(
                "delete",
                addr,
                "--yes",
                "--expect-created-at",
                row["created_at"],
                "--json",
            )
        for _ in range(35):
            check = info(addr)
            if not check and action == "delete":
                return {}
            validate(check, addr, uid)
            if check["state"] == target:
                return {}
            time.sleep(1)
        sys.exit("House state change unconfirmed")
    if row["state"] != "ready":
        sys.exit("House not ready")
    cmd = sys.stdin.read()
    data = ""
    if action == "input":
        cmd, data = cmd.split("\n", 1)
    if action == "prepare":
        cmd = Path(__file__).with_name("setup.sh").read_text()
    if action not in ("input", "exec", "detach", "prepare"):
        sys.exit("Bad action")
    args = ["exec", addr, "--private"]
    if action == "detach":
        args += ["--detach"]
    else:
        args += ["--timeout", seconds]
    r = cli(
        *args,
        "--",
        "bash",
        "-c",
        'cd "$HOME" || exit 1; export PATH="$HOME/.local/bin:$PATH"; ' + cmd,
        stdin=data,
        timeout=int(seconds) + 35,
        raw=True,
    )
    if action == "detach":
        if r.returncode:
            sys.exit("House detach failed")
        return {"started": bool(json.loads(r.stdout)["pid"])}
    if action in ("prepare", "input") and r.returncode:
        sys.exit("House " + action + " failed")
    return {"ok": r.returncode == 0, "stdout": r.stdout}


if __name__ == "__main__":
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except Exception as e:
        sys.exit(f"House {sys.argv[1]} failed ({type(e).__name__})")
