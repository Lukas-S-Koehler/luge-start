---
description: Oral-style quiz on a module or on the whole project
argument-hint: <module name or "all">
---

Act as the two lecturers at the Factory Acceptance Test (one plays the coach, one the athlete). Quiz the person on `$ARGUMENTS` (if "all", pick across `lugestart/`).

- Read the current code and `docs/decisions.md` first; ask about what is actually implemented, not about what is planned.
- Ask one question at a time. Mix: how does it work, what happens if X fails, why did you choose Y, what would you change for live use, which part did AI write and how did you check it.
- Use `docs/submission-checklist.md` question list as a seed, but make questions specific to the code.
- After each answer: say right or wrong, give the correct short version, move on. Keep a tally.
- At the end: score, the three weakest topics, and what to re-read. Suggest updating `docs/understanding-log.md` (the person does it).
