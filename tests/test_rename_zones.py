"""Where a member's old name is rewritten, in three zones (the maintainer's rule): files outside skill folders and
instructions files only in a path into the project's own skills folder; Markdown prose of skill folders and
instructions files also in a slash command, "the <name> skill", "`<name>` skill" and, for a name of several parts,
"`<name>`"; code (fenced blocks, every file that is not Markdown) and frontmatter only in that skills path, or
nothing. Everything else is left as is."""
import sys
import unittest

from support import SCRIPTS

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import renames as rn  # noqa: E402

M = {"plan": "fa-plan", "debug": "fa-debug", "build": "fa-build", "code-review": "fa-code-review",
     "plan-review": "fa-plan-review"}
SUB = rn.substitution(M)


def rewrite(rel, text, scope):
    depth = rn.depth_in_skill(rel) if scope == "skill" else None
    return rn.rewrite_text(text, SUB, rn.kind_of(rel, text), scope, depth=depth)[0]


class ProjectFilesAreLeftAlone(unittest.TestCase):
    CASES = [
        (".gitignore", "/build\n/debug\nnode_modules\n"),
        ("Dockerfile", "FROM node\nWORKDIR /build\nCOPY . /build\nRUN mkdir /debug && cd /plan\n"),
        ("nginx.conf", "location /debug {\n  proxy_pass http://app/debug;\n}\nlocation = /plan { return 200; }\n"),
        ("openapi.yaml", "paths:\n  /plan:\n    get: {}\n  /debug/{id}:\n    get: {}\n  /build:\n"),
        ("docs/api.md", "# API\n\nGET /plan returns the plan. POST /debug toggles it.\n\n```\ncurl -X POST /debug\n```\n"),
        ("src/routes.js", "router.get(`/plan`, h)\nfetch(`/debug`)\nconst re = [ /plan/, /debug/g ]\n"),
        ("src/skills/index.ts", "import debug from './skills/debug'\nimport plan from '../skills/plan/index'\n"),
        ("robots.txt", "Disallow: /debug\nAllow: /plan\n"),
        ("Makefile", "build: plan\n\tcd /build && make\n\trm -rf /build\n"),
        ("notes/hiring.md", "She has a rare debug skill and the plan skill. Run /code-review.\n"),
        ("package.json", '{"scripts": {"code-review": "eslint ."}}\n'),
        ("web/style.css", ".code-review { color: red; }\n"),
        ("README.md", "[guide](code-review.md)\nUse the code-review skill: `code-review`.\n"),
    ]

    def test_nothing_but_a_skills_path_is_rewritten(self):
        for rel, text in self.CASES:
            with self.subTest(rel=rel):
                self.assertEqual(rewrite(rel, text, "project"), text)

    def test_a_path_into_the_projects_skills_folder_is(self):
        text = "See .claude/skills/code-review/SKILL.md, .agents/skills/plan/ and .opencode/skills/debug.\n"
        self.assertEqual(rewrite("README.md", text, "project"),
                         "See .claude/skills/fa-code-review/SKILL.md, .agents/skills/fa-plan/ and "
                         ".opencode/skills/fa-debug.\n")
        self.assertEqual(rewrite("x.md", "src/skills/plan and skills/plan and x.claude/skills/plan\n", "project"),
                         "src/skills/plan and skills/plan and x.claude/skills/plan\n")


