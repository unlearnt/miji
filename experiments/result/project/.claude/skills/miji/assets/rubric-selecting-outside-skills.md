# Rubric for selecting outside skills

How skills found outside this project are compared before any is transferred. Search agents return facts for each candidate under each criterion below; the agent scores each criterion from 0 to 5 by the last column, and `organizer.py candidates table` computes each candidate's weighted total from this file.

Change a weight to say what matters more here (0 leaves a criterion out of the total), or add a criterion as a row. Keep the table's shape: an `id` (lowercase words joined by hyphens), the `criterion`, its `weight` (a whole number from 0 to 10), and `how to score 0-5`. Write `\|` for a bar inside a cell. Text outside the table is for people and is not read.

| id | criterion | weight | how to score 0-5 |
| --- | --- | --- | --- |
| stars | Stars on its code host | 2 | 0 unknown or none; 1 under 10; 2 under 50; 3 under 200; 4 under 1000; 5 a thousand or more |
| last-update | When it was last changed | 2 | 0 unknown or over two years ago; 2 within two years; 3 within a year; 4 within three months; 5 within a month |
| license | Its license | 3 | 0 none stated, or one that does not allow use here; 3 allows use with conditions to meet; 5 permissive (MIT, Apache-2.0, BSD or similar) |
| publisher | Who publishes it | 2 | 0 unknown; 2 an individual with little other work; 4 a known maintainer; 5 the tool's vendor or a well-known organisation |
| fit | Fit with the project's instructions | 4 | 0 contradicts them; 2 needs changes to fit; 4 fits with small changes; 5 fits as it is |
| size | Size and cost to load | 2 | 0 a very long SKILL.md that loads everything; 3 a long SKILL.md; 5 a short SKILL.md with detail in references/ |
| risk | Signs of risk (fewer scores higher) | 5 | 0 runs downloaded code, reads credentials or hides what it does; 3 outward actions that fit its job; 5 nothing found |
