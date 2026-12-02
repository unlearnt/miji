"""From the first real trial: counts come from the tool (A), detection looks only at the project (B), and
miji's own seven skills are its tools, not part of the person's manual (C)."""
import shutil
import unittest

from support import Sandbox, write
from test_history import Flow


class Counts(Flow):
    def test_scan_counts_each_group(self):
        self.add_skill("miji")
        self.adopt("foo")
        self.add_skill("bar")
        self.add_skill("baz")
        self.scan("--record")
        md = self.live / "bar" / "SKILL.md"
        md.write_text(md.read_text() + "changed\n")
        shutil.rmtree(self.live / "baz")
        self.add_skill("fa-x", root=self.home / "inbox")
        self.stage("adopt-later", "fa-later", remove=["bar"])

        counts = self.ok("scan", "--home", self.home, "--live", self.live)["counts"]

        self.assertEqual(counts, {"manual": 1, "own_tools": 1, "pending_live": 1, "pending_inbox": 1,
                                  "changed": 1, "removed": 1, "own_tools_changed": 0,
                                  "own_tools_missing": 0, "unfinished_units": 1,
                                  "reviews_waiting": 0, "flow": None, "returned": 0,
                                  "observations_open": 0})

    def test_usage_and_history_carry_a_count(self):
        self.adopt("foo")
        self.add_skill("bar")
        self.assertEqual(self.ok("history", "--home", self.home)["count"], 1)
        usage = self.ok("usage", "--home", self.home, "--live", self.live)
        self.assertEqual(usage["counts"]["live"], 2)
        self.assertEqual(sum(usage["counts"]["by_verdict"].values()), 2)


class OwnTools(Sandbox):
    def test_mijis_own_skills_are_tools_not_the_manual(self):
        self.add_skill("miji")
        self.add_skill("miji-forge")

        found = self.scan()

        for name in ("miji", "miji-forge"):
            self.assertTrue(found[("live", name)]["own"])
            self.assertFalse(found[("live", name)]["in_manual"])


class ProjectOnly(Sandbox):
    def test_scan_does_not_list_or_compare_personal_skills(self):
        self.add_skill("foo")
        self.add_skill("foo", root=self.personal)
        self.add_skill("foo", root=self.project / ".agents" / "skills")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        self.assertNotIn("personal", out)
        places = out["skills"][0]["same_name_at"]
        self.assertEqual([p["scope"] for p in places], ["project"])


if __name__ == "__main__":
    unittest.main()
