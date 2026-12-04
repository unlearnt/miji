"""A transfer whose inbox item cannot be written (a disk error) removes the key it added under
MIJIDIR/local/origins.json, so no key is left with nothing pointing to it; a key the folder already had before the
call (it is reused for the same folder) stays."""
import errno
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import SCRIPTS, Sandbox

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import transfer as tr  # noqa: E402

DISK_FULL = OSError(errno.ENOSPC, "No space left on device")


class FailedTransfer(Sandbox):
    def places(self):
        path = self.home / "local" / "origins.json"
        return json.loads(path.read_text()) if path.is_file() else {}

    def unwritable_inbox(self):
        inbox = self.home / "inbox"
        inbox.mkdir(parents=True, exist_ok=True)
        inbox.chmod(0o555)
        self.addCleanup(inbox.chmod, 0o755)

    def transfer_fails(self):
        err = self.fails("transfer", "--home", self.home, "--source", "bar")
        self.assertIn("Transfer failed", err)

    def test_a_first_transfer_that_fails_leaves_no_key(self):
        # Arrange
        self.add_skill("bar", root=self.personal, body="Personal steps.\n")
        self.unwritable_inbox()

        # Act
        self.transfer_fails()

        # Assert
        self.assertEqual(self.places(), {})

    def test_a_transfer_again_that_fails_keeps_the_folders_key(self):
        # Arrange
        self.add_skill("bar", root=self.personal, body="Personal steps.\n")
        self.ok("transfer", "--home", self.home, "--source", "bar")
        before = self.places()
        self.assertEqual(len(before), 1)
        shutil.rmtree(self.home / "inbox")
        self.unwritable_inbox()

        # Act
        self.transfer_fails()

        # Assert
        self.assertEqual(self.places(), before)


class EarlyFailedTransfer(Sandbox):
    """A failure before the copy starts (the inbox folder or the temporary folder cannot be made) removes the key too."""
    places = FailedTransfer.places

    def setUp(self):
        super().setUp()
        self.add_skill("baz", root=self.personal, body="Other steps.\n")
        self.add_skill("bar", root=self.personal, body="Personal steps.\n")
        self.ok("transfer", "--home", self.home, "--source", "baz")  # local/ exists, with baz's key
        self.before = self.places()

    def read_only_home(self):
        self.home.chmod(0o555)
        self.addCleanup(self.home.chmod, 0o755)

    def test_an_inbox_folder_that_cannot_be_made_leaves_no_new_key(self):
        # Arrange
        shutil.rmtree(self.home / "inbox")
        self.read_only_home()

        # Act
        self.fails("transfer", "--home", self.home, "--source", "bar")

        # Assert
        self.assertEqual(self.places(), self.before)

    def test_a_temporary_folder_that_cannot_be_made_leaves_no_new_key(self):
        # Arrange
        self.read_only_home()

        # Act
        self.fails("transfer", "--home", self.home, "--source", "bar")

        # Assert
        self.assertEqual(self.places(), self.before)
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())


class KeyFileWrittenWhole(unittest.TestCase):
    """MIJIDIR/local/origins.json is written through a temporary file and renamed: a write that fails part way
    leaves the previous file's bytes, never a truncated file read back as no keys."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "miji"
        self.local = self.home / "local"
        self.local.mkdir(parents=True)
        self.places = self.local / "origins.json"
        self.places.write_text(json.dumps({"k1": {"source": "/a", "given": "/a"},
                                           "k2": {"source": "/b", "given": "/b"}}), encoding="utf-8")
        self.before = self.places.read_bytes()

    def assert_left_as_it_was(self):
        self.assertEqual(self.places.read_bytes(), self.before)
        self.assertEqual(sorted(p.name for p in self.local.iterdir() if p.name != ".gitignore"), ["origins.json"])

    def test_a_forget_whose_replace_fails_leaves_the_key_file_as_it_was(self):
        # Act
        with mock.patch("os.replace", side_effect=DISK_FULL), self.assertRaises(OSError):
            tr.forget_local_place(self.home, "k1")

        # Assert
        self.assert_left_as_it_was()

    def test_a_keep_whose_replace_fails_leaves_the_key_file_as_it_was(self):
        # Act
        with mock.patch("os.replace", side_effect=DISK_FULL), self.assertRaises(OSError):
            tr.keep_local_place(self.home, self.home / "elsewhere", self.home / "elsewhere")

        # Assert
        self.assert_left_as_it_was()

    def test_a_failed_transfer_that_cannot_forget_its_key_still_says_transfer_failed(self):
        # Arrange
        dest = self.home / "inbox" / "fa-bar"

        # Act
        with mock.patch.object(tr, "forget_local_place", side_effect=DISK_FULL), \
                self.assertRaises(SystemExit) as stop:
            tr.build_transfer(self.home / "no-such-folder", dest, {"origin": "x"}, added_key="k1")

        # Assert
        self.assertTrue(str(stop.exception.code).startswith("Transfer failed and nothing was left in the inbox"),
                        stop.exception.code)
        self.assertIn("Its key k1 could not be removed", stop.exception.code)
        self.assertFalse(dest.exists())

    def failed_transfer_message(self, added_key=None):
        """The stop message of a transfer that fails while its origin record cannot be removed (a disk error)."""
        dest = self.home / "inbox" / "fa-bar"
        with mock.patch.object(Path, "unlink", side_effect=DISK_FULL), \
                mock.patch.object(tr, "forget_local_place", side_effect=DISK_FULL), \
                self.assertRaises(SystemExit) as stop:
            tr.build_transfer(self.home / "no-such-folder", dest, {"origin": "x"}, added_key=added_key)
        return str(stop.exception.code)

    def test_an_origin_record_that_cannot_be_removed_still_says_transfer_failed(self):
        # Act
        message = self.failed_transfer_message()

        # Assert: the sentence first, then what is left, named inside MIJIDIR, never by its full path
        self.assertTrue(message.startswith("Transfer failed and nothing was left in the inbox"), message)
        left = message.split("could not be removed", 1)
        self.assertEqual(len(left), 2, message)
        self.assertIn("inbox/fa-bar.origin.json", message)
        self.assertNotIn(str(self.home), left[0].rsplit(".", 1)[-1] + left[1])

    def test_every_cleanup_that_fails_is_named_after_the_sentence(self):
        # Act
        message = self.failed_transfer_message(added_key="k1")

        # Assert
        self.assertTrue(message.startswith("Transfer failed and nothing was left in the inbox"), message)
        self.assertIn("inbox/fa-bar.origin.json", message)
        self.assertIn("Its key k1 could not be removed", message)
