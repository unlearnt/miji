"""A page records whether each file it showed is executable: flipping that bit after the person approved is a change
since the page, refused like a change of content. Other mode bits (group and other read) differ between machines and
never count."""
import json
import os

from support import Sandbox, write


class PageWithAScript(Sandbox):
    """An adoption whose diff page showed run.sh, not executable, and was approved."""
    def setUp(self):
        super().setUp()
        self.add_skill("foo")
        stage = self.stage("adopt-foo", "fa-foo", remove=["foo"])
        self.script = write(stage / "fa-foo" / "run.sh", "echo hi\n")
        os.chmod(self.script, 0o644)
        self.approve_spec("adopt-foo")
        items = [*self.unit_doc("adopt-foo")]
        items += [x for f in sorted((stage / "fa-foo").rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review("adopt-foo-diff", *items)
        self.feedback("adopt-foo-diff")

    def apply_it(self):
        return self.apply("adopt-foo", "--review", "adopt-foo-diff")


class ExecutableBitAfterThePage(PageWithAScript):
    def test_making_a_file_executable_after_approval_is_refused(self):
        # Arrange
        os.chmod(self.script, 0o755)

        # Act
        p = self.apply_it()

        # Assert
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("Changed since review 'adopt-foo-diff' round 1", p.stderr)
        self.assertIn("run.sh", p.stderr)
        self.assertIn("--round 2", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())
        self.assertFalse((self.live / "fa-foo").exists())

    def test_only_read_bits_for_group_and_others_changed_still_applies(self):
        # Arrange
        os.chmod(self.script, 0o600)

        # Act
        p = self.apply_it()

        # Assert
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.live / "fa-foo" / "run.sh").is_file())

    def test_an_unchanged_unit_applies(self):
        # Act
        p = self.apply_it()

        # Assert
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.stat(self.live / "fa-foo" / "run.sh").st_mode & 0o111)


class HandEditedExecutableValue(PageWithAScript):
    """A page record whose "executable" was edited by hand into something that is not a list of names is read as
    naming no executable file: the usual refusal or a normal apply, never a traceback."""
    def set_executable(self, value):
        record_file = self.home / "reviews" / "adopt-foo-diff" / "r1.json"
        record = json.loads(record_file.read_text(encoding="utf-8"))
        record_file.write_text(json.dumps({**record, "executable": value}), encoding="utf-8")

    def test_a_null_value_with_no_executable_file_applies(self):
        # Arrange
        self.set_executable(None)

        # Act
        p = self.apply_it()

        # Assert
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.live / "fa-foo" / "run.sh").is_file())

    def test_a_number_with_an_executable_file_is_refused_as_changed(self):
        # Arrange
        self.set_executable(5)
        os.chmod(self.script, 0o755)

        # Act
        p = self.apply_it()

        # Assert
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("Changed since review 'adopt-foo-diff' round 1", p.stderr)
        self.assertIn("--round 2", p.stderr)
        self.assertFalse((self.live / "fa-foo").exists())


class ExecutableShownThenNotExecutable(Sandbox):
    def test_removing_the_executable_bit_after_approval_is_refused(self):
        # Arrange
        self.add_skill("foo")
        stage = self.stage("adopt-foo", "fa-foo", remove=["foo"])
        script = write(stage / "fa-foo" / "run.sh", "echo hi\n")
        os.chmod(script, 0o755)
        self.approve_spec("adopt-foo")
        items = [*self.unit_doc("adopt-foo")]
        items += [x for f in sorted((stage / "fa-foo").rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review("adopt-foo-diff", *items)
        self.feedback("adopt-foo-diff")
        os.chmod(script, 0o644)

        # Act
        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")

        # Assert
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("Changed since review", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())
