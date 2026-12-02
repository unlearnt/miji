"""Shared sandbox for the miji tests: a throwaway project and a fake HOME, so nothing touches the real ~/.claude."""
import json
import os
import shlex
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
GRADER_STUB = Path(__file__).resolve().parent / "stubs" / "grader_stub.py"
RUN_TIMEOUT_SECONDS = 60
TOOL_FOR_DOTDIR = {".claude": "claude", ".agents": "agents", ".opencode": "opencode"}
PERSONAL_DIRS = (".claude", ".config/opencode", ".agents")
OWN_SKILLS = {"miji", "miji-transfer", "miji-transform", "miji-cleanse", "miji-cultivate", "miji-forge"}
NO_TESTS_REASON = "This test is not about the test results."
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
              tests_reason=True, overlap=True):
        """Stage a unit. The kind defaults to what the unit does: no skill is an archive, two or more sources a
        merge, otherwise an adoption. `edits` maps project-relative paths to their new text. A merge or an
        improvement gets a no_tests_reason (and a TESTS.md note) unless `tests_reason` is False."""
        stage = self.home / "staging" / unit
        sources = len(remove) + len(inbox)
        kind = kind or ("archive" if not folder else "merge" if sources > 1 else "adoption")
        unit_spec = {"kind": kind, "remove": list(remove), "inbox": list(inbox)}
        write(stage / "SPEC.md", "# Spec\n" + ("".join(
            f"\n## Absorbed: {n}\n\n| Job or rule | Status |\n| --- | --- |\n| its job | kept |\n"
            for n in [*remove, *inbox]) if kind == "merge" else ""))
        if tests_reason and kind in ("merge", "improvement"):
            unit_spec["no_tests_reason"] = NO_TESTS_REASON
        write(stage / "UNIT.json", json.dumps(unit_spec))
        if folder:
            self.add_skill(folder, root=stage, body=body)
        for rel, text in (edits or {}).items():
            write(stage / "edits" / rel, text)
        if "no_tests_reason" in unit_spec and folder:
            self.record_no_tests(unit)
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

    def record_no_tests(self, unit):
        """Write RESULTS.md for a unit whose UNIT.json gives no_tests_reason (the no-tests route)."""
        self.tool("test", "--home", self.home, "--live", self.live, "--id", unit, "--no-tests", "--sub-agents", "no")  # may be refused

    def approve_spec(self, unit):
        """Build and approve the unit's spec review, `<unit>-spec`."""
        spec = self.home / "staging" / unit / "SPEC.md"
        if not spec.is_file():
            write(spec, "# Spec\n")
        self.review(f"{unit}-spec", "--doc", "Spec", spec)
        self.feedback(f"{unit}-spec")

    def apply_reviewed(self, unit, tests_reason=True, verify=True):
        """Approve the spec review (except for an archive), show everything the unit touches on the diff review
        page, approve it, and apply it. A unit that needs test results and has none is given a no_tests_reason,
        unless `tests_reason` is False (the tests of the gate itself). A unit the verifier checks is verified
        first (with the stub reader; never when that would start test sessions), unless `verify` is False."""
        stage = self.home / "staging" / unit
        spec = json.loads((stage / "UNIT.json").read_text())
        needs_tests = spec.get("kind") in ("merge", "improvement", "restore")
        if tests_reason and needs_tests and not (stage / "RESULTS.json").is_file() and "no_tests_reason" not in spec:
            spec = {**spec, "no_tests_reason": NO_TESTS_REASON}
            (stage / "UNIT.json").write_text(json.dumps(spec))
        if tests_reason and spec.get("no_tests_reason") and not (stage / "RESULTS.md").is_file():
            self.record_no_tests(unit)
        if spec.get("kind") != "archive":
            self.approve_spec(unit)
        if verify:
            self.verify_if_ready(unit)
        items = [*self.unit_doc(unit)]
        if (stage / "RESULTS.md").is_file():
            items += ["--doc", "Results", stage / "RESULTS.md"]
        if (stage / "VERIFY.md").is_file():
            items += ["--doc", "Verify", stage / "VERIFY.md"]
        if (stage / "LOOP.json").is_file():
            items += ["--doc", "Loop", stage / "LOOP.json"]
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

    def verify_env(self):
        """The environment the verifier runs in here: the stub reader, never a model."""
        if "STUB_DIR" in self.env and "MIJI_TEST_GRADER" in self.env:
            return self.env
        stub = self.root / "verify-stub"
        if not stub.is_dir():
            write(stub / "config.json", "{}")
        return {**self.env, "STUB_DIR": str(stub),
                "MIJI_TEST_GRADER": shlex.join([sys.executable, str(GRADER_STUB), "{request}"])}

    def verify(self, unit, *args):
        env, self.env = self.env, self.verify_env()
        try:
            return self.tool("verify", "--home", self.home, "--live", self.live, "--id", unit,
                             "--i-own-this-command", *args)
        finally:
            self.env = env

    def verify_if_ready(self, unit):
        """Run the verifier when the unit needs it, has not been verified, and its cases are settled: the no-tests
        route, or complete results made for exactly this state. Otherwise leave it to the gate."""
        stage = self.home / "staging" / unit
        spec = json.loads((stage / "UNIT.json").read_text())
        needed = spec.get("kind") in ("merge", "improvement") or (stage / "LOOP.json").is_file()
        if not needed or self.in_process(unit, "verified"):
            return
        if (spec.get("no_tests_reason") and (stage / "RESULTS.md").is_file()) or self.in_process(unit, "results"):
            self.verify(unit)

    def in_process(self, unit, what):
        """Whether the unit's complete results ("results") or its verifier record ("verified") were made for
        exactly its state now; False when anything about it cannot be read."""
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        sys.dont_write_bytecode = True
        import apply as ap
        import results as res
        stage = self.home / "staging" / unit
        try:
            plan = ap.unit_plan(self.home, self.live.resolve(), self.project, unit)
            now = res.bound_to(plan, self.live.resolve())
            if what == "results":  # results the verifier would reuse, so it starts no session here
                data = res.load_results(stage / "RESULTS.json")
                sha = res.o.file_sha(stage / "RESULTS.json")
                record = self.home / "local" / "runs" / unit / f"record-{sha[:16]}.json"
                return data["complete"] is True and data["bound"] == now and record.is_file()
            data = json.loads((stage / "VERIFY.json").read_text())
            sha = res.o.file_sha(stage / "RESULTS.json")
            return data["bound"] == now and data["cases"].get("results_sha256") == sha
        except (Exception, SystemExit):
            return False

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
