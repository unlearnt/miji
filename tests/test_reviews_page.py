"""One page for every decision waiting for the person: `reviews` builds an index of the waiting reviews, and with
--wait serves it and every waiting review from one local server, saving each answer as it arrives."""
import argparse
import http.client
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from support import SCRIPTS, SUMMARY, TOOL, Sandbox, write

sys.path.insert(0, str(SCRIPTS))

HOSTILE = '</script><img src=x onerror="alert(1)">'


class Pages(Sandbox):
    def build(self, rid, title="A page"):
        (self.home / "staging" / rid.rsplit("-", 1)[0]).mkdir(parents=True, exist_ok=True)  # a unit in flight
        doc = write(self.root / f"{rid}.md", "text\n")
        self.ok("review", "--home", self.home, "--id", rid, "--title", title, "--summary", *SUMMARY, "--no-open", "--doc", "Doc", doc)

    def index_data(self):
        html = (self.home / "reviews" / "index.html").read_text()
        found = re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)
        return json.loads(found.group(1)), html

    def three_states(self):
        self.build("a-spec")
        self.build("b-diff")
        self.feedback("b-diff")
        self.build("c-spec")
        self.feedback("c-spec", decision="changes-requested")


class Index(Pages):
    def test_the_index_lists_exactly_the_waiting_reviews_and_units_waiting_on_the_agent(self):
        self.three_states()
        out = self.ok("reviews", "--home", self.home, "--no-open")
        self.assertEqual(out, str(self.home / "reviews" / "index.html"))
        data, _ = self.index_data()
        self.assertEqual([r["review"] for r in data["waiting"]], ["a-spec"])
        row = data["waiting"][0]
        self.assertEqual((row["unit"], row["kind"], row["round"], row["title"]), ("a", "spec", 1, "A page"))
        self.assertTrue(row["built"])
        self.assertEqual([(u["unit"], u["review"]) for u in data["on_agent"]], [("c", "c-spec")])

    def test_the_static_index_links_to_page_files_that_exist(self):
        self.build("a-spec")
        self.build("b-diff")
        self.ok("reviews", "--home", self.home, "--no-open")
        data, _ = self.index_data()
        for row in data["waiting"]:
            self.assertTrue((self.home / "reviews" / row["link"]).is_file(), row["link"])

    def test_a_hostile_title_is_escaped(self):
        self.build("a-spec", title=HOSTILE)
        self.ok("reviews", "--home", self.home, "--no-open")
        data, html = self.index_data()
        self.assertNotIn("<img", html)
        self.assertEqual(data["waiting"][0]["title"], HOSTILE)
        self.assertNotIn("innerHTML", html)

    def test_scan_reports_the_waiting_review_of_each_unit_and_counts_them(self):
        self.stage("u", "fa-u", remove=(), inbox=())
        self.build("u-spec")
        self.build("other-diff")
        self.feedback("other-diff")
        self.build("x-spec")
        out = self.ok("scan", "--home", self.home, "--live", self.live)
        unit = next(u for u in out["unfinished_units"] if u["id"] == "u")
        self.assertEqual((unit["review_waiting"]["review"], unit["review_waiting"]["round"]), ("u-spec", 1))
        self.assertTrue(unit["review_waiting"]["since"])
        self.assertEqual(out["counts"]["reviews_waiting"], 2)


