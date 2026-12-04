# The approval check guards against agent mistakes, not a hostile agent

Before anything goes live, miji checks that the person approved the exact version being applied: the approval is tied to one build of the review page, the files shown must be unchanged (in content, and in whether each is executable, which is the one permission git keeps), and everything written or removed must have been on the page. This stops a careful agent from applying a stale or different version by mistake. It does not stop an agent that sets out to forge an approval, and we accept that, because the approval record is a file and the agent that runs miji can write files.

## Considered Options

- **A hook or permission rule that blocks the agent from writing approval records.** Rejected: the agent has shell access and can change the hook's configuration or the files it checks, and miji must not change tool settings in any case.
- **A secret the agent cannot read or write** (a separate OS user, or a keychain prompt that needs the person present). This would work, but it is far heavier than a tool for organizing skills warrants.

## Consequences

The documentation says plainly what the check is and is not. The person's real backstop is git: nothing miji does is committed without them, so a forged approval still has to pass their own review of the diff. The same limit applies to approvals recorded from chat. The same goes for the history: a folder made by hand under `history/` with a complete record also makes a skill count as in the manual.
