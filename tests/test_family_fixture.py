"""A realistic project around a family (plan, plan-review, code-review, debug): ignore files, a Dockerfile,
nginx, an openapi file, routes, robots.txt, a Makefile, API docs, CI, package.json. Adopting the family changes no
file outside skill folders and instructions files, except a path into the project's own skills folder."""
import json
import os
import re
import subprocess

from support import Sandbox, write

FILES = {
 "package.json": '{\n  "name": "shop",\n  "scripts": {\n    "code-review": "eslint .",\n    "plan": "node tools/plan.js",\n    "debug": "node --inspect src/index.js",\n    "lint": "npm run code-review && echo plan-review"\n  },\n  "dependencies": {"debug": "^4.3.0"}\n}\n',
 "src/app.css": ".code-review { color: red }\n#plan .plan-review > .debug { margin: 0 }\n",
 "src/index.js": "const debug = require('debug')('shop');\nimport plan from './plan';\n// see the code-review skill before changing this\ndebug('plan-review started');\n",
 "tools/release.py": "import subprocess\nsubprocess.run(['code-review', '--strict'])\nsubprocess.run([\"plan\", \"--out\", \"plan.json\"])\nos.system('plan-review --all')\n# Ask the agent to run /code-review and the plan skill first.\nPLAN = 'plan'\nlogging.debug('debug on')\n",
 "tools/check.sh": "#!/usr/bin/env bash\nset -e\ncode-review --ci\nplan-review | tee out.txt\necho ok && debug --trace\n# run /plan-review in the agent, or the debug skill\nnpx code-review\nmake plan\n",
 ".github/workflows/ci.yml": "name: ci\non: [push]\njobs:\n  code-review:\n    runs-on: ubuntu-latest\n    steps:\n      - name: plan\n        run: npm run code-review\n      - run: ./tools/check.sh  # the code-review skill mirrors this\n  plan-review:\n    needs: code-review\n    steps:\n      - uses: acme/code-review@v2\n      - run: echo debug\n",
 "README.md": "# Shop\n\nWe plan each release and debug in staging. Our code-review policy is strict.\n\nAgents: use the `plan` skill, then /code-review, then the plan-review skill. The debug skill helps too.\nSee [the review guide](docs/code-review.md) and [plan](docs/plan.md), or https://github.com/acme/code-review.\nSkill files live in .claude/skills/plan/SKILL.md and .claude/skills/code-review/.\n\n```bash\nnpm run code-review\n/plan-review   # in the agent\nplan --dry-run\n```\n\nBadge: ![code-review](https://img.shields.io/badge/code-review-green)\n",
 "docs/code-review.md": "# code-review\n\nHow we do code-review here. A plan-review happens weekly.\nUse `code-review` (the skill) or run `code-review --ci` (the program).\nOpen [plan.md](plan.md). The plan is in plan.md. Debug with care.\n",
 "docs/plan.md": "# Plan\n\nThe plan. Invoke with /plan or the plan skill.\n",
 "AGENTS.md": "# Agents\n\nBefore coding make a plan with /plan. Then run the code-review skill and `plan-review`.\nUse debug when a test fails; the debug skill explains how.\nNever commit without code-review. The plan is binding.\nProgram: `code-review --ci` checks style. See skills/debug/SKILL.md.\nConfig lives in plan.json and code-review.yml.\n",
 "CLAUDE.md": "@AGENTS.md\nUse /debug and /plan-review.\n",
 ".claude/CLAUDE.md": "Run /code-review here.\n",
 ".claude/settings.json": '{"hooks": {"plan": "x"}}\n',
 "dist/bundle.js": "/* code-review skill */ the plan skill\n",
 "ignored/out.txt": "the code-review skill\n",
 ".gitignore": "ignored/\n",
 "notes.txt": "the code-review skill\n",
}
FILES.update({
 ".gitignore": "ignored/\n/build\n/debug\n",
 "Dockerfile": "FROM node\nWORKDIR /build\nCOPY . /build\nRUN mkdir /debug && cd /plan\n",
 "deploy/nginx.conf": "location /debug {\n  proxy_pass http://app/debug;\n}\nlocation = /plan { return 200; }\n",
 "api/openapi.yaml": "paths:\n  /plan:\n    get: {}\n  /debug/{id}:\n    get: {}\n  /build:\n",
 "docs/api.md": "# API\n\nGET /plan returns the plan. POST /debug toggles it.\n\n```\ncurl -X POST /debug\n```\n",
 "src/routes.js": "router.get(`/plan`, h)\nconst url = `/debug/${id}`\nconst re = [ /plan/, /debug/g ]\n",
 "src/skills/index.ts": "import debug from './skills/debug'\nimport plan from '../skills/plan/index'\n",
 "public/robots.txt": "Disallow: /debug\nAllow: /plan\n",
 "Makefile": "build: plan\n\tcd /build && make\n\trm -rf /build\n",
})
SK = {
 "plan": "---\nname: plan\ndescription: Make a plan before coding. Hands over to code-review and plan-review.\nallowed-tools: Bash(plan:*), Bash(code-review:*), Read\n---\n\n# Plan\n\nWrite the plan in plan.md. When the plan is agreed, call /code-review, then the plan-review skill.\nIf something breaks use `debug`. See also skills/debug/references/tips.md and ../code-review/SKILL.md.\nDocs: https://example.com/plan/intro and https://github.com/acme/plan-review.\nRead [the checklist](references/plan.md) and [code-review](../code-review/SKILL.md).\n\n```bash\nplan --init\nnpm run plan && code-review --ci\npython scripts/plan.py | debug\n# then ask for /plan-review\n```\n\nIn prose: a plan, the plan's scope, plan-review happens after, debug carefully, and/or plan.\n",
 "plan/references/plan.md": "# plan\n\nChecklist for the plan skill. Next: code-review.\n",
 "plan/scripts/plan.py": "#!/usr/bin/env python3\nimport subprocess\nsubprocess.run(['code-review', '--ci'])\nprint('run /plan-review next; see the debug skill')\nPLAN_FILE = 'plan.json'\n",
 "plan/agents/openai.yaml": "interface:\n  display_name: plan\n  default_prompt: Use the plan skill, then code-review.\nplan:\n  next: code-review\ncode-review: true\n",
 "plan-review": "---\nname: plan-review\ndescription: Review a plan made by the plan skill.\n---\n\n# plan-review\n\nRuns after /plan. Before /code-review. Not planning-review or plan-reviews.\n",
 "code-review": "---\nname: code-review\ndescription: Review code after plan-review.\nallowed-tools:\n  - Bash(code-review:*)\n  - Bash(debug:*)\n---\n\n# Code review\n\nCalled by `plan`. Calls `debug` on failures. Runs `code-review --ci` in the shell.\nSee .claude/skills/plan-review/SKILL.md.\n",
 "debug": "---\nname: debug\ndescription: Debug a failing test. Used by code-review.\n---\n\n# Debug\n\nSet DEBUG=1 and debug the test. Go back to /plan if the design is wrong.\nRun `node --inspect` or `debug --trace`. logging.debug() output helps.\n",
}
MEMBERS = ("plan", "plan-review", "code-review", "debug")
INSTRUCTIONS = {"AGENTS.md", "CLAUDE.md"}


