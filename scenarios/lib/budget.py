"""What a scenario run may spend, and what it spent. Every session the harness starts (an agent's turn, the person,
the grader, the preflight) first reserves an allowance from the whole run's cap, shared fairly among the workers
running at that moment, and is started with that allowance as the tool's own budget flag (--max-budget-usd). What
it reports is then counted and the reservation let go. Test sessions miji starts inside a turn are capped each by the
confinement file and watched while the turn runs: when their recorded spend passes the turn's allowance, the turn's
process group is stopped. Past the run's cap every session is stopped and the run ends over budget."""
import json, threading
from pathlib import Path

import sessions as s

MIN_ALLOWANCE_USD = 0.01  # below this a session is not started: there is nothing left to spend
PERSON_USD, GRADER_USD, PREFLIGHT_USD = 0.05, 0.25, 0.05

class Budget:
    """The whole run's spending, shared by every scenario run."""
    def __init__(self, cap):
        self.cap, self.spent, self.reserved, self.active = cap, 0.0, 0.0, 0
        self.lock, self.over = threading.Lock(), False

    def left(self):
        return max(0.0, self.cap - self.spent - self.reserved)

    def reserve(self, want):
        """An allowance of at most `want`, and of no more than a fair share of what is left; 0 when nothing is."""
        with self.lock:
            share = self.left() / max(1, self.active)
            allowance = round(min(want, share), 4)
            if allowance < MIN_ALLOWANCE_USD:
                self.mark_over()
                return 0.0
            self.reserved += allowance
            return allowance

    def settle(self, allowance, spent):
        with self.lock:
            self.reserved = max(0.0, self.reserved - allowance)
            self.spent = round(self.spent + spent, 6)
            if self.spent > self.cap:
                self.mark_over()

    def mark_over(self):
        if not self.over:
            self.over = True
            threading.Thread(target=s.stop_all, kwargs={"grace": s.KILL_AFTER_SECONDS}, daemon=True).start()

    def joined(self, n):
        with self.lock:
            self.active = max(0, self.active + n)

def nested_cost(run):
    """What the test sessions miji started in the run cost so far (the runner lists each one when it ends)."""
    path = Path(run["mijidir"]) / "local" / "runs" / "sessions.jsonl"
    if not path.is_file():
        return 0.0
    total = 0.0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            total += float(json.loads(line).get("cost_usd", 0))
        except (ValueError, TypeError, AttributeError):
            continue
    return round(total, 6)

class Spend:
    """One scenario run's spending: the agent's turns read both ways (total_cost_usd per invocation, and as if it
    were cumulative across --resume; the larger, per invocation, is what is counted), the person, the grader, the
    preflight's share and the nested test sessions."""
    def __init__(self, budget, cap):
        self.budget, self.cap, self.reported = budget, cap, []
        self.person = self.grader = self.nested = 0.0

    def total(self):
        return round(sum(self.reported) + self.person + self.grader + self.nested, 6)

    def left(self):
        return max(0.0, self.cap - self.total())

    def session(self, kind, want, start):
        """Reserve, start the session with its allowance (`start(allowance)` returns what it reported), count it."""
        allowance = self.budget.reserve(min(want, self.left()))
        if not allowance:
            return None, 0.0
        result, usd = start(allowance)
        self.count(kind, usd)
        self.budget.settle(allowance, usd)
        return result, usd

    def count(self, kind, usd):
        if kind == "agent":
            self.reported.append(usd)
        else:
            setattr(self, kind, round(getattr(self, kind) + usd, 6))

    def nested_now(self, run):
        """Count nested spend not yet counted; returns how much was new."""
        new = max(0.0, nested_cost(run) - self.nested)
        if new:
            self.count("nested", new)
            self.budget.settle(0.0, new)
        return new

    def record(self):
        return {"agent_per_turn_reported": self.reported, "agent_if_per_invocation": round(sum(self.reported), 6),
                "agent_if_cumulative": self.reported[-1] if self.reported else 0.0, "person": self.person,
                "grader": self.grader, "nested_test_sessions": self.nested, "counted": self.total(), "cap": self.cap}
