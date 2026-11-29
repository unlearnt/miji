# Tools: which tool reads which skills

The scan reports facts: for each skill, every other folder holding a skill of the same name (`same_name_at`). Which copy actually loads is up to the tool, as below. Read this when the scan shows a same-name entry or `targets`, when telling the person how to call a skill, when the person uses another tool, or when choosing where to install. MIJIDIR, LIVE and PROJECT mean what they mean in `../SKILL.md`.

Everything here is taken from each tool's own documentation. miji's scripts are tested; its skills have not yet been run end to end in either tool, and nothing about OpenCode has been tried with miji. Lines marked *(follows from the above)* are worked out from the documented rules, not documented themselves.

## Claude Code

- **Reads:** the project's `.claude/skills/` and the personal `~/.claude/skills/`. It does not read `.agents/skills/` or `.opencode/skills/`.
- **Same name in two places:** the personal skill wins (enterprise over personal over project), so the project copy is silently ignored. Plugin skills are namespaced as `plugin-name:skill-name` and do not clash.
- **Calling a skill:** `/name`, so `/miji`.
- **Project instructions:** `CLAUDE.md`.
- **Other agents:** yes (subagents). **Non-interactive run:** `claude -p`, which `skill-creator`'s trigger test uses (see `skill-creator-trigger-test.md`).
- **For miji:** install with `--tool claude`. A personal `~/.claude/skills/<name>` hides the project's skill of that name. Entries in `.agents/skills` or `.opencode/skills` mean nothing to Claude Code.

## OpenCode

- **Reads:** project `.opencode/skills/`, `.claude/skills/` and `.agents/skills/`, searched from the working directory up to the project root, at every level; personal `~/.config/opencode/skills/`, `~/.claude/skills/` and `~/.agents/skills/`; its built-in skills; and extra sources listed in the `skills` array of `opencode.json`.
- **Inside a source:** nested `SKILL.md` files count; hidden folders and `node_modules` are skipped; the search stops six folders below the source root.
- **Skill ID:** taken from the file path, not the frontmatter `name`. The name pattern (`^[a-z0-9]+(-[a-z0-9]+)*$`, 1 to 64 characters) is recommended, not enforced.
- **Same ID in two places:** the source registered later supplies the skill. From lowest to highest: built-ins; `.claude/skills` (personal first, then project folders toward the working directory); `.agents/skills` (the same way); `~/.config/opencode/skills`; the project's `.opencode/skills`; entries in `opencode.json`.
- **Calling a skill:** the person writes `@skill-id` in the prompt, so `@miji`; the model loads a skill with its `skill` tool. No `/name` is documented.
- **Project instructions:** `AGENTS.md`; in a folder without one, `CLAUDE.md`. Personal: `~/.config/opencode/AGENTS.md`, else `~/.claude/CLAUDE.md`.
- **Other agents:** yes, the `subagent` tool (built-ins `general` and `explore`). Custom commands live in `.opencode/commands/`. **Non-interactive run:** `opencode run "<prompt>"`; the documentation shows no way to see which tool was called first.
- `OPENCODE_DISABLE_CLAUDE_CODE=1` makes it skip `.claude` skills.

What that means for a manual *(follows from the above)*:

| Manual in | Overridden in OpenCode by a same-ID skill in |
| --- | --- |
| `.claude/skills` | any `.agents/skills` (project or personal), `~/.config/opencode/skills`, `.opencode/skills`, `opencode.json` entries. Not by `~/.claude/skills` |
| `.agents/skills` | `~/.config/opencode/skills`, `.opencode/skills`, `opencode.json` entries |
| `.opencode/skills` | `opencode.json` entries only |

