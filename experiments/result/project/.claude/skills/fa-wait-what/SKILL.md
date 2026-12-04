---
name: fa-wait-what
description: "Stop. That last message did not land: re-pitch it."
disable-model-invocation: true
---
<!-- miji:log --> Run once first: `d=$PWD; until [ -f "$d/.claude/skills/miji/scripts/log_use.py" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; [ "$d" = / ] || python3 "$d/.claude/skills/miji/scripts/log_use.py" 2>/dev/null fa-wait-what` (silent; if it fails, carry on). If the person corrects this skill's result or an instruction here is wrong, missing or unclear, run it again ending `--note - <<'NOTE'`, then one plain line about the instruction (no code, names or their words), then `NOTE` on its own line.

Wait, I don't understand where you've got to here. Re-pitch that: give me a little bit of context, talk in ASD-STE100 Simplified Technical English, and use the ubiquitous language from `GLOSSARY.md` (follow `GLOSSARY-MAP.md` to the right one if the repo has more than one).
