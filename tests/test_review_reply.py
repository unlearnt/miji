"""The review servers answer a submit before they stop: a reply that is slow to go out (here delayed on purpose by a
sitecustomize module on the server's path) still reaches the page, so it never falls back to copying the answer."""
import subprocess
import sys
import urllib.error
import urllib.request

from support import SUMMARY, TOOL, Sandbox, write

SLOW_REPLY = ("import http.server, time\n"
              "_end = http.server.BaseHTTPRequestHandler.end_headers\n"
              "def end_headers(self):\n"
              "    if self.command == 'POST':\n"
              "        time.sleep(2.5)\n"
              "    _end(self)\n"
              "http.server.BaseHTTPRequestHandler.end_headers = end_headers\n")


class SlowReply(Sandbox):
    def setUp(self):
        super().setUp()
        site = write(self.root / "slow-site" / "sitecustomize.py", SLOW_REPLY).parent
        self.env["PYTHONPATH"] = str(site)
        self.doc = write(self.root / "spec.md", "spec\n")

    def serve(self, *cmd):
        proc = subprocess.Popen([sys.executable, str(TOOL), *map(str, cmd)], env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.kill)
        line = proc.stdout.readline()
        return proc, line[line.index("http://"):].strip()

    def post(self, url, rid):
        body = f"MIJI REVIEW {rid} round 1 nonce {self.nonce(rid)}\nDECISION: approved\n".encode()
        try:
            return urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST"), timeout=15).status
        except (urllib.error.URLError, ConnectionError, OSError) as e:
            return repr(e)

    def test_the_review_page_server_replies_before_it_exits(self):
        proc, url = self.serve("review", "--home", self.home, "--id", "u-spec", "--title", "t", "--summary", *SUMMARY,
                               "--no-open", "--wait", "--timeout", "30", "--doc", "Spec", self.doc)
        self.assertEqual(self.post(url + "feedback", "u-spec"), 204)
        proc.communicate(timeout=30)

    def test_the_pending_decisions_server_replies_before_it_exits(self):
        (self.home / "staging" / "a").mkdir(parents=True)  # a unit in flight, so its review waits
        self.review("a-spec", "--doc", "Spec", self.doc)
        proc, url = self.serve("reviews", "--home", self.home, "--no-open", "--wait", "--timeout", "30",
                               "--grace", "0")
        self.assertEqual(self.post(url + "a-spec/feedback", "a-spec"), 204)
        proc.communicate(timeout=30)


if __name__ == "__main__":
    import unittest
    unittest.main()