class CodeInSkillFolders(unittest.TestCase):
    SCRIPT = ("#!/bin/bash\nif ! code-review --ci; then exit 1; fi\ntime code-review\nenv CI=1 code-review --ci\n"
              "out=$(code-review --json)\npip install code-review\ngit checkout code-review\n"
              "command -v code-review >/dev/null\ncd /build\n# run /plan next\n")
    PYTHON = ("import shutil\nshutil.which('code-review')\ncmd = ['npx', 'code-review']\n"
              "parser = argparse.ArgumentParser(prog='code-review')\nURL = '/plan'\n# the plan skill\n")
    JSON = '{"tool": "code-review", "code-review": {"on": true}, "route": "/plan"}\n'
    YAML = "interface:\n  default_prompt: Use the plan skill, then /code-review.\ncode-review: true\n"

    def test_nothing_but_a_skills_path_is_rewritten(self):
        for rel, text in (("s/run.sh", self.SCRIPT), ("s/tool.py", self.PYTHON), ("s/config.json", self.JSON),
                          ("agents/openai.yaml", self.YAML)):
            with self.subTest(rel=rel):
                self.assertEqual(rewrite(rel, text, "skill"), text)
        self.assertEqual(rewrite("s/tool.py", "P = '.claude/skills/plan/SKILL.md'\n", "skill"),
                         "P = '.claude/skills/fa-plan/SKILL.md'\n")

    def test_a_fenced_block_in_markdown_is_code(self):
        text = "Run /plan first.\n\n```bash\n/plan\ntime code-review\ncat .claude/skills/plan/x\n```\n"
        self.assertEqual(rewrite("SKILL.md", text, "skill"),
                         "Run /fa-plan first.\n\n```bash\n/plan\ntime code-review\ncat .claude/skills/fa-plan/x\n```\n")


