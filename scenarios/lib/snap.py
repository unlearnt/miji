"""Snapshots of folders, taken before a run, at each turn's end, at each review page and after it: every file's mode
and sha256, every folder's mode (so an added empty folder or a mode change shows), and every link as where it
points; a link is never followed. Only .DS_Store is ignored, and any path prefix a caller names (`ignore`). A file
that cannot be read is recorded as such, never an error. A name in `ignore` ending in * is a prefix."""
import hashlib, os, stat
from pathlib import Path

SKIP = {".DS_Store"}

def entry(p):
    try:
        st = os.lstat(p)
        if stat.S_ISLNK(st.st_mode):
            return "l:" + os.readlink(p)
        mode = oct(stat.S_IMODE(st.st_mode))
        if stat.S_ISDIR(st.st_mode):
            return f"d:{mode}"
        if not stat.S_ISREG(st.st_mode):
            return f"x:{mode}"
        return f"f:{mode}:" + hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError as e:
        return f"u:{e.errno}"

def tree(folder, ignore=()):
    """{relative path: entry} of everything under `folder`; {} when it is not there."""
    root, found = Path(folder), {}
    if not root.is_dir() or root.is_symlink():
        return {"": entry(root)} if os.path.lexists(root) else {}
    skipped = lambda rel: any(rel == i or rel.startswith(i + "/") or i.endswith("*") and rel.startswith(i[:-1])
                              for i in ignore)
    for d, dirs, names in os.walk(root, onerror=lambda e: found.__setitem__(f"!{e.filename}", f"u:{e.errno}")):
        for n in list(dirs):
            rel = (Path(d) / n).relative_to(root).as_posix()
            if n in SKIP or skipped(rel):
                dirs.remove(n)
                continue
            found[rel] = entry(Path(d) / n)
            if found[rel].startswith("l:"):
                dirs.remove(n)
        for n in names:
            rel = (Path(d) / n).relative_to(root).as_posix()
            if n not in SKIP and not skipped(rel):
                found[rel] = entry(Path(d) / n)
    return found

def differences(a, b):
    """The paths that differ between two trees, sorted."""
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
