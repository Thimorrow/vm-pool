"""Quiet Robot Sandboxes API bridge. Commands and one-use input arrive on stdin."""
import json
import os
import re
import shlex
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.quietrobot.ai/api/v1"
TEMPLATE = "t3-code"
SESSION = 3600
FREE_NETWORK = {"mode":"allowlist","allow":[
    "github.com","api.github.com","release-assets.githubusercontent.com",
    "objects.githubusercontent.com","raw.githubusercontent.com","codeload.github.com",
    "registry.npmjs.org","pypi.org","files.pythonhosted.org"]}
ID = r"sbx_[a-z0-9]+"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api_key():
    key = os.getenv("QR_API_KEY")
    if not key:
        path = Path.home() / ".config/vm-pool/quietrobot.key"
        if not path.is_file() or path.is_symlink() or path.stat().st_mode & 0o077:
            sys.exit("Set QR_API_KEY or install ~/.config/vm-pool/quietrobot.key (0600)")
        key = path.read_text().strip()
    if not re.fullmatch(r"qr_[a-zA-Z0-9_]+", key):
        sys.exit("Invalid Quiet Robot key format")
    return key


def request(method, path, data=None, once=None, timeout=60):
    headers = {"Authorization": "Bearer " + api_key(), "User-Agent": "vm-pool"}
    if once:
        headers["Idempotency-Key"] = once
    if data is not None:
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data, headers, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
        return json.loads(response.read() or b"{}")


def deleted(box):
    return box["status"] == "stopped" and box.get("endReason") == "requested"


def find(pool, job):
    query = urllib.parse.urlencode([("metadata", "pool=" + pool), ("metadata", "job=" + job)])
    labels = {"pool": pool, "job": job}
    matches = [box for box in request("GET", "/sandboxes?" + query)["sandboxes"]
               if box.get("metadata") == labels and box.get("template") == TEMPLATE
               and not deleted(box)]
    if len(matches) > 1:
        sys.exit("Multiple matching Quiet Robot sandboxes")
    return {"id": "qr_" + matches[0]["id"]} if matches else {}


def create(pool, job, limited=False):
    # Saved (durable): the time limit pauses the sandbox instead of deleting it.
    data = dict(name="vm-pool-" + job, template=TEMPLATE, cpus=2, memoryMb=4096,
                timeoutSec=SESSION, durable=True, egress={"mode": "open"},
                metadata={"pool": pool, "job": job})
    if limited:
        data["egress"] = FREE_NETWORK
    box = request("POST", "/sandboxes", data, pool + "-" + job, timeout=200)
    if not re.fullmatch(ID, box["id"]):
        sys.exit("Unexpected Quiet Robot sandbox ID")
    if not limited and box["egress"]["mode"] != "open":
        request("DELETE", "/sandboxes/" + box["id"])
        sys.exit("Tailscale needs open outbound network; add a card to your Quiet Robot account")
    return {"id": "qr_" + box["id"]}


def wait_for(path, status):
    for _ in range(90):
        if request("GET", path)["status"] == status:
            return
        time.sleep(1)
    sys.exit("Quiet Robot state change not confirmed")


def state_of(box):
    if deleted(box):
        return {"gone": True}
    names = {"running": "idle", "paused": "archived", "pausing": "stopping"}
    # A paused sandbox has no running time to report.
    until = box.get("deadlineAt") if box["status"] == "running" else ""
    return {"state": names.get(box["status"], box["status"]), "until": until or ""}


def delete(path):
    request("DELETE", path, timeout=200)
    for _ in range(40):
        try:
            if deleted(request("GET", path)):
                return {}
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return {}
            raise
        time.sleep(1)
    sys.exit("Quiet Robot deletion not confirmed")


def resume(path, status):
    if status != "running":
        if status == "pausing":
            wait_for(path, "paused")
        if status == "stopped":
            # A saved sandbox whose machine stopped wakes on its next command.
            request("POST", path + "/exec", {"cmd": "true"}, timeout=200)
        else:
            request("POST", path + "/resume", timeout=200)
        wait_for(path, "running")
    # A full session again, counted from now.
    request("POST", path + "/timeout", {"timeoutSec": SESSION})
    return {}


def pause(path, status):
    if status != "paused":
        request("POST", path + "/pause", timeout=200)
        wait_for(path, "paused")
    return {}


