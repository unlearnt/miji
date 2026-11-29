"""miji source git: every git command miji runs on a source, set up so nothing from inside or outside the
repository can execute. Python 3 stdlib only; used by sources.py.

No hooks, no filesystem monitor, no filters of any kind (clones are made without a checkout, `* -filter` is written
to `.git/info/attributes`, which outranks the repository's own `.gitattributes`, and only then are files checked
out), no `ext::` transport, no upload-pack command from the clone's configuration, no submodules, and no prompts.
"""
import os, re, subprocess, sys
from pathlib import Path

GIT_SAFE = ["git", "-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false",
            "-c", "filter.lfs.smudge=", "-c", "filter.lfs.process=", "-c", "filter.lfs.required=false",
            "-c", "protocol.ext.allow=never", "-c", "submodule.recurse=false", "-c", "core.pager=cat",
            "-c", "diff.external=", "-c", "core.alternateRefsCommand=", "-c", "uploadpack.packObjectsHook="]
# Keys of a clone's own configuration that name a program git would run, or send it elsewhere: a source is outside
# text and never chooses one. Found in the clone's .git/config or .git/config.worktree (which git reads when
# extensions.worktreeConfig is set), they are refused before git runs there; include.path and includeIf are among
# them, so no other file's settings are ever followed.
PROGRAM_KEYS = re.compile(r"^(core\.(sshcommand|gitproxy|fsmonitor|hookspath|pager|editor|askpass|alternaterefscommand)"
                          r"|sequence\.editor|credential\..*|diff\..*\.(command|textconv)|diff\.external|difftool\..*"
                          r"|mergetool\..*|merge\..*\.driver|filter\..*|gpg\..*program|protocol\..*|url\..*"
                          r"|remote\..*\.(uploadpack|receivepack|vcs|proxy|pushurl)|uploadpack\..*|include\..*"
                          r"|includeif\..*|alias\..*|http\..*proxy.*|http\.proxy|core\.worktree)$", re.I)
NETWORK = ("clone", "fetch", "pull", "ls-remote")
UPLOAD_PACK = "--upload-pack=git-upload-pack"  # never a command from the clone's configuration
GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1", "GIT_ASKPASS": "echo", "SSH_ASKPASS": "echo"}
GIT_TIMEOUT_SECONDS = 600
GIT_SECONDS = 30  # reading a local configuration file
NO_ATTRIBUTES = "* -filter -diff -merge\n"
COMMIT = re.compile(r"^[0-9a-f]{40,64}$")
REWRITTEN = ("fast-forward", "unrelated histories", "diverg")

class GitFailed(Exception):
    pass

LOCAL_FILES = ("config", "config.worktree")  # the clone's own settings files, in its .git folder

def local_config(clone):
    """[(key, value)] of the clone's own settings (.git/config and .git/config.worktree), each read by git with
    nothing else applied; [] when there are none."""
    found = []
    for path in (Path(clone) / ".git" / f for f in LOCAL_FILES):
        if not path.is_file():
            continue
        p = subprocess.run([*GIT_SAFE, "config", "--file", str(path), "--null", "--list"], capture_output=True,
                           text=True, env={**os.environ, **GIT_ENV}, stdin=subprocess.DEVNULL, timeout=GIT_SECONDS)
        pairs = [e.split("\n", 1) for e in p.stdout.split("\0") if e]
        found += [(k, v[0] if v else "") for k, *v in pairs]
    return found

def refuse_programs(clone):
    """A clone whose own configuration names a program is not used: that would let the source, or whoever edited
    the clone, choose what runs. Its .git must be a plain folder: a `gitdir:` file or a link sends git to settings
    read from elsewhere."""
    git = Path(clone) / ".git"
    if git.is_symlink() or not git.is_dir() or (git / "commondir").exists():
        raise GitFailed(f"The clone at {clone} has a .git that is not a plain folder; its settings would be read from "
                        "elsewhere. Remove the source and add it again.")
    bad = sorted({k for k, _ in local_config(clone) if PROGRAM_KEYS.match(k)})
    if bad:
        raise GitFailed(f"The clone at {clone} names programs in its configuration ({', '.join(bad)}); miji runs no "
                        "program a source chooses. Remove the source and add it again.")

