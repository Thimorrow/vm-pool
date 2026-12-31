"""Use the local worker fixture to exercise the controller's KookaBox paths."""
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

action, name, pool, job, seconds = sys.argv[1:]
root = Path(os.environ["FAKE_ROOT"])
boat = Path(__file__).with_name("boat")


def reply(**data):
    print(json.dumps(data))
    raise SystemExit


if action in ("plan", "prepare"):
    reply()
if action == "create":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    name = f"kb_{port}"
    home = root / name
    (home / ".local/bin").mkdir(parents=True)
    (home / ".local/bin/t3").symlink_to(boat.with_name("worker-t3"))
    (home / "box.json").write_text(json.dumps(dict(id=name, state="ready", port=port)))
    reply(id=name)
box = root / name / "box.json"
if action == "state":
    reply(state=json.loads(box.read_text())["state"], until=(root / "expiry").read_text() if (root / "expiry").exists() else "")
if action == "resume":
    subprocess.run([boat, "--json", "--no-update", "resume", name], check=True, stdout=subprocess.PIPE)
    reply()
if action == "extend":
    (root / "extended").write_text(name)
    reply()
if action == "delete":
    box.unlink()
    reply()
if action == "pause":
    subprocess.run([boat, "--json", "--no-update", "stop", name], check=True, stdout=subprocess.PIPE)
    reply()
assert action in ("exec", "detach", "input")
command = sys.stdin.read()
if action == "exec" and command == "true":
    if (root / "asleep").exists():
        sys.exit("KookaBox box is not running")
    (root / "kept-awake").write_text(name)
if action == "input":
    command, key = command.split("\n", 1)
    command = f"printf %s '{key}' | ( {command} )"
args = [boat, "--json", "--no-update", "exec"]
if action == "detach":
    args.append("--detach")
data = json.loads(subprocess.run([*args, name, command], capture_output=True, text=True).stdout)
if "error" in data or data.get("ok") is False:
    sys.exit(f"KookaBox {action} failed: {data.get('error')}")
reply(ok=data.get("exitCode") == 0, stdout=data.get("stdout", ""), started="processId" in data)