def follow(execution, seconds):
    # A plain run keeps only the first 64 KB of output. A background run keeps it all
    # (up to 2 MB unread), handed out in pages.
    limit = time.monotonic() + seconds + 30
    url = "/executions/" + execution + "/output?out={out}&err={err}&wait=25000"
    text = {"stdout": "", "stderr": ""}
    seen = {"out": 0, "err": 0}
    while time.monotonic() < limit:
        page = request("GET", url.format(**seen))
        if page.get("missed"):
            sys.exit("Quiet Robot dropped part of the command output")
        for name in text:
            text[name] += page.get(name) or ""
        seen = {name: page[name] for name in seen}
        if page["done"] and not (page.get("stdout") or page.get("stderr")):
            return page, text
    sys.exit("Quiet Robot command did not finish in time")


def run(path, command, seconds, detach=False, **extra):
    data = {"cmd": 'cd "$HOME" && export PATH="$HOME/.local/bin:$PATH" && ' + command,
            "background": True, **extra}
    if not detach:
        data["timeoutMs"] = max(1, seconds) * 1000
    started = request("POST", path + "/exec", data)
    if started["status"] == "pending_approval":
        sys.exit("An approval rule of your organization holds this command")
    if detach:
        return {"started": bool(started["id"])}
    end, text = follow(started["id"], seconds)
    if end.get("timedOut"):
        sys.exit(f"Quiet Robot stopped the command at its {seconds} s time limit")
    if end.get("exitCode") is None:
        sys.exit(f"Quiet Robot command ended without a result ({end.get('endReason')})")
    return {"ok": end["exitCode"] == 0, **text}


def command_action(action, path, seconds):
    command = sys.stdin.read()
    if action == "detach":
        return run(path, "bash -c " + shlex.quote(command), seconds, detach=True)
    extra = {}
    if action in ("prepare", "prepare-free"):
        command = Path(__file__).with_name("setup.sh").read_text()
        command = "bash -c " + shlex.quote(command) + " setup " + action
    if action == "input":
        # The key goes on stdin, which the API does not keep in the command's record.
        command, extra["stdin"] = command.split("\n", 1)
    result = run(path, command, seconds, **extra)
    if action in ("prepare", "prepare-free", "input") and not result["ok"]:
        if action in ("prepare", "prepare-free"):
            print(result["stderr"][-400:], file=sys.stderr)
        sys.exit("Quiet Robot " + action + " failed")
    return {"ok": result["ok"], "stdout": result["stdout"]}


def main(action, ref, pool, job, seconds):
    if action == "plan":
        request("GET", "/sandboxes?limit=1")
        return {}
    if action == "find":
        return find(pool, job)
    if action == "create-free":
        return create(pool, job, limited=True)
    if action == "create":
        return create(pool, job)
    if not re.fullmatch("qr_" + ID, ref):
        sys.exit("Invalid Quiet Robot sandbox ID")
    sid = ref[3:]
    path = "/sandboxes/" + sid
    try:
        box = request("GET", path)
    except urllib.error.HTTPError as error:
        if error.code == 404 and action == "state":
            return {"gone": True}
        raise
    if box["id"] != sid or box["template"] != TEMPLATE or (
            pool and box["metadata"] != {"pool": pool, "job": job}):
        sys.exit("Quiet Robot ownership check failed")
    if action == "state":
        return state_of(box)
    if action == "delete":
        return delete(path)
    if action == "resume":
        return resume(path, box["status"])
    if action == "pause":
        return pause(path, box["status"])
    if action == "extend":
        request("POST", path + "/timeout", {"timeoutSec": SESSION})
        return {}
    # A command would wake a paused sandbox and start billing it.
    if box["status"] != "running":
        sys.exit("Quiet Robot sandbox is not running")
    if action == "shell":
        result = run(path, "bash -c " + shlex.quote(sys.stdin.read()), int(seconds))
        return result
    return command_action(action, path, int(seconds))


if __name__ == "__main__":
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except urllib.error.HTTPError as exc:
        detail = ""
        if exc.code == 403 and sys.argv[1] in ("create", "create-free"):
            try:
                payload = json.loads(exc.read(4096))
                err = payload.get("error", payload)
                msg = err.get("message", "") if isinstance(err, dict) else payload.get("message", err)
                if isinstance(msg, str):
                    detail = ": " + re.sub(r"qr_\w+", "[redacted]", " ".join(msg.split()))[:250]
            except (ValueError, AttributeError, OSError):
                pass
        sys.exit(f"Quiet Robot {sys.argv[1]} HTTP {exc.code}{detail}")
    except Exception as exc:
        sys.exit(f"Quiet Robot {sys.argv[1]} failed ({type(exc).__name__})")
