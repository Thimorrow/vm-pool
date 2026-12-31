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


def page(stdout, done, code=None, **extra):
    return dict(stdout=stdout, stderr="", out=len(stdout), err=0, done=done, exitCode=code, **extra)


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

    def test_free_create(self):
        self.box["egress"] = {"mode": "allowlist"}
        self.assertEqual(self.call("create-free"), {"id": "qr_sbx_abc123"})
        data=self.request.call_args.args[2]
        self.assertEqual(data["egress"]["mode"], "allowlist")
        self.assertIn("release-assets.githubusercontent.com",data["egress"]["allow"])
        self.assertNotIn("env",data)

    def test_shell_refuses_foreign_job(self):
        self.box["metadata"]["job"]="elsewhere"
        with self.assertRaises(SystemExit):
            self.call("shell")
        self.request.assert_called_once()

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
        self.answers(page("", done=True, code=0))
        with patch("sys.stdin", io.StringIO("cat >/dev/null\nONE_USE")):
            self.call("input")
        data = self.request.call_args_list[1].args[2]
        self.assertEqual(data["stdin"], "ONE_USE")
        self.assertNotIn("ONE_USE", data["cmd"])

    def answers(self, *pages, status="running"):
        self.request.side_effect = [self.box, {"status": status, "id": "exe_1"}, *pages]

    def command(self, action="exec", seconds="600"):
        with patch("sys.stdin", io.StringIO("true")):
            return driver.main(action, "qr_sbx_abc123", "p", "j", seconds)

    def test_output_is_read_to_the_end(self):
        self.answers(page("a" * 262144, done=False), page("tail", done=True, code=0),
                     page("", done=True, code=0))
        result = self.command()
        self.assertEqual(result, {"ok": True, "stdout": "a" * 262144 + "tail"})
        start = self.request.call_args_list[1].args[2]
        self.assertEqual((start["background"], start["timeoutMs"]), (True, 600000))
        self.assertIn("out=262144&", self.request.call_args_list[3].args[1])

    def test_time_limit_is_named(self):
        self.answers(page("", done=True, code=137, timedOut=True))
        with self.assertRaisesRegex(SystemExit, "600 s time limit"):
            self.command()

    def test_dropped_output_is_refused(self):
        self.answers(page("x", done=True, code=0, missed=5))
        with self.assertRaisesRegex(SystemExit, "dropped"):
            self.command()

    def test_held_start_is_not_reported_as_started(self):
        for action in ("detach", "exec"):
            self.answers(status="pending_approval")
            with self.assertRaisesRegex(SystemExit, "holds"):
                self.command(action)

    def test_detached_start(self):
        self.answers()
        self.assertEqual(self.command("detach"), {"started": True})
        self.assertNotIn("timeoutMs", self.request.call_args.args[2])


if __name__ == "__main__":
    unittest.main()
