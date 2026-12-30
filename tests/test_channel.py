"""Exercise the local channel client without a cloud account or a network listener."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest

CLIENT = Path(__file__).resolve().parents[1] / "docs/channel/channel.cjs"


@unittest.skipUnless(shutil.which("node"), "requires node")
class ChannelTest(unittest.TestCase):
    def test_client(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root, socket.socket(socket.AF_UNIX) as server:
            job = "job-0123456789abcdef"
            directory = Path(root, "boat-pool/jobs", job)
            directory.mkdir(mode=0o700, parents=True)
            server.bind(str(directory / "worker.sock"))
            server.listen()
            server.settimeout(5)
            requests = []

            def respond():
                for _ in range(2):
                    with server.accept()[0] as client:
                        requests.append(client.makefile("rb").read())
                        client.sendall(b'{"ready":true,"count":3}')

            thread = threading.Thread(target=respond)
            thread.start()
            for verb, arg in [("status", ""), ("read", "524288")]:
                result = subprocess.run(["node", CLIENT, verb, job, arg, arg],
                                        env={**os.environ, "XDG_STATE_HOME": root},
                                        timeout=5, capture_output=True, check=True)
                self.assertEqual(json.loads(result.stdout), {"ready": True, "count": 3})
            thread.join(6)
            self.assertEqual(requests, [b"status", b"read 524288"])
