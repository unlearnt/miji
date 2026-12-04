"""The catalog is written whole by `catalog`, from the history, the live files, the flow and the scan, in the layout
records.md describes: every fact from there, the words only a person-facing writer can supply from
catalog-notes.json. Same inputs, same bytes, no machine path. A skill with no note is shown with a placeholder and
listed; one changed since its note (other than a caller rewrite) is listed, the page unmarked."""
import json
import re
import shutil
import unittest

from support import Sandbox, write

DATE = r"\d{4}-\d\d-\d\d"


class Catalog(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("other", body="Do other.\n")
        self.add_skill("zzz", body="Do zzz.\n")

    def adopt(self, skill, body=None, *extra):
        """Adopt a live skill by rename on a yes in chat; `stage --as` rewrites its callers."""
        if body is not None:
            self.add_skill(skill, body=body)
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.write_overlap(stage, {skill})
        p = self.apply(f"adopt-{skill}", "--approved-in-chat", "yes", *extra)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def render(self):
        return self.ok("catalog", "--home", self.home, "--live", self.live)

    def note(self, *args):
        return self.ok("catalog-note", "--home", self.home, "--live", self.live, *args)

    def note_fails(self, *args):
        return self.fails("catalog-note", "--home", self.home, "--live", self.live, *args)

    def page(self):
        return (self.home / "CATALOG.md").read_text(encoding="utf-8")

    def entry_of(self, skill):
        return self.page().split(f"### {skill}\n")[1].split("\n\n")[0]


class Page(Catalog):
    def test_the_page_holds_every_fact_in_the_present_layout(self):
        write(self.live / "foo" / "references" / "guide.md", "Guide.\n")
        write(self.live / "foo" / "scripts" / "run.py", "print(1)\n")
        self.adopt("foo", "Do foo.\n")
        self.adopt("bar", "Run /fa-foo, then /zzz.\n")
        self.stage("arch", remove=["other"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        arch = self.entries()[-1].name

        self.render()

        page = self.page()
        self.assertRegex(page, rf"^# Skills catalog\nUpdated {DATE} · 2 skills in your manual · pending: 1 · "
                               r"archived: 1\n")
        self.assertIn("`.claude/skills/`", page)
        foo = self.entry_of("fa-foo")
        self.assertIn("- **Includes:** references/guide.md, scripts/run.py", foo)
        self.assertIn("- **Origin:** adopted from foo", foo)
        self.assertRegex(foo, rf"- \*\*Last changed:\*\* {DATE}")
        self.assertIn("- **Includes:** instructions only; calls fa-foo and zzz (pending)", self.entry_of("fa-bar"))
        self.assertIn("- `zzz`: active, in the skills folder", page)
        self.assertRegex(page, rf"- `other`: {DATE}, archived\. Restore from history entry `{arch}`\.")
        order = ["### fa-bar", "## Pending", "## Archived", "## miji's own tools"]
        self.assertEqual([page.index(s) for s in order], sorted(page.index(s) for s in order))
        self.assertNotIn("## Flow", page)  # no flow yet

    def test_same_inputs_give_the_same_bytes_and_no_machine_path(self):
        # Arrange: an origin outside the project, notes, and pending skills (other, zzz)
        from test_origins import OriginsFlow
        self.add_skill("bar", root=self.personal, body="Personal steps.\n")
        self.ok("transfer", "--home", self.home, "--source", "bar")
        OriginsFlow.adopt_item(self, "fa-bar")
        self.note("--skill", "fa-bar", "--for", "Bars.", "--say", "do bar", "--group", "Build")
        self.note("--pending", "zzz", "--checked", "likely simple")
        deeper = self.root / "a" / "b" / "c" / "proj"
        shutil.copytree(self.project, deeper, symlinks=True)
        dotdir = self.live.parent.name

        # Act
        pages = []
        for project in (self.project, deeper):
            home, live = project / dotdir / "miji", project / dotdir / "skills"
            self.ok("catalog", "--home", home, "--live", live)
            pages.append((home / "CATALOG.md").read_bytes())

        # Assert
        self.assertEqual(pages[0], pages[1])
        text = pages[0].decode()
        self.assertIn("transferred from a personal skills folder `bar`", text)
        self.assertIn("- `zzz`: active, in the skills folder · checked", text)
        for marker in (str(self.root), str(self.fake_home), str(self.project), str(deeper), "/private/", "/Users/"):
            self.assertNotIn(marker, text)

    def test_the_accepted_risk_is_noted(self):
        self.adopt("foo", "Do foo.\n", "--risk", "deletes tmp/ without asking", "--risk-acknowledged", "fine")
        self.render()
        self.assertIn("- **Note:** deletes tmp/ without asking", self.entry_of("fa-foo"))

    def test_a_merge_names_what_went_into_it_and_where_the_others_went(self):
        self.add_skill("one", body="Do one.\n")
        self.add_skill("two", body="Do two.\n")
        self.stage("merge", "fa-one", body="Do one and two.\n", remove=["one", "two"])
        self.assertEqual(self.apply_reviewed("merge").returncode, 0)
        self.render()
        self.assertIn("- **Origin:** merged from one + two", self.entry_of("fa-one"))
        self.assertRegex(self.page(), rf"- `two`: {DATE}, merged into `fa-one`\. Restore from history entry")

    def test_the_flow_table_from_the_flow(self):
        self.adopt("foo", "Do foo.\n")
        self.adopt("bar", "Do bar.\n")
        stage = lambda sid, name, does: {"id": sid, "name": name, "does": does, "confirmed": None}
        write(self.home / "flow.json", json.dumps({
            "format": 1, "confirmed": None,
            "stages": [stage("build", "Build", "Write the code test-first"), stage("review", "Review", "Check it")],
            "places": {"fa-foo": "build", "fa-bar": "build", "zzz": "support"},
            "keep_two": {"build": {"reason": "One builds and the other tests it.", "skills": ["fa-bar", "fa-foo"]}}}))
        self.render()
        page = self.page()
        self.assertIn("| Stage | What happens | Skill |\n| --- | --- | --- |\n", page)
        self.assertIn('| Build | Write the code test-first | fa-bar, fa-foo (kept together: "One builds and the '
                      'other tests it.") |', page)
        self.assertIn("| Review | Check it | — (gap) |", page)
        self.assertIn("Support: zzz", page)
        self.assertLess(page.index("## Flow"), page.index("## Pending"))


class OriginDetails(Catalog):
    def inbox_item(self, name, origin):
        """An inbox item whose origin record names its origin as free text (`transfer --origin <text>`)."""
        self.add_skill(name, root=self.home / "inbox", body=f"Do {name}.\n")
        write(self.home / "inbox" / f"{name}.origin.json", json.dumps({"origin": origin, "is_local": False}))

    def test_an_origin_given_as_free_text_is_shown_on_one_line(self):
        from test_origins import OriginsFlow
        self.inbox_item("baz", "https://example.com/baz\n  at abc123, MIT")

        OriginsFlow.adopt_item(self, "baz")
        self.render()

        self.assertIn("- **Origin:** adopted from baz; installed from https://example.com/baz at abc123, MIT\n",
                      self.entry_of("fa-baz") + "\n")

    def test_an_improvement_from_an_outside_source_says_improved_with_it(self):
        self.adopt("foo", "Do foo.\n")
        self.inbox_item("better-foo", "https://example.com/better-foo")
        self.stage("improve-foo", "fa-foo", remove=["fa-foo"], inbox=["better-foo"], kind="improvement")
        self.assertEqual(self.apply_reviewed("improve-foo").returncode, 0)

        self.render()

        self.assertIn("- **Origin:** adopted from foo; improved with https://example.com/better-foo\n",
                      self.entry_of("fa-foo") + "\n")


class RiskNote(Catalog):
    def test_a_risk_that_is_not_text_is_not_shown(self):
        self.adopt("foo", "Do foo.\n", "--risk", "deletes tmp/ without asking", "--risk-acknowledged", "fine")
        entry = self.only_entry()
        record = self.record(entry)
        (entry / "ENTRY.json").write_text(json.dumps({**record, "approval": {**record["approval"],
                                                                             "risk": ["a", "list"]}}))

        self.render()

        self.assertNotIn("**Note:**", self.entry_of("fa-foo"))


class MarkedAsAName(unittest.TestCase):
    """catalog.marked: where a skill's own former name counts as used as a name (calls, possibly stale)."""
    CASES = {"Run /tdd first.": True, "Run /tdd.": True, "Use `tdd`.": True, "Type `/tdd` first.": True,
             "the tdd skill": True, "# tdd": True, "see .claude/skills/tdd/SKILL.md": True,
             "plain tdd here": False, "/tdd-x": False, "x/tdd": False,
             "open ./tdd": False, "read /tdd.md": False, "read /tdd/x": False}

    def test_a_table_of_cases(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import catalog as c
        for text, expected in self.CASES.items():
            with self.subTest(text):
                self.assertEqual(bool(re.search(c.marked("tdd"), text)), expected)


class Placeholders(Catalog):
    def test_a_skill_with_no_note_has_placeholders_and_is_listed(self):
        self.adopt("foo", "Do foo.\n")
        out = self.render()
        self.assertEqual(out["needs_lines"], ["fa-foo"])
        foo = self.entry_of("fa-foo")
        self.assertIn("- **For:** (not written yet)", foo)
        self.assertIn("- **Use it by saying:** (not written yet)", foo)

    def test_a_skill_changed_since_its_note_is_listed_and_the_page_unmarked(self):
        self.adopt("foo", "Do foo.\n")
        self.note("--skill", "fa-foo", "--for", "does foo", "--say", '"do foo"', "--group", "Work")
        self.stage("improve-foo", "fa-foo", body="Do foo better.\n", remove=["fa-foo"], kind="improvement")
        self.assertEqual(self.apply_reviewed("improve-foo").returncode, 0)

        out = self.render()

        self.assertEqual(out["reread"], ["fa-foo"])
        self.assertEqual(out["needs_lines"], [])
        self.assertIn("- **For:** does foo\n", self.entry_of("fa-foo") + "\n")
        self.assertNotRegex(self.page(), r"(?i)re-?read|changed since")

    def test_a_caller_rewrite_is_not_a_change_to_the_caller(self):
        self.adopt("foo", "Run /zzz first.\n")
        self.note("--skill", "fa-foo", "--for", "does foo", "--say", '"do foo"', "--group", "Work")
        self.adopt("zzz")  # rewrites fa-foo's call to /fa-zzz

        out = self.render()

        self.assertIn("/fa-zzz", (self.live / "fa-foo" / "SKILL.md").read_text())
        self.assertEqual(out["reread"], [])
        self.assertEqual(out["needs_lines"], ["fa-zzz"])


class FolderRemovedByHand(Catalog):
    MISSING = "- **Missing:** its folder was removed by hand and miji has not recorded that yet"

    def test_the_page_counts_as_the_scan_does_and_says_the_folder_is_missing(self):
        # Arrange: two skills in the manual, one folder deleted by hand
        self.adopt("foo", "Do foo.\n")
        self.adopt("other")
        shutil.rmtree(self.live / "fa-foo")

        # Act
        self.render()
        counts = self.ok("scan", "--home", self.home, "--live", self.live)["counts"]

        # Assert
        self.assertEqual((counts["manual"], counts["removed"]), (1, 1))
        self.assertIn(f"{counts['manual']} skills in your manual", self.page())
        foo = self.entry_of("fa-foo")
        self.assertIn(self.MISSING, foo)
        self.assertNotIn("**Includes:**", foo)

    def test_once_recorded_the_skill_is_gone_from_the_page(self):
        self.adopt("foo", "Do foo.\n")
        self.adopt("other")
        shutil.rmtree(self.live / "fa-foo")

        out = self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")

        self.assertEqual(out["catalog"]["needs_lines"], ["fa-other"])
        self.assertIn("1 skills in your manual", self.page())
        self.assertNotIn("fa-foo", self.page())

    def test_a_render_failure_after_observe_is_reported_and_the_entry_stands(self):
        self.adopt("foo", "Do foo.\n")
        shutil.rmtree(self.live / "fa-foo")
        (self.home / "CATALOG.md").unlink()
        (self.home / "CATALOG.md").mkdir()

        p = self.tool("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")

        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertIn("The catalog was not written", out["catalog"]["error"])
        self.assertEqual((out["kind"], out["state"]), ("observed", "complete"))
        self.assertEqual(self.record(self.entries()[-1])["state"], "complete")


if __name__ == "__main__":
    import unittest
    unittest.main()
