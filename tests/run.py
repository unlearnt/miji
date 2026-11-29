"""Run the tests in parallel, one Python process per test class. Standard library only.

    python3 tests/run.py            every test; workers: one per core, at most 16
    python3 tests/run.py -j 4       four workers (any number from 1 up; -j overrides the cap of 16)
    python3 tests/run.py runner     only the test files whose name contains "runner"
    python3 tests/run.py --slow 5   also list everything that took 5 seconds or more

Each test builds its own throwaway project in a temporary folder, so classes share no state and can run side by
side. Tests that have to wait (a timeout, a server's grace period, a killed session) live in classes of their own,
so a waiting test holds one worker and never the tests around it. A class that took SPLIT_SECONDS or more on each of
the last two runs is run one test per process (a split class records its slowest single test, so it goes back to
running whole once no test of it is slow, and one loaded run never changes the plan), and what took longest is
started first, so several waiting tests wait at the same time. Timings and compiled bytecode live in a folder of
this user's only (mode 0700, owned by them, refused otherwise) in the temporary folder, never in the repository; the
scripts and tests are compiled into it once, with hashes checked against each source file, by a warm-up that runs
isolated (`-I`) from the scripts folder, so each of the many commands a test runs does not compile them again. Timings and bytecode only decide speed, never the result: the counts come from what each process
reports, a test file that cannot be imported is reported as failed, and the result is the same as
`python3 -m unittest discover -s tests`.
"""
import argparse, hashlib, json, os, re, stat, subprocess, sys, tempfile, time, traceback, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_WORKERS = 16
CLASS_TIMEOUT_SECONDS = 600
SPLIT_SECONDS = 8  # a class slower than this is waiting on something: run its tests side by side
SCRIPTS = HERE.parent / "skills" / "miji" / "scripts"
# Standard library modules the tests and scripts import late. With a bytecode folder set, Python looks for the standard
# library's bytecode there too, so whatever the warm-up does not import is compiled again by every process that cannot
# write it (PYTHONDONTWRITEBYTECODE, or a script that turns writing off).
STDLIB = ("unittest.mock", "urllib.request", "urllib.error", "http.client", "http.server", "concurrent.futures",
          "shlex", "argparse", "difflib", "secrets", "webbrowser", "py_compile", "tempfile", "heapq", "fcntl",
          "unicodedata", "hashlib", "socketserver", "email.parser", "importlib.util")
# The warm-up: compile every script and test with checked hashes into the bytecode folder, then import what the
# scripts import (the standard library's bytecode is written there too). Run isolated, from the scripts folder.
WARM = ("import importlib, py_compile, sys; from pathlib import Path; scripts, tests, prefix = sys.argv[1:4]; "
        "sys.pycache_prefix = prefix; mode = py_compile.PycInvalidationMode.CHECKED_HASH; "
        "[py_compile.compile(str(f), invalidation_mode=mode, doraise=True) for d in (scripts, tests) "
        "for f in sorted(Path(d).glob('*.py'))]; sys.path.insert(0, scripts); import organizer; "
        "sys.dont_write_bytecode = False; organizer.parser(); "
        "[importlib.import_module(f.stem) for f in sorted(Path(scripts).glob('*.py'))]; sys.path.insert(0, tests); "
        "[importlib.import_module(m) for m in (*STDLIB, *(f.stem for f in sorted(Path(tests).glob('*.py')) "
        "if f.stem != 'run'))]".replace("STDLIB", repr(STDLIB)))

def private_folder():
    """This checkout's folder inside MIJI-TESTS-<uid> in the temporary folder: created with mode 0700, and refused
    when it is a link, is not this user's, or others may write to it (bytecode there is run by every test)."""
    base = Path(tempfile.gettempdir()) / f"miji-tests-{getattr(os, 'getuid', lambda: 'user')()}"
    try:
        base.mkdir(mode=0o700)
    except FileExistsError:
        pass
    st = os.lstat(base)
    mine = not hasattr(os, "getuid") or st.st_uid == os.getuid()
    if not stat.S_ISDIR(st.st_mode) or not mine or stat.S_IMODE(st.st_mode) & 0o077:
        sys.exit(f"{base} is not a private folder of yours (a link, someone else's, or open to others). Remove it, "
                 "or set TMPDIR to a folder of your own, and run again.")
    folder = base / hashlib.sha256(str(HERE).encode()).hexdigest()[:12]
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder

