# Rubric for accepting skill changes

What a change to a skill in this manual must meet before it is accepted. When a merge or an improvement has settled, the verifier reads the whole changed skill and its diff against every line below, in a fresh session that is not told who wrote the change, and records pass or fail with one line of reason for each.

Add your team's own lines as rows of the table, such as something no skill in this project may ever do. Keep the table's shape: an `id` (lowercase words joined by hyphens), the `kind` of failure the line reports (`special-case`, `too-specific`, `dropped-behaviour`, `grew-without-reason`, `shape`, or `team-rule` for a line of your own), and the `line` itself, one sentence. Write `\|` for a bar inside a line. Text outside the table is for people and is not read by the verifier.

| id | kind | line |
| --- | --- | --- |
| principle | special-case | The change states a principle that covers the situation, rather than adding a special case for one situation. |
| general | too-specific | The change names or assumes nothing specific to one project, one tool or one test case. |
| nothing-dropped | dropped-behaviour | The change removes nothing the skill did before unless the spec says that behaviour is dropped. |
| words-justified | grew-without-reason | The change does not grow the skill without a reason: every added sentence does work the skill needs. |
| standard-shape | shape | The skill keeps the standard shape: a short SKILL.md saying what to do and when, detail in references/, programs in scripts/, test cases in evals/. |
