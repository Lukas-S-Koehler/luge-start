# FAT rehearsal and checklist

What we know: the assessment is "Present your project in a factory acceptance test scenario. The lecturers take the role of an athlete and a coach and the group has to present to them. Tests will be carried out to see whether the requirements are fulfilled or not." (course overview, date 10.12.2026, 100 % of the grade). Everything else on this page is **our inference** about what that means, so check it with the lecturers.

## Likely shape (inference)
- A short demo of the system, then tests of the requirements, probably including a **new measurement** and questions to each team member.
- They may check each requirement on the checklist, so make each one demonstrable in about a minute.

## Before the day
- [ ] Fresh clone on a clean machine (not a developer laptop): install and run in under 10 minutes using only the README.
- [ ] `requirements-lock.txt` made from the working environment.
- [ ] Demo recordings on the machine we present from, plus a copy on a USB stick (the Drive may not be reachable).
- [ ] A 60-second demo script per requirement (M1-M4 and each optional we claim): which button, what the audience should see.
- [ ] Workflow for a **new** run: record or select video, load IMU file, process, show. Time it. It must work with someone watching.
- [ ] Failure cases rehearsed: marker hidden for a moment, wrong IMU file, no event found. The GUI shows a message and carries on.
- [ ] Fallback if the live camera misbehaves: pre-recorded video through the same pipeline.
- [ ] Every team member can explain every module (run `/quiz` on each; log in `understanding-log.md`).
- [ ] `docs/ai-use-log.md` is complete and honest.
- [ ] All third-party code is referenced in `docs/references.md` and in the code.

## Questions we should be able to answer (draft, extend after each `/quiz`)
1. Why can the IMU not give a reliable position, and what do we use it for instead?
2. How does the marker detection work, and what happens when the marker is lost?
3. Which physical event do you align on, why that one, and how do you detect it in each signal?
4. What exactly does the synchronisation change in the data, and what does it not change?
5. How do you know the sync is right? (Evidence: overlay of independent events, repeated runs.)
6. What is the time resolution of the video and of the IMU, and what does it mean for the sync accuracy?
7. What would you change to make it work live?
8. Which parts did AI write, and what did you check yourself?

## Day of
- [ ] Arrive early, run the demo once with the real setup.
- [ ] Split who talks: architecture, demo, robustness, limits.
- [ ] Say honestly what does not work and what we would do next.
