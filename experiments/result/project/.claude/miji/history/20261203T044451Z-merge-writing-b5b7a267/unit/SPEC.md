# Spec: merge writing-beats and writing-shape into fa-writing-shape

## What this does
One article-writing skill with two ways of working: paragraph by paragraph by default, and a beat-by-beat journey (in references/beats.md) when you ask for beats.

## Skills involved
| Before | After |
| --- | --- |
| `writing-shape` | `fa-writing-shape` (base) |
| `writing-beats` | `fa-writing-shape`, `references/beats.md` |

## Decisions
- What should happen to the pair: "1." (merge; paragraph shaping by default, the beat journey when you ask for beats).

## What stays, what comes in, what is dropped
- The two "Grounding" explanations are kept once, from `writing-shape`; the beat-specific part stays in `beats.md`.
- Dropped: the name `writing-beats` and its display metadata.

## Overlap evidence
| Request | `writing-shape` | `writing-beats` |
| --- | --- | --- |
| "Turn my notes into an article" | `Grow paragraph by paragraph.` | `run a beat-by-beat journey, choose-your-own-adventure style` |
| "How should we start?" | `Draft 2–3 candidate openings.` | `Write 2–3 candidate starting beats` |
| "Push on weak parts" | `Push back. Refuse to let weak transitions slide.` | `offer 2–3 candidate next beats` |

Verdict: partial.

## New description
Old: "Writing, exploit: shape raw material into an article, paragraph by paragraph." and "Writing, exploit; assemble raw material into a journey of beats, grounding each term before a beat leans on it."
New: "Writing, exploit: shape raw material into an article, paragraph by paragraph, or as a journey of beats when asked."

## References to update
Any call to the two old names is renamed. You type `/fa-writing-shape`, adding "with beats" for the journey.

## Risks
Both ways write to your article file as you agree each piece. Only you can start it.

## Absorbed: writing-shape
| Job or rule | Status |
| --- | --- |
| Read the raw file in full; never edit it | kept (SKILL.md) |
| Ask once where to save the article | kept (SKILL.md) |
| Loop: prerequisites, candidate openings, grow block by block, append at once, user decides the end | kept (SKILL.md) |
| Grounding rules | kept (SKILL.md) |
| Push back, challenge weak paragraphs | kept (SKILL.md) |
| Mine the pile; name gaps | kept (SKILL.md) |
| Argue format choices | kept (SKILL.md) |
| Re-read before writing; never overwrite blindly; edit in place | kept (SKILL.md) |
| Out of scope: new fragments, editing raw file, publishing | kept (SKILL.md) |
| User-invoked only | kept |

## Absorbed: writing-beats
| Job or rule | Status |
| --- | --- |
| Raw file as a fixed pile; ask once where to save | kept (beats.md) |
| Settle prerequisites; offer 2-3 starting beats before writing; preview unlocks | kept (beats.md) |
| Write only the chosen beat, re-read, offer next reachable beats, loop | kept (beats.md) |
| Grounding definitions | kept (SKILL.md, once) |
| Only offer reachable beats, saying what each grounds; choose prerequisites carefully | kept (beats.md) |
| What a beat is and its size | kept (beats.md) |
| Pull from the pile | kept (beats.md) |
| Ending the journey | kept (beats.md) |
| Append one beat at a time; preserve user edits; rewrite in place | kept (beats.md) |
| User-invoked only | kept |
| Display metadata "agents/openai.yaml" | dropped: the base keeps its own |
