"""A restore that puts back a skill's node_modules or a repository inside it says so on its review page, one plain
line per folder with how many files it holds: the page never shows their files."""
import json

from support import Sandbox, write


class RestorePage(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("other")
        self.add_skill("zzz")
        self.add_skill("fa-tool")
        self.stage("adopt-tool", "fa-tool", body="Do the thing.\n", remove=["fa-tool"])
        self.assertEqual(self.apply("adopt-tool", "--approved-in-chat", "yes").returncode, 0)
        write(self.live / "fa-tool" / "node_modules" / "dep" / "index.js", "module.exports = 1;\n")
        write(self.live / "fa-tool" / "node_modules" / "dep" / "package.json", "{}\n")
        write(self.live / "fa-tool" / "vendor" / ".git" / "HEAD", "ref: refs/heads/main\n")
        self.stage("arch", remove=["fa-tool"])
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.entry = json.loads(p.stdout)["entry"]

    def test_the_page_names_each_folder_put_back_with_its_file_count(self):
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", self.entry, "--skill", "fa-tool",
                "--id", "restore-tool")
        self.review("restore-tool-diff", *self.unit_doc("restore-tool"))
        html = (self.home / "reviews" / "restore-tool-diff" / "r1.html").read_text()
        self.assertIn(".claude/skills/fa-tool/node_modules (2 files)", html)
        self.assertIn(".claude/skills/fa-tool/vendor/.git (1 file)", html)
