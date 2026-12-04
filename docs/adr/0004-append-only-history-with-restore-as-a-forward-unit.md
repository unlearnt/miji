# History is append-only, and getting something back is a new unit

Every applied unit is one entry in the history, holding the complete before and after of every file it touched, including files outside the skills folder. Entries are never edited or deleted. There is no undo: to get an earlier state back, the person chooses which parts of it they want, and miji builds a new state from the current one plus those parts and appends it as a restore. From `a -> b -> c`, wanting `a` back produces `a -> b -> c -> d`, where `d` carries the chosen parts of `a`.

The history is the record of what is in the manual. The manifest is a cache rebuilt from it. Entries are named by timestamp and a short slug, not a counter, so two people on separate branches can both append without colliding.

## Considered Options

- **An undo command that reverses one unit.** Rejected: once later units have built on it, undoing it either throws their work away or has to be refused, and both are surprising. A forward restore has neither problem, because nothing is removed from the history and the person picks what comes back.
- **The manifest as the record, rewritten in place.** Rejected: it could disagree with the changelog and archive, and a merge conflict in it could corrupt the record of what was adopted.
- **Using git as the history.** Rejected: miji leaves committing to the person, a unit is not one commit, and a project need not be a git repository.

## Consequences

The history grows with every change and is never pruned. Because it is committed, a teammate who lost a skill to someone else's cleanse can restore it themselves, which is what protects them now that usage logs are personal and never shared. Restoring a whole skill exactly as an approved unit left it needs one yes in chat; restoring parts, a changed version, or a version that was never reviewed is still a restore but takes both reviews. A change made by hand outside miji is recorded as an `observed` entry, which is part of the history but not a unit.

A unit may edit a pending skill it does not adopt, to rewrite a call to a skill it renames (see 0001). That is recorded as an ordinary edit in the unit's entry, with the file before and after, and the skill stays pending. The scan's memory of what that skill looked like is brought up to date only when it held the version before the edit, so a change someone made by hand in the meantime still shows as a change.

An entry holds project-relative paths only, never a path on someone's machine, and a test searches everything kept outside `local/` for one. An entry's copy of a skill holds everything in its folder except `__pycache__` and `.DS_Store`, which are never part of a skill; the same list of files is what is checked against git's ignore rules (see 0001), so nothing is copied unchecked and nothing is lost unseen. A skill holding `node_modules` or a repository inside it can be archived and restored whole, but is not adopted, merged or transformed as it is. One limit is git's, not miji's: git does not commit what is inside a repository kept in an entry, so that part can be restored only on the machine that archived it, and miji says so when it happens.

The same holds for where a transferred skill came from. An origin inside the project is recorded by its project-relative path. One outside it, in a personal skills folder or anywhere else on the machine, is recorded as the kind of place and the folder's name, with a random key and no path; the path itself stays in `local/` under that key, on the machine that made the transfer, one key for each folder however many times it is transferred. Two such origins are the same one when this machine knows both paths and they lead to the same real folder, whichever link each was reached through; when it does not know one of them, as with a teammate's record, the kind of place and the folder's name decide. The cost is that only that machine can check such an origin for updates; a teammate is told it is not on their machine.

The rule covers what a person types as well as what miji works out. An origin given as free text is committed as typed, so a text holding a path on this machine is refused when it is given, without repeating the path, and the person is pointed to saying where in words or to transferring the folder itself, which records it without its path.