def warm_command(folder):
    """(argv, cwd) of the warm-up: isolated, so nothing in the current folder, PYTHONPATH or the temporary folder is
    imported, and run from the scripts folder."""
    return [sys.executable, "-I", "-c", WARM, str(SCRIPTS), str(HERE), str(folder / "bytecode")], str(SCRIPTS)

RAN = re.compile(r"^Ran (\d+) tests? in ", re.M)
OUTCOME = re.compile(r"^(OK|FAILED)(?: \((.*)\))?\s*$", re.M)

def classes(module_names):
    """Every test class as 'module.Class' with the names of its tests, and the modules that could not be loaded
    (module name -> the error), which are run whole so their own process reports the failure."""
    sys.path.insert(0, str(HERE))
    found, broken = {}, {}
    for module in module_names:
        try:
            suite = unittest.defaultTestLoader.loadTestsFromName(module)
        except (Exception, SystemExit):  # a SyntaxError, or anything a module raises (or exits with) on import
            broken[module] = traceback.format_exc()
            continue
        for test in iter_tests(suite):
            if type(test).__name__ == "_FailedTest":  # the import failed inside the loader
                broken[module] = getattr(test, "_exception", "") or "the module could not be loaded"
                continue
            found.setdefault(f"{module}.{type(test).__name__}", []).append(test._testMethodName)
    return found, broken

def iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item

def history_of(value):
    """The recorded times of a name, oldest first: a list, or a single number from an older timings file."""
    if isinstance(value, (int, float)):
        return [float(value)]
    return [float(v) for v in value] if isinstance(value, list) else []

def is_slow(value):
    """Slow on each of the last two runs: one loaded run never splits a class."""
    found = history_of(value)
    return len(found) >= 2 and min(found[-2:]) >= SPLIT_SECONDS

def units(tests_by_class, before):
    """What to run, each with the number of tests it should run: a whole class, or each test of a class that was
    slow on each of the last two runs."""
    out = {}
    for cls, tests in tests_by_class.items():
        if is_slow(before.get(cls)) and len(tests) > 1:
            out.update({f"{cls}.{name}": 1 for name in tests})
        else:
            out[cls] = len(tests)
    return out

def last_time(value):
    found = history_of(value)
    return found[-1] if found else None

def counts_of(output):
    """(ran, failures, errors, skipped) from unittest's summary, or None when there is none."""
    ran, outcome = RAN.findall(output), OUTCOME.findall(output)
    if not ran or not outcome:
        return None
    detail = dict(part.split("=") for part in outcome[-1][1].split(", ") if "=" in part)
    n = lambda key: int(detail.get(key, 0))
    return int(ran[-1]), n("failures") + n("unexpected successes"), n("errors"), n("skipped")

def warm_bytecode(folder):
    """Compile the scripts and tests once. The scripts never write bytecode themselves (organizer.py turns it off),
    so without this every command a test runs would compile them all again. Only speed depends on it."""
    argv, cwd = warm_command(folder)
    subprocess.run(argv, cwd=cwd, capture_output=True, timeout=120)

def run_one(name, expected, folder):
    """Run one unit in its own process: (name, ok, seconds, counts, output)."""
    started = time.time()
    env = {**os.environ, "PYTHONPYCACHEPREFIX": str(folder / "bytecode")}
    try:
        p = subprocess.run([sys.executable, "-m", "unittest", name], cwd=HERE, env=env, capture_output=True,
                           text=True, timeout=CLASS_TIMEOUT_SECONDS)
        ok, output = p.returncode == 0, p.stderr + p.stdout
    except subprocess.TimeoutExpired as e:
        ok, output = False, f"timed out after {CLASS_TIMEOUT_SECONDS} s\n{e.stderr or ''}"
    counts = counts_of(output)
    if ok and (counts is None or counts[0] != expected):
        ok, output = False, f"expected {expected} tests to run, the process reported {counts and counts[0]}\n{output}"
    return name, ok, time.time() - started, counts or (0, 0, 1, 0), output

