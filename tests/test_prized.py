"""Offline tests for Prized. No network or local credentials required."""
import importlib.util
import io
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location("prized", Path(__file__).resolve().parents[1] / "docs/prized/driver.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class PrizedTest(unittest.TestCase):
    def setUp(self):
        mocked = patch.object(driver, "request")
        self.request = mocked.start()
        self.addCleanup(mocked.stop)
        self.box = dict(id="sbx_123", labels={"pool": "p", "job": "j"},
                        template=driver.TEMPLATE, state="running",
                        toolboxBase="https://term.prized.dev/v1/sandbox/sbx_123")
        self.request.return_value = {"sandbox": self.box}

    def call(self, action):
        return driver.main(action, "pz_sbx_123", "p", "j", "60")

    def test_create_and_recover_without_second_create(self):
        self.assertEqual(self.call("create"), {"id": "pz_sbx_123"})
        method, url, data, key = self.request.call_args.args
        self.assertEqual((method, url, key), ("POST", driver.API, "p-j"))
        self.assertEqual((data["autoPauseMin"], data["maxRuntimeMin"]), (15, 60))
        self.assertNotIn("envVars", data)
        self.request.return_value = {"sandboxes": [self.box]}
        self.assertEqual(self.call("find"), {"id": "pz_sbx_123"})
        self.request.assert_called_with("GET", driver.API)
        self.request.return_value = {"sandboxes": []}
        self.assertEqual(self.call("find"), {})
        self.request.assert_called_with("GET", driver.API)

    def test_foreign_box(self):
        self.box["labels"]["job"] = "other"
        with self.assertRaises(SystemExit):
            self.call("delete")
        self.request.assert_called_once_with("GET", driver.API + "/sbx_123")

    def test_untrusted_edge(self):
        self.box["toolboxBase"] = "https://term.prized.dev.example.org/v1/sandbox/sbx_123"
        with self.assertRaises(SystemExit):
            self.call("exec")
        self.assertEqual(self.request.call_count, 1)

    def test_no_implicit_wake(self):
        self.box["state"] = "paused"
        self.assertEqual(self.call("state")["state"], "archived")
        with self.assertRaises(SystemExit):
            self.call("exec")
        self.assertEqual(self.request.call_count, 2)

    def test_deleted(self):
        self.request.side_effect = HTTPError(driver.API, 404, "gone", {}, None)
        self.assertEqual(self.call("state"), {"gone": True})

    def test_input_is_a_file(self):
        self.request.side_effect = [{"sandbox": self.box}, {}, {"exitCode": 0}]
        with patch("sys.stdin", io.StringIO("cat >/dev/null\nONE_USE")):
            self.call("input")
        self.assertEqual(self.request.call_args_list[1].args[2], b"ONE_USE")
        self.assertNotIn("ONE_USE", str(self.request.call_args))
