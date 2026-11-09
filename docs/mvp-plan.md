# Plan to the FAT (proposal, adjust with the team)

The lecturers' recommended approach (deck 04, slide 06): minimal code examples first, combine them into a standalone programme, extend feature by feature and test, then show it to the client (the exam). Dates below are from the course schedule; **the milestone dates are our proposal.**

| Date | Course event | Our milestone |
|---|---|---|
| Mon 9 Nov | Lecture (Nocker) | Repo on GitHub, everyone can run `python main.py`. Find the data from the 30 Oct data acquisition (video and IMU): who has it, put it in the Drive. |
| Wed 11 Nov | Lecture (Nocker) | Step 1-3 of the lecturers' list as separate small scripts: IMU data readable and plotted; video readable; a Tkinter window that plots something. Write findings into `decisions.md`. |
| Wed 18 Nov, Thu 19 Nov | Lectures (Hollaus) | MVP v0: one programme that loads a video and an IMU file and shows both signals (not yet synchronised). Ask the open questions in `requirements-tracker.md`. |
| Mon 23 Nov, Thu 26 Nov | Lectures (Nocker) | M3 working: event found in both signals, offset applied, check on at least two recordings. Must-haves complete on real data. |
| by Wed 2 Dec | | Optionals, cheapest first (suggestion: O3 markers, O2 save, O1 video embed, then O4/O5). **Feature freeze.** |
| 3-9 Dec | | Rehearsals with `docs/fat-rehearsal.md`, clean-machine install test, fallbacks, README check, everybody answers `/quiz` on every module. |
| **Thu 10 Dec** | **FAT / presentation (4 units)** | Present to the lecturers (athlete and coach). |

Rules for the plan: a Must that fails on a fresh recording blocks every optional. If a milestone slips, cut optionals, never the rehearsal week.