def check_confined(args, cwd):
    """In a confined run, every address git would contact must be a local folder inside the run."""
    import confined
    if not confined.active() or not args or args[0] not in NETWORK:
        return
    if "--" in args:
        confined.check_address(args[args.index("--") + 1])
    if cwd is not None:
        for key, value in local_config(cwd):
            if key.lower().startswith("remote.") and key.lower().endswith(".url"):
                confined.check_address(value)

def run(args, cwd=None, timeout=GIT_TIMEOUT_SECONDS, binary=False):
    """git's output (as bytes, unstripped, with `binary`), or GitFailed with its message."""
    import confined
    if cwd is not None:
        refuse_programs(cwd)
    check_confined(args, cwd)
    try:
        p = subprocess.run([*GIT_SAFE, *confined.git_settings(), *args], cwd=cwd, capture_output=True, text=not binary, timeout=timeout,
                           env={**os.environ, **GIT_ENV}, stdin=subprocess.DEVNULL,
                           **({} if binary else {"errors": "replace"}))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitFailed(f"git could not run ({e}).")
    if p.returncode:
        err = p.stderr.decode("utf-8", "replace") if binary else p.stderr
        raise GitFailed(f"git {' '.join(args[:2])} failed: {err.strip() or ('' if binary else p.stdout.strip())}")
    return p.stdout if binary else p.stdout.strip()

def git(args, cwd=None):
    try:
        return run(args, cwd)
    except GitFailed as e:
        sys.exit(str(e))

def no_attributes(clone):
    """Turn off every filter, diff and merge driver the repository's attributes could select."""
    info = clone / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "attributes").write_text(NO_ATTRIBUTES, encoding="utf-8")

def clone(address, dest, commit=None):
    """Clone the default branch's tip without a checkout, turn off filters, then check out HEAD, or `commit`
    (fetched alone where the remote allows it). Returns a note for the person, or None."""
    git(["clone", UPLOAD_PACK, "--no-checkout", "--depth", "1", "--no-recurse-submodules", "--quiet", "--", address,
         str(dest)])
    no_attributes(dest)
    note = fetch_commit(dest, commit) if commit else None
    git(["reset", "--hard", "--quiet", commit or "HEAD"], dest)
    return note

def fetch_commit(clone_dir, commit):
    """Make `commit` present: just that commit where the remote allows a request for it, else every branch's
    whole history. Stops when the source no longer has it."""
    note = None
    if not has_commit(clone_dir, commit):
        try:
            run(["fetch", UPLOAD_PACK, "--depth", "1", "--quiet", "--no-recurse-submodules", "origin", commit], clone_dir)
        except GitFailed:
            try:
                run(["fetch", UPLOAD_PACK, "--unshallow", "--quiet", "--no-recurse-submodules", "origin",
                     "+refs/heads/*:refs/remotes/origin/*"], clone_dir)
            except GitFailed as e:
                sys.exit(str(e))
            note = ("The source does not allow fetching one commit, so the whole history of every branch was "
                    "fetched to find the recorded one.")
    if not has_commit(clone_dir, commit):
        sys.exit(f"The commit recorded in sources.json ({commit}) is no longer in the source.")
    return note

def head(clone_dir):
    return git(["rev-parse", "HEAD"], clone_dir)

def has_commit(clone_dir, commit):
    if not COMMIT.match(commit or ""):
        return False
    try:
        run(["cat-file", "-e", f"{commit}^{{commit}}"], clone_dir)
        return True
    except GitFailed:
        return False

def address_used(clone_dir):
    """The address git really fetches from: a url.insteadOf rule in the person's git configuration can rewrite it."""
    try:
        return run(["ls-remote", "--get-url", "origin"], clone_dir)
    except GitFailed:
        return None

