"""KookaBox API bridge. Commands and one-use input arrive on stdin."""
import json
import os
import re
import shlex
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.kookabox.dev/v1"
IMAGE = "coding-agents"
# A box that everyone forgot stops after this long. A sweep extends busy ones.
SESSION = 4 * 3600
# The longest a free account may choose. Commands count as use, so a sweep sends one to a busy worker.
SLEEP = 3600
ID = r"[a-f0-9]{6,64}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api_key():
    key = os.getenv("KOOKABOX_API_KEY")
    if not key:
        path = Path.home() / ".config/vm-pool/kookabox.key"
        if not path.is_file() or path.is_symlink() or path.stat().st_mode & 0o077:
            sys.exit("Set KOOKABOX_API_KEY or install ~/.config/vm-pool/kookabox.key (0600)")
        key = path.read_text().strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
        sys.exit("Invalid KookaBox key format")
    return key


def request(method, path, data=None, timeout=60):
    headers = {"Authorization": "Bearer " + api_key(), "User-Agent": "vm-pool"}
    if data is not None:
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data, headers, method=method)
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
        reply = json.loads(response.read() or b"{}")
    # A long command answers 200 before it ends, so a later failure is in the body.
    if "error" in reply:
        sys.exit("KookaBox: " + message(reply))
    return reply


def message(reply):
    error = reply.get("error") if isinstance(reply, dict) else None
    text = error.get("message") if isinstance(error, dict) else None
    return " ".join(text.split())[:250] if isinstance(text, str) else "unknown error"


def size():
    """The free size, unless the controller asks for another one."""
    result = {"cpu": 1, "memory_mb": 2048}
    for name, variable in (("cpu", "VM_POOL_KOOKABOX_CPU"), ("memory_mb", "VM_POOL_KOOKABOX_MEMORY_MB")):
        text = os.getenv(variable)
        if text:
            if not re.fullmatch(r"[1-9][0-9]{0,5}", text):
                sys.exit(variable + " must be a whole number")
            result[name] = int(text)
    return result


def find(pool, job):
    labels = {"pool": pool, "job": job}
    matches = [box for box in request("GET", "/boxes")["data"]
               if box["metadata"] == labels and box["image"] == IMAGE]
    if len(matches) > 1:
        sys.exit("Multiple matching KookaBox boxes")
    return {"id": "kb_" + matches[0]["id"]} if matches else {}


def create(pool, job):
    box = request("POST", "/boxes", dict(
        name="vm-pool-" + job, image=IMAGE, resources={**size(), "disk_mb": 2560},
        metadata={"pool": pool, "job": job}, private_previews=True,
        sleep_after_seconds=SLEEP, timeout_seconds=SESSION, on_timeout="stop"), timeout=200)
    if not re.fullmatch(ID, box["id"]):
        sys.exit("Unexpected KookaBox box ID")
    return {"id": "kb_" + box["id"]}


def unsaved(box):
    # No room to save the memory: such a box is billed like a running one. Keep the files only.
    return box["status"] == "paused" and not box.get("programs_saved")


