# One manual is the source of truth; other tools are served through targets, never copies

Agent tools load project skills from different folders and, in some cases, in different formats. We keep one manual in one skills folder as the only thing anyone edits or approves, and make it available to each other tool as a target: native (the tool already reads that folder), linked (the tool's own folder is a link to it), or rendered (files in the tool's format, generated from the manual). Which tools exist is data shipped with miji; which ones a project uses is a committed choice.

## Considered Options

- **One manual per tool.** Rejected: the same skill would be reviewed, merged and improved separately in each, and the copies would diverge.
- **Mirroring by copying skills into each tool's folder.** Rejected: every copy is a second place a skill can be edited by hand, and every scan, apply and archive would have to keep them in step.
- **Folder names written into the scripts.** Rejected: supporting a new tool would need a code change and a release.

## Consequences

A link shares the whole skills folder, pending skills included. On Windows the link is a junction that miji creates on each machine, because git cannot store one. When a link cannot be created, miji says so and stops; it does not fall back to copying. Rendered files are generated on every apply, are not reviewed separately, and a hand edit to one is reported, not silently overwritten. No rendered target is built until a specific tool is named, because each needs that tool's documentation.