def load_timings(path):
    """The recorded times per name; anything unreadable or of the wrong shape counts as no timings."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    good = lambda v: all(isinstance(x, (int, float)) and x >= 0 for x in history_of(v)) and history_of(v)
    return {k: history_of(v) for k, v in data.items() if isinstance(k, str) and good(v)}

def timings_after(before, results, todo, tests_by_class):
    """The last two times of each name. A class run whole records its time; a split class records its slowest
    single test, which stays over the threshold only while one of its tests really waits. Names of test files not run
    this time keep their times while the file exists; a name that no longer exists is dropped."""
    now = {name: seconds for name, _, seconds, _, _ in results}
    for name in todo:
        cls = name.rsplit(".", 1)[0]
        if cls in tests_by_class and name not in tests_by_class:
            now[cls] = max(now.get(cls, 0), now[name])
    run_now = {name.split(".", 1)[0] for name in todo}
    other_files = {p.stem for p in HERE.glob("test_*.py")} - run_now
    kept = {k: v for k, v in before.items() if k.split(".", 1)[0] in other_files}
    return {**kept, **{k: [*history_of(before.get(k))[-1:], round(v, 2)] for k, v in now.items()}}

def save_timings(path, data):
    try:
        path.write_text(json.dumps(data))
    except OSError:
        pass

def report(results, workers, wall, slow):
    failed = [r for r in results if not r[1]]
    for name, _, _, _, output in failed:
        print(f"\n===== {name} FAILED =====\n{output.rstrip()}")
    by_time = sorted(results, key=lambda r: -r[2])
    if slow is not None:
        print("\nWhat took {:g} s or more:".format(slow))
        for name, _, seconds, counts, _ in by_time:
            if seconds >= slow:
                print(f"  {seconds:6.1f}s  {name} ({counts[0]} test{'s' if counts[0] != 1 else ''})")
    ran, failures, errors, skipped = (sum(r[3][i] for r in results) for i in range(4))
    print(f"\nRan {ran} tests in {len(results)} processes in {wall:.0f}s with {workers} worker"
          f"{'s' if workers != 1 else ''} ({sum(r[2] for r in results):.0f}s of work). Slowest: "
          + ", ".join(f"{r[0]} {r[2]:.0f}s" for r in by_time[:3]) + ".")
    extra = ", ".join(f"{k}={v}" for k, v in (("failures", failures), ("errors", errors), ("skipped", skipped)) if v)
    print(("FAILED: " + ", ".join(r[0] for r in failed) + (f" ({extra})" if extra else "")) if failed
          else "OK" + (f" ({extra})" if extra else ""))
    return 1 if failed else 0

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*", help="run only the test files whose name contains one of these words")
    ap.add_argument("-j", "--workers", type=int, default=min(MAX_WORKERS, os.cpu_count() or 1))
    ap.add_argument("--slow", type=float, metavar="SECONDS", help="list everything that took this long or longer")
    a = ap.parse_args()
    if a.workers < 1:
        ap.error("-j needs at least one worker")
    modules = sorted(p.stem for p in HERE.glob("test_*.py"))
    modules = [m for m in modules if not a.only or any(word in m for word in a.only)]
    if not modules:
        sys.exit("No test file matches.")
    folder = private_folder()
    sys.pycache_prefix = str(folder / "bytecode")  # before any test module is imported here
    timings = folder / "timings.json"
    before = load_timings(timings)
    warm_bytecode(folder)
    tests_by_class, broken = classes(modules)
    todo = units(tests_by_class, before)
    todo.update({m: 0 for m in broken})  # run whole, so its own process shows the import error
    order = sorted(todo, key=lambda n: -(last_time(before.get(n)) or CLASS_TIMEOUT_SECONDS))  # slowest, never-timed first
    started = time.time()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        results = list(pool.map(lambda n: run_one(n, todo[n], folder), order))
    save_timings(timings, timings_after(before, results, todo, tests_by_class))
    results = [(n, ok and n not in broken, s, c, out + (f"\n{broken[n]}" if n in broken and ok else ""))
               for n, ok, s, c, out in results]  # a module that failed to load here never counts as passed
    sys.exit(report(results, a.workers, time.time() - started, a.slow))

if __name__ == "__main__":
    main()