def state_of(path, box):
    if unsaved(box):
        # A pause whose stop failed. Finish it here, because every sweep asks for the state.
        try:
            box = request("POST", path + "/stop", timeout=50)
        except (SystemExit, OSError):
            return {"state": "stopping", "until": ""}
    names = {"running": "idle", "paused": "archived", "sleeping": "archived", "stopped": "archived"}
    until = ""
    # The time limit stands still while a box is off.
    if box["status"] == "running" and box.get("expires_at"):
        until = datetime.fromtimestamp(box["expires_at"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"state": names.get(box["status"], box["status"]), "until": until}


def resume(path, status):
    if status == "running":
        return extend(path)
    # Both give the box its full time again.
    box = request("POST", path + ("/resume" if status == "paused" else "/start"), timeout=200)
    if box["status"] != "running":
        sys.exit("KookaBox resume not confirmed")
    return {}


def pause(path, box):
    if box["status"] == "running":
        box = request("POST", path + "/pause", timeout=200)
    if unsaved(box):
        box = request("POST", path + "/stop", timeout=200)
    if box["status"] not in ("paused", "sleeping", "stopped"):
        sys.exit("KookaBox pause not confirmed")
    return {}


def extend(path):
    request("POST", path + "/timeout", {"timeout_seconds": SESSION, "on_timeout": "stop"})
    return {}


def delete(path):
    request("DELETE", path, timeout=200)
    try:
        request("GET", path)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return {}
        raise
    sys.exit("KookaBox deletion not confirmed")


def in_home(command):
    return 'cd "$HOME" && export PATH="$HOME/.local/bin:$PATH" && ' + command


def run(path, command, seconds):
    seconds = min(max(1, seconds), 900)
    reply = request("POST", path + "/exec", {"command": in_home(command), "timeout_seconds": seconds}, seconds + 45)
    if reply["timed_out"]:
        sys.exit(f"KookaBox stopped the command at its {seconds} s time limit")
    if reply.get("truncated"):
        sys.exit("KookaBox dropped part of the command output")
    return {"ok": reply["exit_code"] == 0, "stdout": reply["stdout"], "stderr": reply["stderr"]}


def detach(path, command):
    # Not a KookaBox program: those are kept and listed, and take at most 8 KB.
    inner = shlex.quote(command)
    return {"started": run(path, f"{{ setsid nohup bash -c {inner} >/dev/null 2>&1 </dev/null & }}", 60)["ok"]}


def feed(path, command, text, seconds):
    # exec has no stdin, but a program does. Its input is not kept with its command.
    program = request("POST", path + "/programs", {
        "command": in_home("bash -c " + shlex.quote(command)), "stdin": True, "timeout_seconds": seconds})
    url = path + "/programs/" + program["id"]
    request("POST", url + "/input", {"data": text, "close": True})
    limit = time.monotonic() + seconds + 10
    while time.monotonic() < limit:
        program = request("GET", url)
        if program["status"] == "ended":
            return {"ok": program["exit_code"] == 0, "stdout": ""}
        time.sleep(1)
    sys.exit("KookaBox command did not finish in time")


def command_action(action, path, seconds):
    if action == "prepare":
        command = "bash -c " + shlex.quote(Path(__file__).with_name("setup.sh").read_text())
        result = run(path, command, seconds)
        if not result["ok"]:
            sys.exit("KookaBox prepare failed: " + result["stderr"][-400:])
        return {"ok": True, "stdout": ""}
    command = sys.stdin.read()
    if action == "detach":
        return detach(path, command)
    if action == "input":
        command, text = command.split("\n", 1)
        result = feed(path, command, text, seconds)
        if not result["ok"]:
            sys.exit("KookaBox input failed")
        return result
    if action != "exec":
        sys.exit("Unknown KookaBox action")
    result = run(path, command, seconds)
    return {"ok": result["ok"], "stdout": result["stdout"]}


def main(action, ref, pool, job, seconds):
    if action == "plan":
        size()
        request("GET", "/boxes")
        return {}
    if action == "find":
        return find(pool, job)
    if action == "create":
        return create(pool, job)
    if not re.fullmatch("kb_" + ID, ref):
        sys.exit("Invalid KookaBox box ID")
    path = "/boxes/" + ref[3:]
    try:
        box = request("GET", path)
    except urllib.error.HTTPError as error:
        if error.code == 404 and action == "state":
            return {"gone": True}
        raise
    if box["id"] != ref[3:] or box["image"] != IMAGE or (
            pool and box["metadata"] != {"pool": pool, "job": job}):
        sys.exit("KookaBox ownership check failed")
    if action == "state":
        return state_of(path, box)
    if action == "delete":
        return delete(path)
    if action == "resume":
        return resume(path, box["status"])
    if action == "pause":
        return pause(path, box)
    # A command would wake a sleeping box and start billing it.
    if box["status"] != "running":
        sys.exit("KookaBox box is not running")
    if action == "extend":
        return extend(path)
    return command_action(action, path, int(seconds))


if __name__ == "__main__":
    try:
        print(json.dumps(main(*sys.argv[1:])))
    except urllib.error.HTTPError as exc:
        try:
            detail = message(json.loads(exc.read(4096)))
        except (ValueError, OSError):
            detail = "no details"
        sys.exit(f"KookaBox {sys.argv[1]} HTTP {exc.code}: {detail}")
    except Exception as exc:
        sys.exit(f"KookaBox {sys.argv[1]} failed ({type(exc).__name__})")