class Server(Pages):
    def start(self, *extra, grace="1"):
        """Serve the waiting reviews. A short grace period unless one is given; grace=None keeps the default."""
        cmd = [sys.executable, str(TOOL), "reviews", "--home", str(self.home), "--no-open", "--wait",
               "--timeout", "30", *extra, *(("--grace", grace) if grace is not None else ())]
        self.proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.proc.kill)
        line = self.proc.stdout.readline()
        self.url = line[line.index("http://"):].strip()
        return self.url

    def post(self, path, body):
        try:
            return urllib.request.urlopen(urllib.request.Request(self.url + path, data=body.encode(), method="POST"),
                                          timeout=10).status
        except urllib.error.HTTPError as e:
            return e.code

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=10) as r:
            return r.read().decode()

    def answer(self, rid, decision="approved", nonce=None):
        nonce = nonce or self.nonce(rid)
        return self.post(f"{rid}/feedback", f"MIJI REVIEW {rid} round 1 nonce {nonce}\nDECISION: {decision}\n")

    def finish(self):
        out, _ = self.proc.communicate(timeout=30)
        return out

    def test_two_reviews_answered_through_one_server(self):
        self.build("a-spec")
        self.build("b-diff")
        self.start()
        self.assertIn('"post": "feedback"', self.get("a-spec/"))
        self.assertIn('"back"', self.get("a-spec/"))
        self.assertEqual(self.answer("a-spec"), 204)
        status = json.loads(self.get("status"))
        self.assertEqual(status["a-spec"], "approved")
        self.assertEqual(status["b-diff"], "waiting")
        self.assertEqual(self.answer("b-diff", "changes-requested"), 204)

        out = self.finish()

        self.assertIn("MIJI REVIEW a-spec round 1", out)
        self.assertIn("MIJI REVIEW b-diff round 1", out)
        self.assertIn("0 reviews still waiting", out)
        self.assertIn("approved", (self.home / "reviews" / "a-spec" / "r1.feedback.txt").read_text())
        self.assertIn("changes-requested", (self.home / "reviews" / "b-diff" / "r1.feedback.txt").read_text())

    def test_the_default_grace_keeps_the_list_up_after_the_last_answer(self):
        import reviews
        parser = argparse.ArgumentParser()
        reviews.add_reviews_parser(parser.add_subparsers())
        self.assertEqual(parser.parse_args(["reviews", "--home", "x"]).grace, reviews.DEFAULT_GRACE_SECONDS)
        self.assertGreaterEqual(reviews.DEFAULT_GRACE_SECONDS, 5)
        self.build("a-spec")
        self.start(grace=None)
        self.assertEqual(self.answer("a-spec"), 204)
        time.sleep(2)  # well past a short grace, well within the default
        self.assertIsNone(self.proc.poll())
        self.assertIn("Decisions waiting", self.get(""))
        self.assertEqual(self.post("stop", ""), 204)
        self.assertIn("0 reviews still waiting", self.finish())

    def test_wrong_id_stale_nonce_and_already_answered_are_refused(self):
        self.build("a-spec")
        self.build("b-diff")
        self.build("c-spec")
        self.feedback("c-spec")
        self.start()
        self.assertEqual(self.answer("a-spec"), 204)
        self.assertNotEqual(self.answer("a-spec"), 204)
        self.assertNotEqual(self.answer("b-diff", nonce="0000"), 204)
        self.assertNotEqual(self.answer("c-spec"), 204)
        self.assertNotEqual(self.answer("nope-spec"), 204)
        self.assertNotEqual(self.post("a-spec/feedback", "MIJI REVIEW b-diff round 1 nonce x\nDECISION: approved\n"),
                            204)
        self.assertFalse((self.home / "reviews" / "b-diff" / "r1.feedback.txt").exists())
        self.assertEqual(self.post("stop", ""), 204)
        self.assertIn("1 review still waiting", self.finish())

    def test_stop_for_now_ends_the_wait_and_says_what_is_still_waiting(self):
        self.build("a-spec")
        self.build("b-diff")
        self.start()
        self.assertIn("Stop for now", self.get(""))
        self.assertEqual(self.post("stop", ""), 204)
        out = self.finish()
        self.assertIn("2 reviews still waiting", out)
        self.assertEqual(self.proc.returncode, 0)

    def test_an_answer_is_on_disk_even_if_the_wait_is_killed(self):
        self.build("a-spec")
        self.build("b-diff")
        self.start()
        self.assertEqual(self.answer("a-spec"), 204)
        self.proc.kill()
        self.proc.wait(timeout=10)
        self.assertIn("approved", (self.home / "reviews" / "a-spec" / "r1.feedback.txt").read_text())

    def test_traversal_in_the_review_id_is_refused(self):
        self.build("a-spec")
        write(self.home / "secret.txt", "secret\n")
        self.start()
        parts = urlsplit(self.url)
        for path in ("../", "..%2F..%2Fsecret.txt/", "%2E%2E/", "a-spec/../../secret.txt", ".a/"):
            with self.subTest(path=path):
                conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=10)
                conn.request("GET", parts.path + path)
                response = conn.getresponse()
                self.assertNotIn("secret", response.read().decode(errors="replace"))
                self.assertNotEqual(response.status, 200)
                conn.close()
        self.assertEqual(self.post("stop", ""), 204)
        self.finish()


if __name__ == "__main__":
    import unittest
    unittest.main()
