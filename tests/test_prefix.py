"""Two prefixes: miji's own seven skills are `miji` and `miji-<name>`; every adopted skill is `fa-<name>` (法)."""
import json
import subprocess

from support import Sandbox, in_layouts, skill_md, write
from test_history import Flow

OWN = ("miji", "miji-transfer", "miji-transform", "miji-forge", "miji-cultivate", "miji-cleanse", "miji-refine")


class PrefixFlow(Flow):
    def manual(self):
        return {f for (where, f), s in self.scan().items() if s["in_manual"]}


@in_layouts(".opencode")
class AdoptedPrefix(PrefixFlow):
    def adopt_from_inbox(self, item):
        stage = self.stage(f"adopt-{item}", inbox=(item,), kind="adoption")
        self.add_skill(item, root=stage)
        return self.apply(f"adopt-{item}", "--approved-in-chat", "yes")

    def test_a_skill_called_transfer_is_adopted_as_fa_transfer_beside_miji_transfer(self):
        own = self.add_skill("miji-transfer", body="miji's own tool.\n")
        before = own.read_bytes()
        self.add_skill("transfer", root=self.personal)

        out = self.ok("transfer", "--home", self.home, "--source", "transfer")
        p = self.adopt_from_inbox("fa-transfer")

        self.assertEqual(out["new_name"], "fa-transfer")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("name: fa-transfer", (self.live / "fa-transfer" / "SKILL.md").read_text())
        self.assertEqual(own.read_bytes(), before)
        self.assertEqual(self.manual(), {"fa-transfer"})

    def test_rename_to_fa_name_is_accepted_on_a_yes(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("# fa-foo", self.body_of("fa-foo"))

    def test_rename_to_miji_name_is_refused(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-<name>", p.stderr)
        self.assertFalse((self.live / "miji-foo").exists())
        self.assertTrue((self.live / "foo").is_dir())

    def test_restore_of_an_unprefixed_version_stages_it_as_fa_name(self):
        self.adopt("foo")
        entry = self.only_entry().name

        out = self.restore(entry, "foo")

        self.assertEqual(out["staged"].rsplit("/", 1)[-1], "fa-foo")
        self.assertEqual(out["renamed_from"], "foo")


@in_layouts(".opencode")
class AuthorNamedPending(PrefixFlow):
    """A pending skill already named `fa-<name>` keeps its name; any other is renamed `fa-` + its whole name."""

    def test_an_unrecorded_fa_skill_is_pending_and_adopts_without_a_rename(self):
        self.add_skill("fa-notes")

        self.assertFalse(self.scan()[("live", "fa-notes")]["in_manual"])
        self.stage("adopt-fa-notes", "fa-notes", body="Do the thing.\n", remove=["fa-notes"])
        p = self.apply("adopt-fa-notes", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.manual(), {"fa-notes"})

    def test_an_authors_miji_named_skill_is_pending_and_becomes_fa_miji_name(self):
        self.add_skill("miji-notes")
        found = self.scan()[("live", "miji-notes")]
        self.assertEqual((found["own"], found["in_manual"]), (False, False))

        self.stage("adopt-miji-notes", "fa-miji-notes", body="Do the thing.\n", remove=["miji-notes"])
        p = self.apply("adopt-miji-notes", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-miji-notes").is_dir())

    def test_transfer_keeps_an_fa_name_and_prefixes_a_miji_name(self):
        self.add_skill("fa-dates", root=self.personal)
        self.add_skill("miji-notes", root=self.personal)

        self.assertEqual(self.ok("transfer", "--home", self.home, "--source", "fa-dates")["new_name"], "fa-dates")
        self.assertEqual(self.ok("transfer", "--home", self.home, "--source", "miji-notes")["new_name"],
                         "fa-miji-notes")


@in_layouts(".opencode")
class OwnNamesStayRefused(Flow):
    def test_own_names_are_refused_as_staged_skills(self):
        self.add_skill("foo")
        for name in OWN:
            with self.subTest(name=name):
                self.stage(f"adopt-{name}", name, body="Do the thing.\n", remove=["foo"])
                p = self.apply(f"adopt-{name}", "--approved-in-chat", "yes")
                self.assertNotEqual(p.returncode, 0)
                self.assertFalse((self.live / name).exists())

    def test_own_names_are_refused_as_restored_skills(self):
        self.adopt("foo")
        entry = self.only_entry().name
        for name in OWN:
            with self.subTest(name=name):
                out = self.fails("restore", "--home", self.home, "--live", self.live, "--entry", entry,
                                 "--skill", name, "--id", f"r-{name}")
                self.assertIn("miji's own", out)

    def test_own_names_are_refused_as_transferred_skills(self):
        self.add_skill("notes", root=self.personal)
        for name in OWN:
            with self.subTest(name=name):
                self.add_skill(name, root=self.personal)
                self.assertIn("miji", self.fails("transfer", "--home", self.home, "--source", name))
                self.assertIn("miji", self.fails("transfer", "--home", self.home, "--source", "notes", "--as", name))
        self.assertFalse((self.home / "inbox").exists() and any((self.home / "inbox").iterdir()))

    def test_own_folders_are_never_an_edit_target(self):
        self.add_skill("foo")
        for name in OWN:
            with self.subTest(name=name):
                self.add_skill(name)
                unit = f"adopt-foo-{name}"
                self.stage(unit, "fa-foo", body="Do the thing.\n", remove=["foo"],
                           edits={f"{self.DOTDIR}/skills/{name}/SKILL.md": "x\n"})
                p = self.apply(unit, "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("miji's own", p.stderr)
                self.assertNotEqual((self.live / name / "SKILL.md").read_text(), "x\n")


class ScanCountsApart(Flow):
    def test_adopted_and_own_skills_are_counted_apart(self):
        self.add_skill("miji")
        self.add_skill("miji-forge")
        self.adopt("foo")
        self.add_skill("fa-bar")
        self.add_skill("baz")

        counts = self.ok("scan", "--home", self.home, "--live", self.live)["counts"]

        self.assertEqual((counts["manual"], counts["own_tools"], counts["pending_live"]), (1, 2, 2))


@in_layouts(".opencode")
class StampAndUsageForFaNames(Sandbox):
    def test_stamped_line_logs_an_fa_skill_and_usage_lists_it(self):
        self.install_miji()
        md = self.add_skill("fa-foo")
        self.ok("stamp", "--live", self.live)
        line = next(l for l in md.read_text().splitlines() if l.startswith("<!-- miji:log"))
        self.assertIn('log_use.py" 2>/dev/null fa-foo`', line)
        self.agree_to_logging()

        p = subprocess.run(["sh", "-c", line.split("`")[1]], cwd=self.project, env=self.env,
                           capture_output=True, text=True)
        usage = self.ok("usage", "--home", self.home, "--live", self.live)

        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertEqual(json.loads((self.home / "local" / "usage.jsonl").read_text())["skill"], "fa-foo")
        row = next(r for r in usage["live"] if r["folder"] == "fa-foo")
        self.assertEqual((row["calls"], row["logs_usage"]), (1, True))