class ProseInSkillFolders(unittest.TestCase):
    def test_marked_references_are_rewritten(self):
        for before, after in (
                ("Run /code-review first", "Run /fa-code-review first"),
                ("`/plan` and run `/debug`", "`/plan` and run `/fa-debug`"),
                ("Run /plan.", "Run /fa-plan."),
                ("Use /debug and /plan-review.", "Use /fa-debug and /fa-plan-review."),
                ("Go via /plan: it asks first.", "Go via /fa-plan: it asks first."),
                ("run /plan, /debug or /build", "run /fa-plan, /fa-debug or /fa-build"),
                ("use /debug to trace", "use /fa-debug to trace"),
                ("[the plan](./.claude/skills/plan/SKILL.md)", "[the plan](./.claude/skills/fa-plan/SKILL.md)"),
                ("Use the plan skill. The debug skill too.", "Use the fa-plan skill. The fa-debug skill too."),
                ("Use the `plan` skill.", "Use the `fa-plan` skill."),
                ("Called by `code-review`.", "Called by `fa-code-review`."),
                ("See .claude/skills/plan-review/SKILL.md.", "See .claude/skills/fa-plan-review/SKILL.md.")):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")

    def test_everything_else_is_left_as_is(self):
        for text in ("run /plan/x", "run /plan:x", "run /plan{", "run /plan=1", "run /debug.log", "a/plan", "~/plan",
                     "`/plan src/`", "WORKDIR to `/build`", "Mount `/debug` here", "Copy into `/build`",
                     "Compile with /build artifacts", "with /build output in dist", "use /debug for traces",
                     "call it with /code-review", "Try /plan now",
                     "See ~/.claude/skills/plan/SKILL.md", "node_modules/x/.claude/skills/debug",
                     "../other/.claude/skills/build/", "https://github.com/a/b/tree/main/.claude/skills/plan",
                     "GET /plan", "Endpoint: GET /plan.", "curl x /plan", "The API serves GET /plan and /debug.",
                     "The binary is at /usr/local/bin/code-review.",
                     "Then code-review runs.", "a rare debug skill", "a plan skill set", "`plan`",
                     "Install with `pip install code-review`.", "`run /plan`", "<a href=\"#code-review\">x</a>",
                     "[y](#plan-review) and code-review@acme.com", "https://github.com/acme/code-review",
                     "[notes](code-review.md)", "skills/plan/SKILL.md"):
            with self.subTest(text=text):
                self.assertEqual(rewrite("SKILL.md", text + "\n", "skill"), text + "\n")

    def test_a_bare_slash_form_counts_only_after_a_word_that_invokes_it(self):
        for before, after in (("run /build", "run /fa-build"), ("Use the /plan command", "Use the /fa-plan command"),
                              ("type `/debug`", "type `/fa-debug`"), ("Try /plan first", "Try /fa-plan first")):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")
        for text in ("Output goes to /build on CI", "see /plan for details", "/build is slow", "(/plan)",
                     "Then /code-review runs", "run /build/x"):
            with self.subTest(text=text):
                self.assertEqual(rewrite("AGENTS.md", text + "\n", "skill"), text + "\n")
                self.assertTrue(rn.mentions(text + "\n", set(M), "markdown", "skill")[0][3], text)

    def test_a_backticked_slash_form_needs_an_invoking_word_too(self):
        for text in ("Results land in `/build`", "Open `/debug` in the browser", "Serve from `/plan`",
                     "`/plan` is slow", "- `/plan` plans the work", "| `/plan` and more |", "See `/debug`."):
            with self.subTest(text=text):
                self.assertEqual(rewrite("SKILL.md", text + "\n", "skill"), text + "\n")
                self.assertTrue(rn.mentions(text + "\n", set(M), "markdown", "skill")[0][3], text)
        for before, after in (("Run `/plan` first.", "Run `/fa-plan` first."),
                              ("use `/plan`, `/debug` or `/build`", "use `/fa-plan`, `/fa-debug` or `/fa-build`"),
                              ("- `/plan`", "- `/fa-plan`"), ("1. `/debug`", "1. `/fa-debug`"),
                              ("| `/plan` | plans |", "| `/fa-plan` | plans |"), ("## `/plan`", "## `/fa-plan`"),
                              ("Start with the `/plan` command.", "Start with the `/fa-plan` command."),
                              ("The slash command `/debug` traces.", "The slash command `/fa-debug` traces.")):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")

    def test_forms_found_in_real_skills(self):
        for before, after in (
                ("1. **`/code-review`** reviews it", "1. **`/fa-code-review`** reviews it"),
                ("from the `/plan` skill", "from the `/fa-plan` skill"),
                ("- **Retro** (`../plan/SKILL.md`): run it", "- **Retro** (`../fa-plan/SKILL.md`): run it"),
                ('Call the Skill tool with "plan".', 'Call the Skill tool with "fa-plan".'),
                ("calls the Skill tool with `debug` to build", "calls the Skill tool with `fa-debug` to build"),
                ('Call the Skill tool twice, for "plan" and "code-review".',
                 'Call the Skill tool twice, for "fa-plan" and "fa-code-review".')):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")
        self.assertEqual(rewrite("s/run.py", "P = '../plan/SKILL.md'\n", "skill"), "P = '../plan/SKILL.md'\n")
        self.assertEqual(rn.rewrite_text("../plan/SKILL.md\n", SUB, "other", "skill")[0], "../plan/SKILL.md\n")
        at = lambda rel, text: rn.rewrite_text(text, SUB, rn.kind_of(rel), "skill", depth=rel.count("/"))[0]
        self.assertEqual(at("run.py", "P = '../plan/SKILL.md'\n"), "P = '../fa-plan/SKILL.md'\n")
        self.assertEqual(at("references/x.md", "[x](../../debug/SKILL.md)\n"), "[x](../../fa-debug/SKILL.md)\n")
        for rel, text in (("SKILL.md", "[x](../../debug/SKILL.md)\n"), ("references/x.md", "[x](../debug/SKILL.md)\n")):
            with self.subTest(rel=rel, text=text):
                self.assertEqual(at(rel, text), text)
        for text in ("see ../plan/notes.md", "../plan/SKILL.md.bak", 'the Skill tool. Then "plan".',
                     'Say "plan" to the Skill tool', 'Call the Skill tool with "x" to write the "plan" file',
                     'Use the Skill tool; the "plan" stage comes later', 'The Skill tool reads `plan` notes'):
            with self.subTest(text=text):
                self.assertEqual(rewrite("SKILL.md", text + "\n", "skill"), text + "\n")
        self.assertEqual(rewrite("README.md", "see ../plan/SKILL.md\n", "project"), "see ../plan/SKILL.md\n")

    def test_decisions_on_the_real_skills(self):
        for before, after in (
                ("- **`/plan`** plans the work", "- **`/fa-plan`** plans the work"),
                ("| **`/debug`** | traces |", "| **`/fa-debug`** | traces |"),
                ("1. **`/code-review`** reviews it", "1. **`/fa-code-review`** reviews it"),
                ("Used by `/plan`.", "Used by `/fa-plan`."), ("called by /debug.", "called by /fa-debug."),
                ("invoked by `/code-review`", "invoked by `/fa-code-review`"), ("run by /plan", "run by /fa-plan")):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")
        for text in ("by `/plan`", "The dashboard page lives at `/code-review`", "Routes: `/code-review`, `/health`",
                     "- **`/debug`** directory holds the logs", "Use `/build` as the WORKDIR",
                     "Run `/plan-review` from the mount point",
                     '"As of `acme/skills@abc1234`, `plan` loads `code-review` in step 1."'):
            with self.subTest(text=text):
                self.assertEqual(rewrite("SKILL.md", text + "\n", "skill"), text + "\n")

    def test_a_backticked_slash_form_of_several_parts_is_rewritten_without_route_evidence(self):
        for before, after in (("See `/code-review`.", "See `/fa-code-review`."),
                              ("`/plan-review` is slow", "`/fa-plan-review` is slow"),
                              ("after `/code-review`, write it up", "after `/fa-code-review`, write it up"),
                              ("- `/plan-review` plans the review", "- `/fa-plan-review` plans the review"),
                              ("Look at the summary first, then run the checks and finish with `/code-review`.",
                               "Look at the summary first, then run the checks and finish with `/fa-code-review`."),
                              ("`/plan-review` writes notes that the team reads at the weekly meeting",
                               "`/fa-plan-review` writes notes that the team reads at the weekly meeting"),
                              ("Finish with `/code-review`, then save the summary in the docs directory.",
                               "Finish with `/fa-code-review`, then save the summary in the docs directory.")):
            with self.subTest(before=before):
                self.assertEqual(rewrite("SKILL.md", before + "\n", "skill"), after + "\n")
        for text in ("Open `/code-review` in the browser", "The endpoint `/plan-review` returns JSON",
                     "the URL `/code-review` redirects", "the page `/code-review` lists them",
                     "This route: `/plan-review`", "It lives at `/code-review`", "Results land in `/build`",
                     "Point the browser at `/code-review` now",
                     "`/code-review/x`", "GET `/code-review`", "Copy into `/plan-review`"):
            with self.subTest(text=text):
                self.assertEqual(rewrite("SKILL.md", text + "\n", "skill"), text + "\n")

    def test_frontmatter_is_never_rewritten(self):
        text = ("---\nname: plan\ndescription: Use the plan skill, then /code-review.\n"
                "allowed-tools: Bash(code-review:*)\n---\n\n# Plan\n")
        self.assertEqual(rewrite("SKILL.md", text, "skill"), text)

    def test_its_own_heading_is_rewritten_only_in_its_own_skill_md(self):
        text = "---\nname: plan\n---\n\n# plan\n\n## Build\n"
        own = rn.rewrite_text(text, SUB, "markdown", "skill", own="fa-plan")[0]
        self.assertEqual(own, "---\nname: plan\n---\n\n# fa-plan\n\n## Build\n")
        title = "---\nname: plan\n---\n\n# Plan\n"
        self.assertEqual(rn.rewrite_text(title, SUB, "markdown", "skill", own="fa-plan")[0], title)
        self.assertEqual(rewrite("AGENTS.md", "# Plan\n## Build\n", "skill"), "# Plan\n## Build\n")


