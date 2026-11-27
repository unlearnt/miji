"""Shared sandbox for the miji tests: a throwaway project and a fake HOME, so nothing touches the real ~/.claude."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "skills" / "miji" / "scripts"
TOOL = SCRIPTS / "organizer.py"
LOGGER = SCRIPTS / "log_use.py"
INSTALL = REPO / "install.sh"
RUN_TIMEOUT_SECONDS = 60
TOOL_FOR_DOTDIR = {".claude": "claude", ".agents": "agents", ".opencode": "opencode"}
PERSONAL_DIRS = (".claude", ".config/opencode", ".agents")


def in_layouts(*dotdirs):
    """Run a test class again for each other project layout, as <Class>_<layout> in the same module."""
    def wrap(cls):
        module = sys.modules[cls.__module__]
        for dotdir in dotdirs:
            name = f"{cls.__name__}_{dotdir.strip('.')}"
            setattr(module, name, type(name, (cls,), {"DOTDIR": dotdir, "__module__": cls.__module__}))
        return cls
    return wrap


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def skill_md(name, body="Do the thing.\n", description="A test skill."):
    return f"---\nname: {name}\ndescription: {description}\n---\n\n# {name}\n\n{body}"


class Sandbox(unittest.TestCase):
    """A project at ROOT/proj with LIVE = <DOTDIR>/skills and HOME = <DOTDIR>/miji, and a fake home folder
    at ROOT/home holding the personal skill folders. DOTDIR is .claude unless a layout variant sets it."""

    DOTDIR = ".claude"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.fake_home = self.root / "home"
        self.personal = self.fake_home / ".claude" / "skills"
        self.personal.mkdir(parents=True)
        self.project = self.root / "proj"
        self.live = self.project / self.DOTDIR / "skills"
        self.live.mkdir(parents=True)
        self.home = self.project / self.DOTDIR / "miji"
        self.env = {**os.environ, "HOME": str(self.fake_home)}

    def run_script(self, script, *args, cwd=None):
        return subprocess.run([sys.executable, str(script), *map(str, args)], cwd=cwd or self.project,
                              env=self.env, capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)

    def tool(self, *args, cwd=None):
        return self.run_script(TOOL, *args, cwd=cwd)

    def ok(self, *args, cwd=None):
        p = self.tool(*args, cwd=cwd)
        self.assertEqual(p.returncode, 0, f"expected success, got:\n{p.stdout}\n{p.stderr}")
        out = p.stdout.strip()
        return json.loads(out) if out[:1] in "{[" and out else out

    def fails(self, *args, cwd=None):
        p = self.tool(*args, cwd=cwd)
        self.assertNotEqual(p.returncode, 0, f"expected failure, got:\n{p.stdout}")
        self.assertNotIn("Traceback", p.stderr)
        return p.stdout + p.stderr

    def add_skill(self, folder, name=None, root=None, body="Do the thing.\n"):
        return write((root or self.live) / folder / "SKILL.md", skill_md(name or folder, body))

    def scan(self, *extra):
        out = self.ok("scan", "--home", self.home, "--live", self.live, *extra)
        return {(s["where"], s["folder"]): s for s in out["skills"]}

    def review(self, rid, *items, round_no=1):
        return self.ok("review", "--home", self.home, "--id", rid, "--round", round_no,
                       "--title", "Test", "--no-open", *items)

    def nonce(self, rid, round_no=1):
        record = self.home / "reviews" / f"{rid}-r{round_no}.json"
        return json.loads(record.read_text())["nonce"] if record.is_file() else "none"

    def feedback(self, rid, decision="approved", round_no=1, nonce=None, lead=""):
        nonce = nonce or self.nonce(rid, round_no)
        return write(self.home / "reviews" / f"{rid}-r{round_no}.feedback.txt",
                     f"{lead}MIJI REVIEW {rid} round {round_no} nonce {nonce}\nDECISION: {decision}\n")

    def stage(self, unit, folder=None, body="Do the thing better.\n", remove=(), inbox=()):
        stage = self.home / "staging" / unit
        write(stage / "SPEC.md", "# Spec\n")
        write(stage / "UNIT.json", json.dumps({"remove": list(remove), "inbox": list(inbox)}))
        if folder:
            self.add_skill(folder, root=stage, body=body)
        return stage

    def unit_doc(self, unit):
        return ("--doc", "Unit", self.home / "staging" / unit / "UNIT.json")

    def apply(self, unit, *args):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--id", unit, *args)

    def personal_dir(self, root):
        """A personal skills folder under the fake home: root is one of PERSONAL_DIRS."""
        folder = self.fake_home / root / "skills"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def install_miji(self, live=None, link=False):
        """Put miji's own folder into LIVE, as a copy or as a symlink to this checkout."""
        target = (live or self.live) / "miji"
        if link:
            target.symlink_to(REPO / "skills" / "miji")
        else:
            shutil.copytree(REPO / "skills" / "miji", target, ignore=shutil.ignore_patterns("__pycache__"))
        return target / "scripts" / "log_use.py"
