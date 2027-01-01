"""Use only the account's existing free instance. Never start, resize, or stop a VM."""

import json
import re
import shlex
import sys
import urllib.error
import urllib.request
from pathlib import Path


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api(route, data=None):
    f = Path.home() / ".config/vm-pool/devsky.key"
    if not f.is_file() or f.is_symlink() or f.stat().st_mode & 0o077:
        sys.exit("Devsky key missing or not private")
    req = urllib.request.Request(
        "https://devsky.cloud/api/agent" + route,
        None if data is None else json.dumps(data).encode(),
        {
            "User-Agent": "vm-pool Devsky adapter",
            "Authorization": "Bearer " + f.read_text().strip(),
            "Content-Type": "application/json",
        },
    )
    with urllib.request.build_opener(NoRedirect).open(req, timeout=307) as r:
        return json.load(r)


def run(action, ref, pool, job, seconds):
    boxes = [
        b
        for b in api("/sandboxes")["sandboxes"]
        if b.get("free") is True
        and b.get("status") == "running"
        and b.get("size") == "small"
    ]
    if not boxes and action == "state":
        return {"gone": True}
    if len(boxes) != 1:
        sys.exit(
            "Expected one running free Devsky small VM. Check the queue in your dashboard."
        )
    name = boxes[0]["name"]
    if not re.fullmatch("[a-zA-Z0-9_-]+", name):
        sys.exit("Invalid VM name")
    if action == "plan":
        return {"id": "devsky_" + name}
    if ref != "devsky_" + name:
        if action == "state":
            return {"gone": True}
        sys.exit("VM changed")
    if action == "state":
        return {"state": "idle"}
    if not re.fullmatch("job-[0-9a-f]{16}", job) or not re.fullmatch(
        "pool-[0-9a-f]{16}", pool
    ):
        sys.exit("Invalid job")
    root = "/home/devsky/.vm-pool/" + pool + "/" + job
    work = root + "/scratch"

    def cmd(body, check=True):
        if len(body.encode()) > 7700:
            sys.exit("Command too long for Devsky")
        r = api("/sandboxes/" + name + "/exec", {"command": body})
        if r.get("truncated") or r.get("exit_code") is None or r.get("name") != name:
            sys.exit("Incomplete command result")
        if check and r["exit_code"] != 0:
            sys.exit("Devsky " + action + " failed: " + str(r["exit_code"]))
        return r

    if action in ("checkout", "verify"):
        s = (
            "set -eu; umask 077; command -v git >/dev/null; mkdir -p "
            + root
            + "; cd "
            + root
            + "; "
        )
        s += (
            "if [ ! -e marker ]; then mkdir scratch; git init -q scratch; echo "
            + job
            + ' > marker; fi; test "$(cat marker)" = '
            + job
            + "; test -d scratch/.git"
        )
        if action == "verify":
            s = (
                "cd "
                + root
                + ' && test "$(cat marker)" = '
                + job
                + " && test -d scratch/.git"
            )
        cmd(s)
        return {
            "checkout": work,
            "state": root,
            "base": "4b825dc642cb6eb9a060e54bf8d69288fbee4904",
        }
    prefix = (
        "cd "
        + work
        + ' && test "$(cat ../marker)" = '
        + job
        + " && test -d .git || exit 1; "
    )
    if action == "shell":
        r = cmd(prefix + "sh -c " + shlex.quote(sys.stdin.read()), False)
        return {
            "ok": r["exit_code"] == 0,
            "stdout": r["output"],
            "exitCode": r["exit_code"],
        }
    if action == "activity":
        r = cmd(
            'for d in /proc/[0-9]*/cwd; do case "$(readlink "$d" 2>/dev/null)" in '
            + work
            + "|"
            + work
            + "/*) echo busy; break;; esac; done"
        )
        return {"busy": bool(r["output"].strip())}
    if action == "patch":
        r = cmd(
            prefix
            + """set -eu; umask 077; export GIT_INDEX_FILE="$PWD/../index"
git read-tree --empty
git add -A -- .
git diff --cached --binary --full-index --no-ext-diff --no-textconv 4b825dc642cb6eb9a060e54bf8d69288fbee4904 > ../pending
mv ../pending ../patch
sha256sum ../patch
wc -c < ../patch"""
        )
        digest, _, size = r["output"].split()
        return {"sha256": digest, "size": int(size)}
    if action == "read":
        offset = int(sys.stdin.read())
        if offset < 0 or offset % 98304:
            sys.exit("Invalid offset")
        r = cmd(
            prefix
            + f"dd if=../patch bs=98304 skip={offset // 98304} count=1 2>/dev/null | base64"
        )
        return {"data": "".join(r["output"].split())}
    sys.exit("Unknown action")


if __name__ == "__main__":
    try:
        print(json.dumps(run(*sys.argv[1:])))
    except urllib.error.HTTPError as e:
        sys.exit("Devsky HTTP " + str(e.code))
    except (OSError, ValueError, TypeError, KeyError) as e:
        sys.exit("Devsky " + type(e).__name__)
