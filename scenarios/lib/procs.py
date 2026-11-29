"""Finding what a scenario run left running, beyond its sessions' process groups: every process the harness starts
for a run carries MIJI_SCENARIO_RUN=<run id>:<token> in its environment, and a child that put itself in a new
session (setsid, a daemon) still carries it. `ps eww` shows a process's environment on macOS and Linux, for this
user's own processes; where it cannot be read, such a child is not found (said in the README)."""
import os, signal, subprocess, time
from pathlib import Path

MARKER = "MIJI_SCENARIO_RUN"
KILL_AFTER_SECONDS = 2

def from_proc(value):
    """Linux: every readable /proc/<pid>/environ."""
    found = []
    for d in Path("/proc").iterdir():
        try:
            if d.name.isdigit() and f"{MARKER}={value}".encode() in (d / "environ").read_bytes():
                found.append(int(d.name))
        except OSError:
            continue
    return [p for p in found if p != os.getpid()]

def marked(value):
    """The pids of this user's processes whose environment carries MARKER=<value...>; [] where it cannot be read
    (see available())."""
    if Path("/proc/self/environ").is_file():
        return from_proc(value)
    try:
        p = subprocess.run(["ps", "eww", "-x", "-o", "pid=", "-o", "command="], capture_output=True, text=True,
                           timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in p.stdout.splitlines():  # a match in a command's own arguments is not one: ours never carry it
        pid, _, rest = line.strip().partition(" ")
        if f"{MARKER}={value}" in rest and pid.isdigit() and int(pid) != os.getpid():
            found.append(int(pid))
    return found

AVAILABLE = []

def available():
    """Whether this machine shows a process's environment to its owner (macOS may not): checked once on a probe."""
    if not AVAILABLE:
        import secrets, sys
        value = f"probe-{secrets.token_hex(4)}"
        probe = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"],
                                 env={**os.environ, MARKER: value})
        time.sleep(0.2)
        AVAILABLE.append(probe.pid in marked(value))
        probe.kill()
        probe.wait()
    return AVAILABLE[0]

def end(pids, grace=KILL_AFTER_SECONDS):
    """SIGTERM, then SIGKILL after `grace` seconds to whatever is still there."""
    for sig in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        for pid in pids:
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        if sig == signal.SIGTERM and pids:
            time.sleep(grace)
            pids = [p for p in pids if alive(p)]

def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
