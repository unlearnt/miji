"""The naming rule on a yes in chat: the staged name is exactly adopted_name(the source's name); anything else is
the person's explicit choice and takes the pages. And the refusal for a name already taken by another skill."""
import json

from support import Sandbox, in_layouts, write


@in_layouts(".agents")
class NameOnAYes(Sandbox):
    def adopt(self, source, staged):
        self.add_skill(source)
        self.stage(f"adopt-{source}", staged, body="Do the thing.\n", remove=[source])
        return self.apply(f"adopt-{source}", "--approved-in-chat", "yes")

    def test_another_name_than_the_rule_gives_is_refused_on_a_yes(self):
        for source, staged in (("miji-y", "fa-y"), ("foo", "fa-bar"), ("fa-q", "fa-fa-q")):
            with self.subTest(source=source, staged=staged):
                p = self.adopt(source, staged)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("page", p.stderr)
                self.assertFalse((self.live / staged).exists())
                self.assertTrue((self.live / source).is_dir())

    def test_a_title_heading_stays_and_only_the_exact_name_is_renamed_on_a_yes(self):
        for heading, staged, ok in (("# Proto", "# fa-proto", False), ("# Proto", "# Proto", True),
                                    ("# proto", "# fa-proto", True)):
            with self.subTest(heading=heading, staged=staged):
                write(self.live / "proto" / "SKILL.md", f"---\nname: proto\ndescription: d\n---\n\n{heading}\n")
                stage = self.stage("adopt-proto", "fa-proto", remove=["proto"])
                write(stage / "fa-proto" / "SKILL.md", f"---\nname: fa-proto\ndescription: d\n---\n\n{staged}\n")
                p = self.apply("adopt-proto", "--approved-in-chat", "yes")
                self.assertEqual(p.returncode == 0, ok, p.stderr)
                if ok:
                    __import__("shutil").rmtree(self.live / "fa-proto")
                    __import__("shutil").rmtree(self.home / "history")
                else:
                    __import__("shutil").rmtree(stage)

    def test_a_name_starting_with_fa_but_no_hyphen_gets_the_prefix(self):
        p = self.adopt("fast", "fa-fast")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-fast").is_dir())

    def test_the_rule_for_an_inbox_item_is_its_inbox_name(self):
        self.add_skill("fa-notes", root=self.home / "inbox")
        write(self.home / "inbox" / "fa-notes.origin.json", json.dumps({"origin": "local", "is_local": True}))
        stage = self.stage("adopt-notes", inbox=["fa-notes"], kind="adoption")
        self.add_skill("fa-other", root=stage)

        p = self.apply("adopt-notes", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-notes", p.stderr)

    def test_another_name_is_accepted_on_the_pages(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-bar", body="Do the thing.\n", remove=["foo"])
        p = self.apply_reviewed("adopt-foo")
        self.assertEqual(p.returncode, 0, p.stderr)


@in_layouts(".agents")
class NameTaken(Sandbox):
    def test_an_adoption_onto_a_taken_name_says_choose_another_or_merge(self):
        self.add_skill("transfer")
        self.add_skill("fa-transfer")
        self.stage("adopt-transfer", "fa-transfer", body="Do the thing.\n", remove=["transfer"])

        p = self.apply("adopt-transfer", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("another fa- name", p.stderr)
        self.assertIn("merge", p.stderr)
        self.assertNotIn('under "remove"', p.stderr)

    def test_an_improvement_onto_its_own_name_still_says_list_it_under_remove(self):
        self.add_skill("fa-a")
        self.stage("improve-a", "fa-a", body="Better.\n", remove=[], kind="improvement")
        p = self.apply("improve-a", "--review", "improve-a-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn('under "remove"', p.stderr)


class CameFrom(Sandbox):
    """A local transfer's original folder name counts as an old name only when the inbox folder is that name or
    fa- and that name."""

    def inbox(self, came_from, body):
        self.add_skill("fa-foo", root=self.home / "inbox", body=body)
        write(self.home / "inbox" / "fa-foo.origin.json",
              json.dumps({"origin": "local", "is_local": True, "source": f"/somewhere/{came_from}"}))

    def adopt(self, staged_body):
        stage = self.stage("adopt-foo", inbox=["fa-foo"], kind="adoption")
        self.add_skill("fa-foo", root=stage, body=staged_body)
        return self.apply("adopt-foo", "--approved-in-chat", "yes")

    def test_a_folder_name_that_does_not_match_is_not_an_old_name(self):
        self.inbox("code-review", "Run code-review first.\n")
        p = self.adopt("Run fa-foo first.\n")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SKILL.md", p.stderr)

    def test_a_matching_folder_name_is_an_old_name(self):
        self.inbox("foo", "Run /foo first.\n")
        p = self.adopt("Run /fa-foo first.\n")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_transferred_personal_skill_is_renamed_from_its_folder_name_on_a_yes(self):
        # Arrange: the record names a folder outside the project by its folder name only, never a path
        self.add_skill("foo", root=self.personal, body="Run /foo first.\n")
        self.ok("transfer", "--home", self.home, "--source", "foo")
        record = json.loads((self.home / "inbox" / "fa-foo.origin.json").read_text())
        self.assertEqual((record.get("source"), record["folder_name"]), (None, "foo"))

        # Act
        p = self.adopt("Run /fa-foo first.\n")

        # Assert
        self.assertEqual(p.returncode, 0, p.stderr)
