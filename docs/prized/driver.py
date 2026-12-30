"""Prized sandbox API bridge. Commands and one-use input arrive on stdin."""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.prized.dev/api/v1/sandboxes"
TEMPLATE = "prized-agent-v2"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(method, url, data=None, once=None, timeout=60):
    path = Path.home() / ".config/vm-pool/prized.key"
    key = os.getenv("PRIZED_API_KEY")
    if not key:
        if not path.is_file() or path.is_symlink() or path.stat().st_mode & 0o077:
            sys.exit("Set PRIZED_API_KEY or install ~/.config/vm-pool/prized.key (0600)")
        key = path.read_text().strip()
    if not re.fullmatch(r"dcp_[a-zA-Z0-9_-]+", key):
        sys.exit("Invalid Prized key format")
    headers = {"Authorization": "Bearer " + key}
    if once:
        headers["Idempotency-Key"] = once
    if data is not None and not isinstance(data, bytes):
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data, headers, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
        return json.loads(response.read() or b"{}")


def main(action, ref, pool, job, seconds):
    if action == "plan":
        request("GET", API)
        return {}
    labels = {"pool": pool, "job": job}
    if action == "find":
        matches = [box for box in request("GET", API)["sandboxes"]
                   if box.get("labels") == labels and box.get("template") == TEMPLATE]
        if len(matches) > 1:
            sys.exit("Multiple matching Prized sandboxes")
        return {"id": "pz_" + matches[0]["id"]} if matches else {}
    if action == "create":
        data = dict(template=TEMPLATE, labels=labels, autoPauseMin=15, maxRuntimeMin=60,
                    resources=dict(vcpu=2, memoryMb=4096))
        box = request("POST", API, data, pool + "-" + job)["sandbox"]
        if not re.fullmatch(r"sbx_[a-zA-Z0-9_]+", box["id"]):
            sys.exit("Unexpected Prized sandbox ID")
        return {"id": "pz_" + box["id"]}
    if not re.fullmatch(r"pz_sbx_[a-zA-Z0-9_]+", ref):
        sys.exit("Invalid Prized sandbox ID")
    sid = ref[3:]
    url = API + "/" + sid
    try:
        box = request("GET", url)["sandbox"]
    except urllib.error.HTTPError as error:
        if error.code == 404 and action == "state":
            return {"gone": True}
        raise
    if box["id"] != sid or box["template"] != TEMPLATE or (pool and box["labels"] != labels):
        sys.exit("Prized ownership check failed")
    state = box["state"]
    if action == "state":
        return {"state": {"running": "idle", "paused": "archived"}.get(state, state),
                "until": box.get("expiresAt") or ""}
    if action == "delete":
        request("DELETE", url)
        for _ in range(40):
            time.sleep(1)
            try:
                request("GET", url)
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    return {}
                raise
        sys.exit("Prized deletion not confirmed")
    if action in ("resume", "pause"):
        target = "running" if action == "resume" else "paused"
        if state != target:
            request("POST", url + "/" + action + "?wait=" + target)
            for _ in range(35):
                if request("GET", url)["sandbox"]["state"] == target:
                    return {}
                time.sleep(1)
            sys.exit("Prized state change not confirmed")
        return {}
    if state != "running":
        sys.exit("Prized sandbox is not running")
    edge = box["toolboxBase"].rstrip("/")
    if not re.fullmatch(r"https://term\.prized\.dev/v1/sandbox/" + sid, edge):
        sys.exit("Unexpected Prized toolbox URL")
    command = sys.stdin.read()
    if action == "prepare":
        command = Path(__file__).with_name("setup.sh").read_text()
    if action == "input":
        command, key = command.split("\n", 1)
        path = "/home/prized/.vm-pool-key-" + os.urandom(12).hex()
        request("POST", edge + "/files/upload?path=" + path, key.encode())
        command = "trap 'rm -f " + path + "' EXIT; ( " + command + " ) < " + path
    route = "start" if action == "detach" else "execute"
    data = {"command": 'cd "$HOME" && export PATH="$HOME/.local/bin:$PATH" && ' + command}
    if route == "execute":
        data["timeout"] = min(int(seconds), 3600)
    result = request("POST", edge + "/process/" + route, data, timeout=int(seconds)+20)
    if route == "start":
        return {"started": bool(result["process"]["processId"])}
    if action in ("prepare", "input") and result["exitCode"] != 0:
        if action == "prepare":
            print(result.get("stderr", "")[-400:], file=sys.stderr)
        sys.exit("Prized " + action + " failed")
    return {"ok": result["exitCode"] == 0, "stdout": result.get("stdout", "")}


if __name__ == "__main__":
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except urllib.error.HTTPError as exc:
        sys.exit(f"Prized {sys.argv[1]} HTTP {exc.code}")
    except Exception as exc:
        sys.exit(f"Prized {sys.argv[1]} failed ({type(exc).__name__})")