class RealProject(Sandbox):
    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", str(self.project)], check=True, env=self.env)
        for rel, text in FILES.items():
            write(self.project / rel, text)
        for rel, text in SK.items():
            write(self.live / (rel if "/" in rel else rel + "/SKILL.md"), text)
        self.add_skill("zeta")
        self.add_skill("notes", body="Uses /plan and code-review.\n")

    def outside(self):
        """Every project file outside the dot folder and the instructions files, with its text."""
        found = {}
        for d, dirs, names in os.walk(self.project):
            dirs[:] = [n for n in dirs if n not in (".git", self.DOTDIR)]
            for n in names:
                rel = os.path.relpath(os.path.join(d, n), self.project)
                if n not in INSTRUCTIONS:
                    found[rel] = open(os.path.join(d, n), encoding="utf-8").read()
        return found

    def test_only_skills_paths_change_outside_skills_and_instructions(self):
        before = self.outside()
        out = self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                      *[x for n in MEMBERS for x in ("--skill", n)])
        closest = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in ("zeta", "notes")]
        write(self.home / "staging" / "fam" / "OVERLAP.json",
              json.dumps({"members": {f"fa-{m}": {"closest": closest} for m in MEMBERS}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", "a", "b", "c", "--no-open")
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)

        after = self.outside()
        paths = re.compile(r"(?<=\.claude/skills/)(plan-review|plan|code-review|debug)(?![\w-])")
        for rel, text in before.items():
            with self.subTest(rel=rel):
                self.assertEqual(after[rel], paths.sub(lambda m: "fa-" + m.group(1), text))
        self.assertNotEqual(after["README.md"], before["README.md"])
        self.assertTrue(any(g["file"] == "Dockerfile" for g in out["left_as_is"]))
        self.assertLessEqual(sum(len(g["lines"]) for g in out["left_as_is"]), 100)

    def test_the_members_keep_their_commands_and_settings(self):
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                *[x for n in MEMBERS for x in ("--skill", n)])
        plan = (self.home / "staging" / "fam-fa-plan" / "fa-plan" / "SKILL.md").read_text()
        self.assertIn("allowed-tools: Bash(plan:*), Bash(code-review:*), Read", plan)
        self.assertIn("description: Make a plan before coding. Hands over to code-review and plan-review.", plan)
        self.assertIn("call /fa-code-review, then the fa-plan-review skill.", plan)
        self.assertIn("npm run plan && code-review --ci\n", plan)
        self.assertIn("# then ask for /plan-review\n", plan)
        yaml = (self.home / "staging" / "fam-fa-plan" / "fa-plan" / "agents" / "openai.yaml").read_text()
        self.assertEqual(yaml, SK["plan/agents/openai.yaml"])
