"""The parallel test runner itself: its bytecode and timings live in a private folder of this user, the warm-up runs
nothing from the temporary folder, bytecode is checked by hash, and one slow run cannot change how classes are run."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402


class PrivateFolder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = mock.patch.object(run.tempfile, "gettempdir", return_value=str(self.tmp))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_it_is_made_for_this_user_only(self):
        folder = run.private_folder()
        base = folder.parent
        self.assertEqual(stat.S_IMODE(base.stat().st_mode) & 0o077, 0)
        self.assertEqual(base.stat().st_uid, os.getuid())
        self.assertTrue(folder.is_relative_to(base))

    def test_a_folder_others_can_write_or_a_link_is_refused(self):
        base = self.tmp / f"miji-tests-{os.getuid()}"
        base.mkdir()
        base.chmod(0o777)
        with self.assertRaises(SystemExit):
            run.private_folder()
        base.rmdir()
        other = self.tmp / "elsewhere"
        other.mkdir(mode=0o700)
        base.symlink_to(other)
        with self.assertRaises(SystemExit):
            run.private_folder()

    def test_the_warm_up_runs_nothing_planted_in_the_temporary_folder(self):
        marker = self.tmp / "PLANTED-RAN"
        for name in ("random.py", "json.py", "importlib.py", "organizer.py"):
            (self.tmp / name).write_text(f"open({str(marker)!r}, 'w').close()\n")
        argv, cwd = run.warm_command(run.private_folder())
        self.assertIn("-I", argv)
        self.assertEqual(Path(cwd), run.SCRIPTS)
        env = {**os.environ, "PYTHONPATH": str(self.tmp), "TMPDIR": str(self.tmp)}
        subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=120, check=True)
        self.assertFalse(marker.exists())

    def test_scripts_are_compiled_with_checked_hashes(self):
        folder = run.private_folder()
        argv, cwd = run.warm_command(folder)
        subprocess.run(argv, cwd=cwd, capture_output=True, timeout=120, check=True)
        found = list((folder / "bytecode").rglob("organizer.*.pyc"))
        self.assertTrue(found)
        flags = int.from_bytes(found[0].read_bytes()[4:8], "little")
        self.assertEqual(flags, 0b11)  # hash-based, checked against the source


class Splitting(unittest.TestCase):
    TESTS = {"m.C": ["a", "b"], "m.D": ["x"]}

    def test_one_slow_run_does_not_split_a_class(self):
        self.assertEqual(run.units(self.TESTS, {"m.C": [2.0, 30.0]}), {"m.C": 2, "m.D": 1})
        self.assertEqual(run.units(self.TESTS, {"m.C": 30.0}), {"m.C": 2, "m.D": 1})

    def test_two_slow_runs_in_a_row_split_it(self):
        self.assertEqual(run.units(self.TESTS, {"m.C": [9.0, 9.0]}), {"m.C.a": 1, "m.C.b": 1, "m.D": 1})

    def test_a_split_class_records_its_slowest_single_test(self):
        results = [("m.C.a", True, 1.0, (1, 0, 0, 0), ""), ("m.C.b", True, 3.0, (1, 0, 0, 0), "")]
        kept = run.timings_after({"m.C": [9.0, 9.0]}, results, {"m.C.a": 1, "m.C.b": 1}, self.TESTS)
        self.assertEqual(kept["m.C"], [9.0, 3.0])


if __name__ == "__main__":
    unittest.main()