class Mentions(unittest.TestCase):
    def test_each_mention_left_has_its_zone_and_whether_it_is_likely_a_reference(self):
        text = "---\nname: plan\ndescription: After plan-review.\n---\n\nThen code-review runs, a plan.\n\n```\n/plan\n```\n"
        found = rn.mentions(text, set(M), "markdown", "skill", skip=(2,))
        self.assertEqual([(n, zone, likely) for n, _, zone, likely in found],
                         [(3, "frontmatter", True), (6, "prose", True), (9, "code", True)])
        plain = rn.mentions("a plan\nthe `code-review` skill, /plan\n", set(M), "other", "project")
        self.assertEqual([(zone, likely) for _, _, zone, likely in plain], [("project", False), ("project", False)])

    def test_other_likely_references(self):
        for text in ("Prefer `plan` here.\n", "allowed: Skill(plan)\n", "use /debug for traces\n"):
            with self.subTest(text=text):
                self.assertTrue(rn.mentions(text, set(M), "markdown", "skill")[0][3])
        front = rn.mentions("---\nname: x\ndescription: run /plan first\n---\n", set(M), "markdown", "skill")
        self.assertEqual([(z, k) for _, _, z, k in front], [("frontmatter", True)])
        self.assertFalse(rn.mentions("a plan\n", set(M), "markdown", "skill")[0][3])


if __name__ == "__main__":
    unittest.main()
