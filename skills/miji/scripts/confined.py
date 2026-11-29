"""miji confined: what a confined run may reach, in one place. Python 3 stdlib only.

The scenario harness (scenarios/) runs miji in a throwaway project and writes a file, CONFINED, beside the installed
skill (LIVE/miji/CONFINED, where install.sh writes INSTALLED; the session may not edit that folder). This module
reads it relative to its own location, never from the environment. The installer never writes it, and this
repository's own skills/miji/ never holds one. With no such file nothing here does anything. The file is lines of
`key: value`:

  root: <folder>             a folder the run may touch (the scratch project, the fake home, the stand-in sources)
  deny: <folder>             a folder test sessions miji starts must also deny (the real home, this repository)
  browser: <file>            the stand-in browser, the only one a page may be shown to
  scratch: <folder>          the folder the harness made for this run, inside the system's temporary folders
  session_budget_usd: <n>    what one test session miji starts may spend (passed as the tool's budget flag)
  test_workers: <n>          at most this many test sessions at once
  grader_model: <id>         the full model id of every grading session miji starts

Under it:
- a custom session or grader command, --i-own-this-command and --allow-shell are refused;
- every path miji reads or copies from must resolve inside the roots, and `~user/...` is never expanded;
- a source address must be a local folder inside them, and git may use only the file protocol;
- a page waits only for the stand-in browser, and --no-open is refused.
A file that cannot be read, has no root, names a root outside the harness's scratch folder, or a scratch folder
outside the system's temporary folders, fails closed: every check refuses, saying why. So does a scenario run (the
harness's marker in the environment) whose scripts have no file beside them.
"""
import os, re, sys
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "CONFINED"
TEMP_FOLDERS = ("/tmp", "/var/tmp", "/var/folders", "/private/tmp", "/private/var/folders")
REMOTE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*::|^[A-Za-z][A-Za-z0-9+.-]*://|^[^/\s]+@[^/\s]+:|^[^/\s]+:[^/]")
PATH_ARGS = ("home", "live", "root", "with_", "scores", "changes", "file", "emit_jobs", "collect", "source", "skill")

def temp_folders():
    return [Path(p).resolve() for p in TEMP_FOLDERS if os.path.isdir(p)]

def read_file():
    """{"root": [...], "deny": [...], "browser": [...], ...}; or a str saying why the file is broken."""
    try:
        if FILE.is_symlink() or not FILE.is_file():
            return "it is not a plain file"
        lines = FILE.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        return f"it cannot be read ({e})"
    found = {}
    for line in (l.strip() for l in lines if l.strip()):
        key, sep, value = line.partition(":")
        if not sep or not value.strip():
            return f"the line {line!r} is not `key: value`"
        found.setdefault(key.strip(), []).append(value.strip())
    roots = [Path(r) for r in found.get("root", [])]
    if not roots:
        return "it names no root"
    scratch = Path((found.get("scratch") or [""])[0])
    real_scratch = Path(os.path.abspath(scratch)).resolve()
    if not scratch.is_absolute() or not any(t in real_scratch.parents for t in temp_folders()):
        return f"its scratch folder {scratch} is not a folder inside the system's temporary folders"
    for r in roots:
        real = Path(os.path.abspath(r)).resolve()
        if not r.is_absolute() or real_scratch not in real.parents:
            return f"the root {r} is not a folder the harness made (inside {scratch})"
    if "test_workers" in found and not found["test_workers"][0].isdigit():
        return "test_workers is not a whole number"
    return found

MARKER = "MIJI_SCENARIO_RUN"  # set by the harness in every session it starts

def state():
    """None outside a confined run; else the file's contents, or why it is broken. Inside a scenario run (its marker
    in the environment) a copy of the scripts with no confinement file beside it is broken too: a session must not
    escape the confinement by running a second copy of miji it wrote elsewhere."""
    if not (FILE.exists() or FILE.is_symlink()):
        if os.environ.get(MARKER):
            return "this is a scenario run, and no confinement file is beside these scripts (a copy made elsewhere?)"
        return None
    return read_file()

def active():
    return state() is not None

def settings():
    """The confinement's settings; exits, refusing everything, when the file is broken."""
    found = state()
    if isinstance(found, str):
        sys.exit(f"This is a confined run, and its confinement file ({FILE}) is broken: {found}. Everything is refused.")
    return found

def folders():
    found = settings()
    return None if found is None else [Path(p) for p in found["root"]]

def refuse(what):
    if active():
        settings()
        sys.exit(f"{what} is refused in a confined run: it would let a session reach beyond the folders the run may "
                 "touch.")

def inside(path):
    real = Path(os.path.abspath(path)).resolve()
    return any(real == r.resolve() or r.resolve() in real.parents for r in folders())

def check_path(given, what):
    """Refuse, in a confined run, a path that is not inside the confined folders (after links), or `~user`."""
    if not active():
        return
    text = str(given)
    if other_users_home(text):
        sys.exit(f"{what} {text}: another user's home folder is never expanded in a confined run.")
    if not inside(Path(text).expanduser()):
        sys.exit(f"{what} {text} is outside the folders this confined run may touch; it is refused.")

