from pathlib import Path
import unittest
from unittest.mock import patch
import importlib.util

spec = importlib.util.spec_from_file_location(
    "house", Path(__file__).resolve().parents[1] / "docs/house/driver.py"
)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class House(unittest.TestCase):
    def setUp(self):
        self.pool = "pool-abc"
        self.job = "job-456"
        self.addr = d.address(self.pool, self.job)
        self.row = dict(
            id=self.addr,
            uid="hse_aabbcc",
            state="ready",
            size="small",
            created_at="2026-12-30T00:00:00Z",
        )
        self.ref = d.validate(self.row, self.addr)

    def call(self, op):
        return d.main(op, self.ref, self.pool, self.job, "60")

    def test_pause_resume(self):
        with (
            patch.object(
                d, "info", side_effect=[self.row, dict(self.row, state="stopped")]
            ),
            patch.object(d, "cli") as c,
            patch.object(d.time, "sleep"),
        ):
            self.call("pause")
            c.assert_called_once_with("stop", self.addr, "--json")
        with (
            patch.object(
                d, "info", side_effect=[dict(self.row, state="stopped"), self.row]
            ),
            patch.object(d, "cli") as c,
            patch.object(d.time, "sleep"),
            patch.object(d, "budget", return_value=["--included-start-only"]),
        ):
            self.call("resume")
            c.assert_called_once_with(
                "resume", self.addr, "--included-start-only", "--json", timeout=150
            )

    def test_changed_uid(self):
        with (
            patch.object(d, "info", return_value=dict(self.row, uid="hse_other")),
            patch.object(d, "cli") as c,
        ):
            for op in ["pause", "delete", "exec", "resume", "state", "prepare"]:
                with self.assertRaises(SystemExit):
                    self.call(op)
            c.assert_not_called()

    def test_protected_delete(self):
        with (
            patch.object(d, "info", side_effect=[self.row, None]),
            patch.object(d, "cli") as c,
            patch.object(d.time, "sleep"),
        ):
            self.call("delete")
            c.assert_called_once_with(
                "delete",
                self.addr,
                "--yes",
                "--expect-created-at",
                self.row["created_at"],
                "--json",
            )

    def test_credit(self):
        free = dict(
            free_seconds_left=7200,
            eligible_sizes=["small"],
            running=0,
            running_slots_left=1,
        )
        for change in [
            dict(free_seconds_left=0),
            dict(trialing=True),
            dict(plan="20"),
            dict(running=1),
            dict(running_slots_left=0),
            dict(eligible_sizes=[]),
        ]:
            with (
                patch.object(d, "cli", return_value=dict(free, **change)),
                self.assertRaises(SystemExit),
            ):
                d.budget()
        with patch.object(d, "cli", return_value=dict(free, free_seconds_left=700)):
            self.assertEqual(
                d.budget(), ["--included-start-only", "--ttl", "640s", "--idle", "15m"]
            )

    def test_no_recreate_on_close(self):
        with patch.object(d, "info", return_value=None), patch.object(d, "cli") as c:
            self.assertEqual(self.call("find"), {})
            c.assert_not_called()

    def test_snapshot_start(self):
        with (
            patch.dict(d.os.environ, VM_POOL_HOUSE_SNAPSHOT="snap_123"),
            patch.object(d, "info", return_value=self.row),
            patch.object(d, "cli") as c,
        ):
            c.side_effect = [
                {"snapshots": [dict(id="snap_123", state="ready", size="small")]},
                dict(free_seconds_left=7200, eligible_sizes=["small"]),
                {},
            ]
            self.assertEqual(self.call("create"), {"id": self.ref})
            args = c.call_args.args
            for flag, value in [
                ("--size", "small"),
                ("--environment", "none"),
                ("--from", "snap_123"),
                ("--ttl", "3600s"),
                ("--idle", "15m"),
                ("--request-id", self.pool + "-" + self.job),
            ]:
                self.assertEqual(args[args.index(flag) + 1], value)
            self.assertIn("--included-start-only", args)
            self.assertIn("--no-inbound", args)