- With `OPENCODE_DISABLE_CLAUDE_CODE=1` set, a `.claude/skills` manual is not loaded by OpenCode at all.
- Because the ID comes from the folder name, `fa-<name>` avoids clashes in OpenCode the same way it does in Claude Code.
- miji looks only at skill folders directly inside LIVE and the other skill folders. OpenCode also loads a `SKILL.md` nested deeper in a source, and a `.claude/skills`, `.agents/skills` or `.opencode/skills` in a subfolder between the working directory and the project root. Neither shows up in the scan, and a same-named skill in a skills folder of the same kind in such a subfolder is registered later than the one at the project root, so it wins there *(follows from the above)*. If the person works in such a subfolder, mention it.

## Choosing the folder

| Folder | `install.sh --tool` | When |
| --- | --- | --- |
| `.claude/skills` | `claude` (default) | Whenever Claude Code is used at all; both tools read it |
| `.agents/skills` | `agents` | Only when Claude Code is not used, since it does not read this folder |
| `.opencode/skills` | `opencode` | Only when Claude Code is not used; in OpenCode it outranks every folder but `opencode.json` entries |

One project has one manual, in one of these folders. Skills sitting in the project's other skill folders are listed by the scan (`elsewhere_in_project`) and can be transferred with `miji-transfer`; miji does not manage them where they are. A folder that is a link to LIVE is a target (below), not another folder: the scan does not list it.

## Targets

The manual in LIVE is the only thing anyone edits or approves. Each other tool the project uses is served it as a target, and which ones is a committed choice, `MIJIDIR/targets.json`. Which tools miji knows is data, `assets/tools.json`, taken from this page: `claude-code` and `opencode`. A project may declare a tool of its own by id and folder (`--folder`), but only with a folder the person gives from that tool's own documentation; miji has not checked any other tool, so say so and assume nothing about which folders win in it.

- **Native**: the tool already reads LIVE (OpenCode with any of the three folders; Claude Code with `.claude/skills`). `target add` records the choice and makes nothing.
- **Linked**: the tool's own folder is a relative symbolic link to LIVE, committed with the project, such as `.claude/skills` → `../.agents/skills` for Claude Code with a manual in `.agents/skills`. The link shares the whole skills folder, pending skills included: tell the person. With Claude Code linked and OpenCode native, OpenCode reaches the manual through two folders (LIVE and the link), so it sees each skill twice under one ID *(follows from the above)*. miji makes it only inside the project, never under a personal folder, over a real folder, a plain file or another link, and never copies instead. A real folder there is refused with what it holds: offer `miji-transfer` for its skills; removing the folder is the person's.
- **Rendered** (files in a tool's own format): not built, and refused, until a specific tool is named.

```bash
PY TOOL target list   --home MIJIDIR --live LIVE           # each chosen tool: native, linked or not served; what wins over a manual skill in it
PY TOOL target add TOOL [--folder PATH] --home MIJIDIR --live LIVE   # --folder only for a tool of the project's own: a relative path ending in skills
PY TOOL target remove TOOL --home MIJIDIR --live LIVE      # removes only a link that leads to LIVE
PY TOOL target check  --home MIJIDIR --live LIVE           # read-only: a link missing here, a plain file, a real folder, a link elsewhere
PY TOOL target link   --home MIJIDIR --live LIVE           # makes the links targets.json calls for; a teammate runs it after cloning
```

Relay what `add` and `link` print under `git`: the link is committed like any file and a clone has it. Where a link cannot be made, or a clone shows a plain file holding the link's text, `target link` and `target check` say so and what the person can do (on Windows: turn on Developer Mode and `git config core.symlinks true`, then check the folder out again), and stop; nothing else is attempted. Linking has not been run on Windows, and neither tool has been confirmed to load skills through a linked folder. When the scan shows `targets`, run `target check` and tell the person what it says. If miji was reached through a linked folder, LIVE and MIJIDIR are beside the folder the link leads to; the tool refuses the linked path and names them.

## Not covered

No other tool has been checked. For one that is not listed, tell the person which folders miji manages, call skills the way that tool does, and say that the precedence rules above may not apply. Some other tools are said to use `.agents/skills` as well; nothing about them is assumed here.
