"""Every reader of a committed history entry's "approval" copes with one of the wrong shape (anyone may have edited
ENTRY.json): the catalog takes nothing from it, and the returned-skill check the scan runs stops with one sentence
naming the file. Never a traceback."""
import json

from support import Sandbox
from test_returned import ReturnedFlow

BAD = ("approved", 5, ["risk"])


class CatalogReadsAMalformedApproval(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])
        p = self.apply_reviewed("adopt-foo")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.entry = self.only_entry() / "ENTRY.json"

    def with_approval(self, approval):
        self.entry.write_text(json.dumps({**json.loads(self.entry.read_text()), "approval": approval}))

    def test_catalog_data_takes_no_note_from_it(self):
        for approval in BAD:
            with self.subTest(approval=approval):
                self.with_approval(approval)
                data = self.ok("catalog-data", "--home", self.home, "--live", self.live)
                skill = next(s for s in data["skills"] if s["name"] == "fa-foo")
                self.assertIsNone(skill["risk"])

    def test_the_catalog_is_written_without_it(self):
        for approval in BAD:
            with self.subTest(approval=approval):
                self.with_approval(approval)
                p = self.tool("catalog", "--home", self.home, "--live", self.live)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertNotIn("Traceback", p.stderr)
                self.assertNotIn("**Note:**", (self.home / "CATALOG.md").read_text())


class ScanReadsAMalformedApproval(ReturnedFlow):
    def test_scan_stops_with_one_sentence_naming_the_entry(self):
        for approval in (*BAD, {"returned": "gen"}):
            with self.subTest(approval=approval):
                entry = self.entry_once()
                path = self.home / "history" / entry / "ENTRY.json"
                path.write_text(json.dumps({**json.loads(path.read_text()), "approval": approval}))

                err = self.fails("scan", "--home", self.home, "--live", self.live)

                self.assertIn(f"{entry}/ENTRY.json", err)
                self.assertIn("approval", err)
                self.assertEqual(len(err.strip().splitlines()), 1, err)

    def entry_once(self):
        if not hasattr(self, "_entry"):
            self._entry = self.archive("gen")
            self.add_skill("gen")
        return self._entry
