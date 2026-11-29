"""The run model: an unfinished unit is reported at the next run (D2); a usage log that stopped working is
flagged rather than read as "nothing is used" (6b)."""
import json
import os
import time
import unittest
from datetime import datetime, timedelta, timezone

from support import Sandbox, write

OLD_SECONDS = 90 * 86400


class UnfinishedUnits(Sandbox):
    def test_a_staged_unit_is_reported_by_scan(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])
        write(self.home / "staging" / "broken" / "UNIT.json", "{nope")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        units = {u["id"]: u for u in out["unfinished_units"]}
        self.assertEqual(units["adopt-foo"]["kind"], "adoption")
        self.assertEqual(units["adopt-foo"]["skill"], "fa-foo")
        self.assertIsNone(units["broken"]["kind"])

    def test_nothing_staged(self):
        self.assertEqual(self.ok("scan", "--home", self.home, "--live", self.live)["unfinished_units"], [])


class DeadLog(Sandbox):
    def setUp(self):
        super().setUp()
        self.install_miji()
        for name in ("foo", "bar"):
            md = self.add_skill(name)
            then = time.time() - OLD_SECONDS
            os.utime(md, (then, then))
        self.ok("stamp", "--live", self.live)

    def log(self, *entries):
        write(self.home / "local" / "usage.jsonl", "".join(json.dumps({"ts": ts, "skill": s}) + "\n" for ts, s in entries))

    def usage(self):
        return self.ok("usage", "--home", self.home, "--live", self.live, "--days", "30")

    def ago(self, days):
        return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

    def test_an_old_log_with_no_call_in_the_window_looks_dead(self):
        self.log((self.ago(60), "foo"))
        self.assertTrue(self.usage()["log_looks_dead"])

    def test_a_recent_call_means_it_works(self):
        self.log((self.ago(60), "foo"), (self.ago(1), "bar"))
        self.assertFalse(self.usage()["log_looks_dead"])

    def test_no_log_yet_is_not_dead(self):
        self.assertFalse(self.usage()["log_looks_dead"])


if __name__ == "__main__":
    unittest.main()
