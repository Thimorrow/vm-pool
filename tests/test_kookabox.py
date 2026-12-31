"""Offline tests for KookaBox. No network or local credentials required."""
import importlib.util
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location(
    "kookabox", Path(__file__).resolve().parents[1] / "docs/kookabox/driver.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)

BOX = "/boxes/a1b2c3d4e5f6"


def answer(code=0, stdout="", **extra):
    return dict(exit_code=code, stdout=stdout, stderr="", timed_out=False, **extra)


class KookaBoxTest(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(driver, "request")
        self.request = mocked.start()
        self.addCleanup(mocked.stop)
        cleared = patch.dict(os.environ)
        cleared.start()
        self.addCleanup(cleared.stop)
        for name in ("VM_POOL_KOOKABOX_CPU", "VM_POOL_KOOKABOX_MEMORY_MB"):
            os.environ.pop(name, None)
        self.box = dict(id="a1b2c3d4e5f6", metadata={"pool": "p", "job": "j"}, image=driver.IMAGE,
                        status="running", expires_at=1798761600, programs_saved=False)
        self.request.return_value = self.box

    def call(self, action, stdin="true", seconds="60"):
        with patch("sys.stdin", io.StringIO(stdin)):
            return driver.main(action, "kb_a1b2c3d4e5f6", "p", "j", seconds)

    def test_create_and_recover_without_second_create(self):
        self.assertEqual(self.call("create"), {"id": "kb_a1b2c3d4e5f6"})
        self.assertEqual(self.request.call_args.args[:2], ("POST", "/boxes"))
        data = self.request.call_args.args[2]
        self.assertEqual((data["sleep_after_seconds"], data["on_timeout"]), (3600, "stop"))
        self.assertTrue(data["private_previews"])
        self.assertNotIn("secrets", data)
        self.request.return_value = {"data": [self.box, dict(self.box, metadata={})]}
        self.assertEqual(self.call("find"), {"id": "kb_a1b2c3d4e5f6"})
        self.assertEqual(self.request.call_args.args, ("GET", "/boxes"))

    def test_size_can_be_chosen(self):
        os.environ.update(VM_POOL_KOOKABOX_CPU="2", VM_POOL_KOOKABOX_MEMORY_MB="4096")
        self.call("create")
        resources = self.request.call_args.args[2]["resources"]
        self.assertEqual((resources["cpu"], resources["memory_mb"]), (2, 4096))
        os.environ["VM_POOL_KOOKABOX_CPU"] = "many"
        with self.assertRaises(SystemExit):
            self.call("plan")

    def test_foreign_box(self):
        self.box["metadata"]["job"] = "other"
        with self.assertRaises(SystemExit):
            self.call("delete")
        self.request.assert_called_once_with("GET", BOX)

    def test_no_implicit_wake(self):
        for status in ("paused", "sleeping", "stopped"):
            self.box.update(status=status, programs_saved=status == "paused")
            self.assertEqual(self.call("state"), {"state": "archived", "until": ""})
            for action in ("exec", "detach", "input", "prepare", "extend"):
                with self.assertRaises(SystemExit):
                    self.call(action)
        self.assertEqual({call.args[0] for call in self.request.call_args_list}, {"GET"})

    def test_running_state_has_its_deadline(self):
        self.assertEqual(self.call("state"), {"state": "idle", "until": "2027-01-01T00:00:00Z"})

    def test_resume_and_start(self):
        for status, verb in (("paused", "resume"), ("sleeping", "start"), ("stopped", "start")):
            self.request.side_effect = [dict(self.box, status=status), self.box]
            self.call("resume")
            self.assertEqual(self.request.call_args.args, ("POST", f"{BOX}/{verb}"))

    def test_pause_without_saved_memory_stops(self):
        self.request.side_effect = [self.box, dict(self.box, status="paused", programs_saved=True)]
        self.call("pause")
        self.assertEqual(self.request.call_args.args, ("POST", BOX + "/pause"))
        self.request.side_effect = [self.box, dict(self.box, status="paused"), dict(self.box, status="stopped")]
        self.call("pause")
        self.assertEqual(self.request.call_args.args, ("POST", BOX + "/stop"))

    def test_failed_stop_is_repeated_by_the_next_state_check(self):
        unsaved = dict(self.box, status="paused")
        broken = HTTPError(driver.API, 502, "broken", {}, None)
        self.request.side_effect = [self.box, unsaved, broken]
        with self.assertRaises(HTTPError):
            self.call("pause")
        self.request.side_effect = [unsaved, broken]
        self.assertEqual(self.call("state")["state"], "stopping")
        self.request.side_effect = [unsaved, dict(self.box, status="stopped")]
        self.assertEqual(self.call("state")["state"], "archived")
        self.assertEqual(self.request.call_args.args, ("POST", BOX + "/stop"))

    def test_deleted(self):
        gone = HTTPError(driver.API, 404, "gone", {}, None)
        self.request.side_effect = [self.box, {}, gone]
        self.assertEqual(self.call("delete"), {})
        self.request.side_effect = gone
        self.assertEqual(self.call("state"), {"gone": True})

    def test_input_is_not_in_the_command(self):
        self.request.side_effect = [self.box, {"id": "prg_1"}, {}, {"status": "running"},
                                    {"status": "ended", "exit_code": 0}]
        with patch.object(driver.time, "sleep"):
            self.assertTrue(self.call("input", "cat >/dev/null\nONE_USE")["ok"])
        start, sent = (call.args[2] for call in self.request.call_args_list[1:3])
        self.assertNotIn("ONE_USE", start["command"])
        self.assertEqual(sent, {"data": "ONE_USE", "close": True})

    def test_output_and_exit_code(self):
        self.request.side_effect = [self.box, answer(3, "text")]
        self.assertEqual(self.call("exec"), {"ok": False, "stdout": "text"})

    def test_incomplete_results_are_refused(self):
        for reply, words in ((answer(124) | {"timed_out": True}, "60 s time limit"),
                             (answer(truncated=True), "dropped")):
            self.request.side_effect = [self.box, reply]
            with self.assertRaisesRegex(SystemExit, words):
                self.call("exec")

    def test_detached_start(self):
        self.request.side_effect = [self.box, answer()]
        self.assertEqual(self.call("detach"), {"started": True})
        self.assertIn("setsid nohup", self.request.call_args.args[2]["command"])


class ErrorInBodyTest(unittest.TestCase):
    def test_late_failure_is_an_error(self):
        os_key = patch.dict(os.environ, KOOKABOX_API_KEY="key")
        opener = patch.object(driver.urllib.request, "build_opener")
        with os_key, opener as build:
            response = build.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'   {"error": {"code": "x", "message": "it broke"}}'
            with self.assertRaisesRegex(SystemExit, "it broke"):
                driver.request("POST", "/boxes/a/exec", {})


if __name__ == "__main__":
    unittest.main()