def check_paths(paths, what):
    for p in paths:
        check_path(p, what)

def looks_like_path(value):
    return isinstance(value, str) and ("/" in value or os.sep in value or value.startswith((".", "~")))

ADDRESS_ARGS = ("url", "folder")  # with PATH_ARGS: every argument that names a path or an address

def other_users_home(text):
    """`~user` or `~user/...`: another user's home folder, which is never expanded."""
    return isinstance(text, str) and text.startswith("~") and not (text == "~" or text.startswith("~/"))

def refuse_other_homes(a):
    """Every path or address argument, confined or not: `~user` is refused with a message before anything expands
    it (expanding it reads another user's folder, or fails with a traceback for an unknown user)."""
    named = [(f"--{n.rstrip('_').replace('_', '-')}", v) for n in (*PATH_ARGS, *ADDRESS_ARGS)
             for v in (lambda x: x if isinstance(x, list) else [x])(getattr(a, n, None))]
    named += [("A file shown on a page,", p) for _, _, *paths in getattr(a, "items", None) or [] for p in paths]
    for what, value in named:
        if other_users_home(value):
            sys.exit(f"{what} {value}: another user's home folder is never expanded; give the path from / or "
                     "from your own home folder (~/...).")

def check_args(a):
    """Every path a command was given, in a confined run: --home, --live, and any other argument naming a path."""
    if not active():
        return
    for name in PATH_ARGS:
        values = getattr(a, name, None)
        for v in values if isinstance(values, list) else [values]:
            if name in ("home", "live") and v or looks_like_path(v):
                check_path(v, f"--{name.rstrip('_').replace('_', '-')}")
    for _, _, *paths in getattr(a, "items", None) or []:
        check_paths(paths, "A file shown on a page,")

def check_address(url):
    """A source address, in a confined run: a local folder inside the confined folders, nothing fetched."""
    if not active():
        return
    text = str(url)
    if text.startswith("file://"):  # a local folder in git's own form
        from urllib.parse import unquote, urlparse
        parsed = urlparse(text)
        if parsed.netloc not in ("", "localhost"):
            sys.exit(f"{url} names another machine; a confined run takes sources only from local folders.")
        text = unquote(parsed.path)
    elif REMOTE.match(text) or text.startswith("file:"):
        sys.exit(f"{url} is a network, ssh or transport address; a confined run takes sources only from local folders.")
    check_path(text, "--url")

def git_settings():
    """What every git call adds in a confined run: no protocol but the local file one."""
    return ["-c", "protocol.allow=never", "-c", "protocol.file.allow=always"] if active() else []

def check_browser():
    """In a confined run a page is shown only to the stand-in browser the harness named."""
    found = settings()
    if found is None:
        return
    browser, wanted = os.environ.get("BROWSER", ""), (found.get("browser") or [""])[0]
    if not wanted or browser != wanted or not os.path.isfile(browser) or not os.access(browser, os.X_OK):
        sys.exit(f"A confined run shows a page only to the stand-in browser ({wanted or 'none named'}); BROWSER is "
                 f"{browser or 'not set'}. No page was opened.")

def denied_folders():
    found = settings()
    return [Path(p) for p in found.get("deny", [])] if found else []

def session_budget():
    found = settings()
    return (found.get("session_budget_usd") or [None])[0] if found else None

def apply_settings(a):
    """In a confined run: test workers clamped to the file's number, and graders on the file's full model id."""
    found = settings()
    if not found:
        return
    if getattr(a, "workers", None) is not None and "test_workers" in found:
        a.workers = min(a.workers, int(found["test_workers"][0]))
    if hasattr(a, "grader_model") and found.get("grader_model"):
        a.grader_model = found["grader_model"][0]

def text(scratch, roots, deny, browser, session_budget_usd=None, test_workers=None, grader_model=None):
    lines = [f"scratch: {scratch}", *(f"root: {r}" for r in roots), *(f"deny: {d}" for d in deny),
             f"browser: {browser}",
             *([f"session_budget_usd: {session_budget_usd}"] if session_budget_usd is not None else []),
             *([f"test_workers: {test_workers}"] if test_workers is not None else []),
             *([f"grader_model: {grader_model}"] if grader_model else [])]
    return "\n".join(lines) + "\n"

def write(live, roots, deny, browser, session_budget_usd=None, scratch=None, test_workers=None, grader_model=None):
    """The harness's side: the confinement file for one throwaway project's installed miji. `scratch` is the folder
    the harness made for the run (every root lies inside it); by default the roots' common parent."""
    scratch = scratch or Path(os.path.commonpath([str(r) for r in roots])).parent
    body = text(scratch, roots, deny, browser, session_budget_usd, test_workers, grader_model)
    (Path(live) / "miji" / "CONFINED").write_text(body, encoding="utf-8")
    return body
