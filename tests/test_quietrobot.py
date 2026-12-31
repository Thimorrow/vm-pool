"""Offline tests for Quiet Robot. No network or local credentials required."""
import importlib.util
import io
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location(
    "quietrobot", Path(__file__).resolve().parents[1] / "docs/quietrobot/driver.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class QuietRobotTest(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(driver, "request")
        self.request = mocked.start()
        self.addCleanup(mocked.stop)
        self.box = dict(id="sbx_abc123", metadata={"pool": "p", "job": "j"},
                        template=driver.TEMPLATE, status="running", endReason=None,
                        egress={"mode": "open"}, deadlineAt="2027-01-01T00:00:00.000Z")
        self.request.return_value = self.box

    def call(self, action):
        return driver.main(action, "qr_sbx_abc123", "p", "j", "60")

    def test_create_and_recover_without_second_create(self):
        self.assertEqual(self.call("create"), {"id": "qr_sbx_abc123"})
        self.assertEqual(self.request.call_args.args[:2], ("POST", "/sandboxes"))
        data, once = self.request.call_args.args[2:4]
        self.assertEqual(once, "p-j")
        self.assertEqual((data["durable"], data["timeoutSec"]), (True, 3600))
        self.assertNotIn("env", data)
        self.request.return_value = {"sandboxes": [self.box]}
        self.assertEqual(self.call("find"), {"id": "qr_sbx_abc123"})
        self.box.update(status="stopped", endReason="requested")
        self.assertEqual(self.call("find"), {})

    def test_restricted_network_is_refused(self):
        self.box["egress"] = {"mode": "allowlist"}
        with self.assertRaises(SystemExit):
            self.call("create")
        self.request.assert_called_with("DELETE", "/sandboxes/sbx_abc123")

    def test_foreign_box(self):
        self.box["metadata"]["job"] = "other"
        with self.assertRaises(SystemExit):
            self.call("delete")
        self.request.assert_called_once_with("GET", "/sandboxes/sbx_abc123")

    def test_no_implicit_wake(self):
        self.box["status"] = "paused"
        self.assertEqual(self.call("state"), {"state": "archived", "until": ""})
        with self.assertRaises(SystemExit):
            self.call("exec")
        self.assertEqual(self.request.call_count, 2)

    def test_resume_starts_a_new_session(self):
        self.request.side_effect = [dict(self.box, status="paused"), {}, self.box, self.box]
        self.call("resume")
        self.assertEqual(self.request.call_args.args,
                         ("POST", "/sandboxes/sbx_abc123/timeout", {"timeoutSec": 3600}))

    def test_deleted(self):
        self.box.update(status="stopped", endReason="requested")
        self.assertEqual(self.call("state"), {"gone": True})
        self.request.side_effect = HTTPError(driver.API, 404, "gone", {}, None)
        self.assertEqual(self.call("state"), {"gone": True})

    def test_input_is_stdin(self):
        self.request.side_effect = [self.box, {"status": "completed", "exitCode": 0}]
        with patch("sys.stdin", io.StringIO("cat >/dev/null\nONE_USE")):
            self.call("input")
        data = self.request.call_args.args[2]
        self.assertEqual(data["stdin"], "ONE_USE")
        self.assertNotIn("ONE_USE", data["cmd"])

    def test_long_command_is_followed(self):
        running = {"status": "running", "id": "exe_1", "exitCode": None}
        done = {"status": "completed", "id": "exe_1", "exitCode": 0, "stdout": "ok"}
        self.request.side_effect = [self.box, running, done]
        with patch("sys.stdin", io.StringIO("sleep 100")), patch.object(driver.time, "sleep"):
            self.assertEqual(self.call("exec"), {"ok": True, "stdout": "ok"})
        self.request.assert_called_with("GET", "/executions/exe_1")


if __name__ == "__main__":
    unittest.main()
