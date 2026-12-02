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
OWN_SKILLS = {"miji", "miji-transfer", "miji-transform", "miji-cleanse", "miji-cultivate", "miji-forge", "miji-refine"}
SUMMARY = ("What changes: the test unit's files.", "What is removed: the skills it replaces.",
           "Look at: the whole page.")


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
                       "--title", "Test", "--summary", *SUMMARY, "--no-open", *items)

    def nonce(self, rid, round_no=1):
        record = self.home / "reviews" / rid / f"r{round_no}.json"
        return json.loads(record.read_text())["nonce"] if record.is_file() else "none"

    def feedback(self, rid, decision="approved", round_no=1, nonce=None, lead=""):
        nonce = nonce or self.nonce(rid, round_no)
        return write(self.home / "reviews" / rid / f"r{round_no}.feedback.txt",
                     f"{lead}MIJI REVIEW {rid} round {round_no} nonce {nonce}\nDECISION: {decision}\n")

    def stage(self, unit, folder=None, body="Do the thing better.\n", remove=(), inbox=(), kind=None, edits=None,
              overlap=True):
        """Stage a unit. The kind defaults to what the unit does: no skill is an archive, two or more sources a
        merge, otherwise an adoption. `edits` maps project-relative paths to their new text."""
        stage = self.home / "staging" / unit
        sources = len(remove) + len(inbox)
        kind = kind or ("archive" if not folder else "merge" if sources > 1 else "adoption")
        unit_spec = {"kind": kind, "remove": list(remove), "inbox": list(inbox)}
        write(stage / "SPEC.md", "# Spec\n" + ("".join(
            f"\n## Absorbed: {n}\n\n| Job or rule | Status |\n| --- | --- |\n| its job | kept |\n"
            for n in [*remove, *inbox]) if kind == "merge" else ""))
        write(stage / "UNIT.json", json.dumps(unit_spec))
        if folder:
            self.add_skill(folder, root=stage, body=body)
        for rel, text in (edits or {}).items():
            write(stage / "edits" / rel, text)
        if overlap and kind == "adoption":
            self.write_overlap(stage, {*remove, *inbox})
        return stage

    def write_overlap(self, stage, sources):
        """OVERLAP.json for an adoption on a yes: the two closest other skills, as distinct, with evidence."""
        roots = [r for r in (self.live, self.home / "inbox") if r.is_dir()]
        others = [d.name for r in roots for d in sorted(r.iterdir())
                  if (d / "SKILL.md").is_file() and d.name not in sources and d.name not in OWN_SKILLS]
        closest = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in others[:2]]
        write(stage / "OVERLAP.json", json.dumps({"closest": closest}))

    def approve_spec(self, unit):
        """Build and approve the unit's spec review, `<unit>-spec`."""
        spec = self.home / "staging" / unit / "SPEC.md"
        if not spec.is_file():
            write(spec, "# Spec\n")
        self.review(f"{unit}-spec", "--doc", "Spec", spec)
        self.feedback(f"{unit}-spec")

    def apply_reviewed(self, unit):
        """Approve the spec review (except for an archive), show everything the unit touches on the diff review
        page, approve it, and apply it. Test results in staging are added to the page by `review` itself when they
        are current."""
        stage = self.home / "staging" / unit
        spec = json.loads((stage / "UNIT.json").read_text())
        if spec.get("kind") != "archive":
            self.approve_spec(unit)
        items = [*self.unit_doc(unit)]
        for d in (d for d in stage.iterdir() if d.name != "edits" and (d / "SKILL.md").is_file()):
            items += [x for f in sorted(d.rglob("*")) if f.is_file() for x in ("--added", f"new {f.name}", f)]
        for name in spec.get("remove", []):
            items += [x for f in sorted((self.live / name).rglob("*")) if f.is_file()
                      for x in ("--removed", f"old {f.name}", f)]
        if spec.get("transform"):  # a transform shows its originals and its suggestions too
            items += [x for name in spec.get("inbox", []) for f in sorted((self.home / "inbox" / name).rglob("*"))
                      if f.is_file() for x in ("--removed", f"original {f.name}", f)]
            items += ["--doc", "Suggestions", stage / "SUGGESTIONS.md"] if (stage / "SUGGESTIONS.md").is_file() else []
        edits = stage / "edits"
        for f in sorted(p for p in edits.rglob("*") if p.is_file()) if edits.is_dir() else []:
            target = self.project / f.relative_to(edits)
            label = f.relative_to(edits).as_posix()
            items += ["--diff", label, target, f] if target.is_file() else ["--added", label, f]
        self.review(f"{unit}-diff", *items)
        self.feedback(f"{unit}-diff")
        return self.apply(unit, "--review", f"{unit}-diff")

    def entries(self):
        """History entry folders in the order they were written (their recorded start time)."""
        folder = self.home / "history"
        found = [p for p in folder.iterdir() if p.is_dir()] if folder.is_dir() else []
        started = lambda p: json.loads((p / "ENTRY.json").read_text()).get("started", "")
        return sorted(found, key=lambda p: (started(p), p.name))

    def only_entry(self):
        found = self.entries()
        self.assertEqual(len(found), 1, found)
        return found[0]

    def record(self, entry):
        return json.loads((entry / "ENTRY.json").read_text())

    def diff_page(self, unit, round_no=1):
        """The unit's diff page as built; once applied, it is kept in the history entry."""
        name = f"{unit}-diff/r{round_no}.html"
        found = [self.home / "reviews" / name, *(e / "reviews" / name for e in self.entries())]
        return next(p for p in found if p.is_file()).read_text()

    def unit_doc(self, unit):
        return ("--doc", "Unit", self.home / "staging" / unit / "UNIT.json")

    def apply(self, unit, *args):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--id", unit, *args)

    def personal_dir(self, root):
        """A personal skills folder under the fake home: root is one of PERSONAL_DIRS."""
        folder = self.fake_home / root / "skills"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def agree_to_logging(self):
        """This machine's person said yes to usage logging: without it log_use.py writes nothing."""
        write(self.home / "local" / "logging.json", json.dumps({"answer": "yes", "works": True}))

    def install_miji(self, live=None, link=False):
        """Put miji's own folder into LIVE, as a copy or as a symlink to this checkout."""
        target = (live or self.live) / "miji"
        if link:
            target.symlink_to(REPO / "skills" / "miji")
        else:
            shutil.copytree(REPO / "skills" / "miji", target, ignore=shutil.ignore_patterns("__pycache__"))
        return target / "scripts" / "log_use.py"
