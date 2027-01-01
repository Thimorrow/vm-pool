"""Run the production Devsky driver against a local, disposable shell."""

import importlib.util
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "devsky", Path(__file__).resolve().parents[2] / "docs/devsky/driver.py"
)
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
root = Path(os.environ["FAKE_ROOT"])


def fake(route, data=None):
    if route == "/sandboxes":
        if (root / "waiting").exists():
            return {"sandboxes": []}
        return {
            "sandboxes": [
                {
                    "name": "small-1",
                    "free": not (root / "paid").exists(),
                    "status": "running",
                    "size": "small",
                }
            ]
        }
    assert route == "/sandboxes/small-1/exec"
    command = data["command"].replace("/home/devsky", shlex.quote(str(root)))
    result = subprocess.run(
        ["/bin/sh", "-c", command],
        check=False,
        capture_output=True,
        text=True,
        cwd=root,
    )
    return {
        "exit_code": result.returncode,
        "name": "small-1",
        "output": result.stdout,
        "truncated": False,
    }


driver.api = fake
print(json.dumps(driver.run(*sys.argv[1:])))
