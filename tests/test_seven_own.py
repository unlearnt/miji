"""miji has seven skills of its own, `miji-refine` among them (ADR 0008): the installer places all seven, the scan
counts each as one of miji's own tools, never pending and never in the manual, `stage`, `transfer`, `restore` and
`apply` refuse to change one, and the skill-text guard reads all seven folders."""
import subprocess

import skilltext
from support import INSTALL, OWN_SKILLS, REPO, TOOL_FOR_DOTDIR, Sandbox, skill_md, write
from test_history import Flow

SEVEN = {"miji", "miji-transfer", "miji-transform", "miji-forge", "miji-cultivate", "miji-cleanse", "miji-refine"}


class Seven(Sandbox):
    def test_the_tests_and_the_tool_name_the_same_seven(self):
        import organizer as o
        self.assertEqual(OWN_SKILLS, SEVEN)
        self.assertEqual(o.OWN_SKILLS, SEVEN)
        self.assertEqual({p.name for p in (REPO / "skills").iterdir() if (p / "SKILL.md").is_file()}, SEVEN)

    def test_the_installer_places_seven_skills(self):
        p = subprocess.run(["sh", str(INSTALL), str(self.project), "--tool", TOOL_FOR_DOTDIR[self.DOTDIR]],
                           env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual({d.name for d in self.live.iterdir() if (d / "SKILL.md").is_file()}, SEVEN)
        self.assertEqual(p.stdout.count("installed miji"), 7)

    def test_the_skill_text_guard_reads_all_seven(self):
        self.assertEqual(set(skilltext.read_folders()), SEVEN)


class RefineIsOwn(Flow):
    def setUp(self):
        super().setUp()
        self.own = self.add_skill("miji-refine", body="miji's own tool.\n")
        self.before = self.own.read_bytes()

    def test_scan_counts_it_as_own_never_pending(self):
        found = self.scan()[("live", "miji-refine")]
        self.assertEqual((found["own"], found["in_manual"]), (True, False))
        self.assertEqual(self.ok("scan", "--home", self.home, "--live", self.live)["counts"]["pending_live"], 0)

    def test_stage_refuses_it(self):
        out = self.fails("stage", "--home", self.home, "--live", self.live, "--id", "x", "--skill", "miji-refine",
                         "--as", "fa-refine")
        self.assertIn("miji's own", out)
        self.assertEqual(self.own.read_bytes(), self.before)

    def test_transfer_refuses_it(self):
        write(self.personal / "miji-refine" / "SKILL.md", skill_md("miji-refine"))
        self.assertIn("part of miji", self.fails("transfer", "--home", self.home, "--source", "miji-refine"))

    def test_apply_refuses_to_take_it_out(self):
        self.stage("arch", remove=["miji-refine"])
        self.review("arch", *self.unit_doc("arch"))
        self.feedback("arch")
        p = self.apply("arch", "--review", "arch")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("part of miji", p.stderr)
        self.assertEqual(self.own.read_bytes(), self.before)

    def test_a_change_to_it_is_reported_as_an_own_tool_changed(self):
        self.scan("--record")
        self.own.write_text(self.own.read_text() + "changed\n")
        counts = self.ok("scan", "--home", self.home, "--live", self.live)["counts"]
        self.assertEqual(counts["own_tools_changed"], 1)

    def test_stamp_leaves_it_alone(self):
        self.install_miji()
        self.add_skill("foo")
        self.ok("stamp", "--live", self.live)
        self.assertEqual(self.own.read_bytes(), self.before)
        self.assertIn("miji:log", (self.live / "foo" / "SKILL.md").read_text())
