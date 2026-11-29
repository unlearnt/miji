"""A review page and links: the walk for links starts below MIJIDIR and LIVE as given, so a project whose dot
folder is a link to a folder outside the project still gets pages (a skills folder linked to another inside the
project is a linked target, never LIVE); a linked skill in LIVE is shown through its link; and
the --changes file is checked like every other file shown."""
from support import SUMMARY, Sandbox, skill_md, write

SECRET = "STRIPE_SECRET_KEY=sk_live_PROJECTSECRET"


class LinkedRoots(Sandbox):
    def review_doc(self, home, path, *extra):
        return self.tool("review", "--home", home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                         "--no-open", "--doc", "d", path, *extra)

    def test_a_dot_folder_that_is_a_link_still_gets_pages(self):
        dotfiles = self.root / "dotfiles" / "claude"
        (dotfiles / "skills").mkdir(parents=True)
        project = self.root / "linked-proj"
        project.mkdir()
        (project / ".claude").symlink_to(dotfiles)
        home = project / ".claude" / "miji"
        doc = write(home / "staging" / "u" / "SPEC.md", "# Spec\n")
        skill = write(project / ".claude" / "skills" / "foo" / "SKILL.md", skill_md("foo"))

        for path in (doc, skill):
            with self.subTest(path=path.name):
                p = self.review_doc(home, path)
                self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_skills_folder_linked_to_another_in_the_project_is_refused_and_the_real_one_gets_pages(self):
        shared = self.project / ".agents" / "skills"
        write(shared / "foo" / "SKILL.md", skill_md("foo"))
        self.live.rmdir()
        self.live.symlink_to("../.agents/skills")  # a linked target: never LIVE, and MIJIDIR is never beside it

        p = self.review_doc(self.home, self.live / "foo" / "SKILL.md")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(str(shared), p.stderr)

        p = self.review_doc(self.project / ".agents" / "miji", shared / "foo" / "SKILL.md")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_link_below_the_roots_is_still_refused_and_named_by_its_real_path(self):
        write(self.project / ".env", SECRET + "\n")
        peek = self.live / "foo" / "peek.md"
        write(self.live / "foo" / "SKILL.md", skill_md("foo"))
        peek.symlink_to("../../../.env")

        p = self.review_doc(self.home, peek)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn(str((self.project / ".env").resolve()), p.stderr)

    def test_the_changes_file_is_checked_for_links(self):
        write(self.project / ".env", SECRET + "\n")
        doc = write(self.home / "staging" / "u" / "SPEC.md", "# Spec\n")
        changes = self.home / "staging" / "u" / "changes.json"
        changes.symlink_to("../../../../.env")

        p = self.review_doc(self.home, doc, "--changes", changes)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)


class LinkedSkillShownThroughItsLink(Sandbox):
    """A pending skill in LIVE that is a link (an installer's link to a shared copy) is shown at
    LIVE/<skill>/..., the path the recipe gives; a link inside it is still refused."""

    def setUp(self):
        super().setUp()
        self.shared = self.root / "shared" / "foo"
        write(self.shared / "SKILL.md", skill_md("foo"))
        (self.live / "foo").symlink_to(self.shared)

    def review_removed(self, path):
        return self.tool("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                         "--no-open", "--removed", "foo", path)

    def test_its_files_are_shown_through_the_link(self):
        p = self.review_removed(self.live / "foo" / "SKILL.md")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_link_inside_it_is_refused(self):
        write(self.root / "secret.txt", SECRET + "\n")
        (self.shared / "peek.md").symlink_to(self.root / "secret.txt")
        p = self.review_removed(self.live / "foo" / "peek.md")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)

    def test_a_linked_folder_that_is_not_a_skill_is_refused(self):
        write(self.root / "notes" / "a.md", SECRET + "\n")
        (self.live / "notes").symlink_to(self.root / "notes")
        p = self.review_removed(self.live / "notes" / "a.md")
        self.assertNotEqual(p.returncode, 0)

    def test_a_merge_of_the_linked_skill_applies_on_its_page(self):
        self.add_skill("fa-a")
        self.stage("merge", "fa-a", remove=["fa-a", "foo"])
        p = self.apply_reviewed("merge")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.shared / "SKILL.md").is_file())


class LinkedSkillRecords(Sandbox):
    """A linked skill whose files live outside the project is recorded on its page by its path in the project,
    like every other file, never by an absolute path."""

    def setUp(self):
        super().setUp()
        self.shared = self.root / "shared" / "foo"
        write(self.shared / "SKILL.md", skill_md("foo"))
        write(self.shared / "references" / "more.md", "More.\n")
        (self.live / "foo").symlink_to(self.shared)

    def test_the_record_holds_project_paths(self):
        self.ok("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--no-open",
                "--removed", "a", self.live / "foo" / "SKILL.md", "--removed", "b",
                self.live / "foo" / "references" / "more.md")
        import json
        files = json.loads((self.home / "reviews" / "x" / "r1.json").read_text())["files"]
        self.assertEqual(sorted(files), [f"{self.DOTDIR}/skills/foo/SKILL.md",
                                         f"{self.DOTDIR}/skills/foo/references/more.md"])

    def test_an_archive_of_it_applies_on_its_page(self):
        self.stage("archive-foo", remove=["foo"])
        p = self.apply_reviewed("archive-foo")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_link_exemption_is_only_for_a_skill_directly_in_live(self):
        write(self.live / "group" / "SKILL.md", skill_md("group"))
        (self.live / "group" / "inner").symlink_to(self.shared)
        p = self.tool("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                      "--no-open", "--removed", "a", self.live / "group" / "inner" / "SKILL.md")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
