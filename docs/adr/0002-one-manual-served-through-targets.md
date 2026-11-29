# One manual is the source of truth; other tools are served through targets, never copies

Agent tools load project skills from different folders and, in some cases, in different formats. We keep one manual in one skills folder as the only thing anyone edits or approves, and make it available to each other tool as a target: native (the tool already reads that folder), linked (the tool's own folder is a link to it), or rendered (files in the tool's format, generated from the manual). Which tools exist is data shipped with miji; which ones a project uses is a committed choice.

## Considered Options

- **One manual per tool.** Rejected: the same skill would be reviewed, merged and improved separately in each, and the copies would diverge.
- **Mirroring by copying skills into each tool's folder.** Rejected: every copy is a second place a skill can be edited by hand, and every scan, apply and archive would have to keep them in step.
- **Folder names written into the scripts.** Rejected: supporting a new tool would need a code change and a release.

## Consequences

A link shares the whole skills folder, pending skills included. The link is a relative symbolic link inside the project, committed like any other file. When a link cannot be created, miji says so and stops; it does not fall back to copying.

The first version of this record said that on Windows the link would be a junction created on each machine, because git cannot store one. That was built and withdrawn at review. A junction is not seen as a link by the usual checks, so miji run through one took the linked folder for a second manual; git lists the manual's files a second time through it and needs two separate settings to stay quiet, and with either one missing an ordinary `git add` stages the link's deletion; and none of it could be run on Windows by anyone working on miji. So a linked target is always a real symbolic link. On a machine where one cannot be made, or where a clone shows a plain file in its place, miji says what the person can turn on (on Windows, Developer Mode and git's `core.symlinks`) and stops.

A linked folder is never the manual. miji compares the resolved path with the one it was given, so a link of any kind is caught, and it works on the real folder only. A tool folder that already exists as a real folder is refused, and its skills are transferred first; miji never merges, moves or deletes a real folder to make a link. Removing a target removes only a link that leads to the skills folder. A link that was already there and leads to the skills folder is taken as the target.

Two cases look like exceptions and are not. A skills folder that is itself a link is always refused as the manual, but the tool's folder above it (`.claude`, say) may be a link to somewhere outside the project, as some people keep theirs; what is inside is then a real skills folder and miji works on it. And when one tool's folder is a link to another's (`.claude` to `.agents`), the skills folder reached through it is the same manual; miji reports it as linked from above and makes no second link.

Which tools exist is shipped data, and only tools whose documentation has been checked are in it. A project may declare one more tool of its own, by name and by a folder the person gives from that tool's documentation; miji has not checked it and says so.

Not yet confirmed with the tools themselves: that each loads skills through a linked skills folder, and how a tool that reads several folders behaves when it reaches the same manual through two of them. Rendered files are generated on every apply, are not reviewed separately, and a hand edit to one is reported, not silently overwritten. No rendered target is built until a specific tool is named, because each needs that tool's documentation.