def branch_problem(clone_dir):
    """Why the clone cannot follow a branch of the source, or None: a detached HEAD, or a branch with no
    branch of the source behind it."""
    try:
        branch = run(["symbolic-ref", "--quiet", "--short", "HEAD"], clone_dir)
    except GitFailed:
        return (f"The clone is not on a branch (it is at {head(clone_dir)}), so pull has no branch to follow. "
                "Remove the source and add it again to follow its default branch.")
    try:
        run(["rev-parse", "--abbrev-ref", "--end-of-options", f"{branch}@{{upstream}}"], clone_dir)
    except GitFailed:
        return (f"The clone is on its own branch {branch}, which follows no branch of the source. Remove the "
                "source and add it again to follow its default branch.")
    return None

def off_branch(clone_dir):
    """The source's branches holding the clone's commit, when that is not the branch pull follows; else None."""
    try:
        run(["fetch", UPLOAD_PACK, "--quiet", "--no-recurse-submodules", "origin",
             "+refs/heads/*:refs/remotes/origin/*"], clone_dir)
        holding = run(["branch", "--remotes", "--format=%(refname:short)", "--contains", "HEAD"], clone_dir).split()
        followed = run(["rev-parse", "--abbrev-ref", "HEAD@{upstream}"], clone_dir)
    except GitFailed:
        return None
    others = [b.split("/", 1)[-1] for b in holding if b != followed and not b.endswith("/HEAD")]
    if not others or followed in holding:
        return None
    return (f"The clone is at {head(clone_dir)}, which is on {', '.join(others)}, not on "
            f"{followed.split('/', 1)[-1]}, the branch pull follows (a commit restored from another branch). Remove "
            "the source and add it again to follow the default branch.")

def pull(clone_dir):
    """Fast-forward the clone. A shallow clone that cannot fast-forward is deepened once and tried again; the
    first error is the one reported, with what it means."""
    no_attributes(clone_dir)
    problem = branch_problem(clone_dir)
    if problem:
        sys.exit(problem)
    args = ["pull", UPLOAD_PACK, "--ff-only", "--no-rebase", "--quiet", "--no-recurse-submodules"]
    try:
        return run(args, clone_dir)
    except GitFailed as first:
        error = first
    if run(["rev-parse", "--is-shallow-repository"], clone_dir) == "true":
        try:
            run(["fetch", UPLOAD_PACK, "--unshallow", "--quiet", "--no-recurse-submodules"], clone_dir)
            return run(args, clone_dir)
        except GitFailed:
            pass
    if any(w in str(error) for w in REWRITTEN):
        elsewhere = off_branch(clone_dir)
        first = str(error).splitlines()[0] if str(error) else ""
        sys.exit(elsewhere or "The source's history was rewritten (a force-push), so the clone cannot fast-forward: "
                 f"remove the source and add it again. Nothing was changed. (git said: {first})")
    sys.exit(str(error))

def changed_files(clone_dir, old, new):
    """Paths changed between two commits, or None when the old commit is not in the clone."""
    if new == old:
        return []
    if not has_commit(clone_dir, old):
        return None
    return git(["diff", "--name-only", "--no-renames", "--end-of-options", old, new], clone_dir).splitlines()

def fetch(clone_dir):
    """Bring the source's branches into the clone's remote-tracking refs, moving nothing the clone has checked out."""
    run(["fetch", UPLOAD_PACK, "--quiet", "--no-tags", "--no-recurse-submodules", "origin",
         "+refs/heads/*:refs/remotes/origin/*"], clone_dir)

def has_path(clone_dir, commit, path):
    """True when the commit holds a SKILL.md at `path` (the skill folder's path in the source)."""
    where = "SKILL.md" if path in (".", "") else f"{path.rstrip('/')}/SKILL.md"
    try:
        run(["cat-file", "-e", f"{commit}:{where}"], clone_dir)
        return True
    except GitFailed:
        return False

def followed_branch(clone_dir):
    """The branch of the source the clone follows (`main` for origin/main), or None."""
    try:
        return run(["rev-parse", "--abbrev-ref", "HEAD@{upstream}"], clone_dir).split("/", 1)[-1]
    except GitFailed:
        return None
