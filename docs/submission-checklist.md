# Submission checklist (video + code + Quick Start)

Replaces the old FAT rehearsal page. On 10 Dec the class visits the Rodel Austria ramp, so the assessment is now a **submission via Sakai** (lecturers' announcement, 26 Nov 2026). The submission deadline is `[CONFIRM]` (Sakai assignment not yet open).

## What must be submitted
1. **Video** of the application: screen recording of the GUI (OBS or any recorder) showing what it does, how the GUI works, and how video and IMU data are analysed. Extra material is welcome (the recorded start video, visualisations, results, explanation of the analysis approach).
2. **Complete source code**, in a Git repository the lecturers can access (submit the link), with all necessary files.
3. **Quick Start guide**: install, configure, run, as fast as possible for someone who did not write it. Ideally with **example video and IMU data** that can be loaded straight away.

They evaluate video, code, documentation and example data. They will **run the program from our instructions**, so a clean install must work.

## Consequences for the design
- The graders have no Xsens sensor and probably no matching webcam. The **offline path** (open recording, synchronise, analyse) must work with the bundled example data and without the Xsens SDK. Recording is a bonus shown in the video.
- The repo must run on a machine we have not touched: pinned versions, no machine-specific files, no placeholder URLs.
- The video is where the optionals and the analysis become visible. A feature that is not in the GUI and not in the video does not exist for the graders.
- A re-recordable video makes live robustness less critical. Reproducibility and a clear story matter more.

## Before submitting
- [ ] Fresh clone on a clean machine/user: Quick Start works in under 10 minutes using only the README.
- [ ] Versions pinned (`requirements.txt` or lock file) for the Python the README names.
- [ ] Example data in the repo (small, no identifiable people unless they agreed), plus a one-line "open this recording" instruction.
- [ ] The example recording synchronises and shows the analysis correctly.
- [ ] Repo link works for the lecturers (access granted, or public); no secrets, no machine-specific files (`data/imu_addresses.json` is ignored).
- [ ] Course material and photos of named athletes (`reference/`, the Xsens manual) checked: allowed to be in a repo the lecturers open?
- [ ] Demo video recorded, watched once end to end, audible and readable at full-screen.
- [ ] Video shows: GUI tour; recording (or a recorded run); marker tracking; the sync event and shift; each optional we claim; limits stated honestly.
- [ ] `docs/ai-use-log.md` complete and honest. `docs/references.md` lists all third-party code, and it is referenced in the code too.
- [ ] README top section: what it is, Quick Start, where the example data is, what each tab does.

## Questions we should still be able to answer (the lecturers may ask follow-ups)
1. Why can the IMU not give a reliable position, and what do we use it for instead?
2. How does the marker detection work, and what happens when the marker is lost?
3. Which physical event do you align on, why that one, and how do you detect it in each signal?
4. What exactly does the synchronisation change in the data, and what does it not change?
5. How do you know the sync is right? (Evidence: overlay of independent events, repeated runs.)
6. What is the time resolution of the video and of the IMU, and what does it mean for the sync accuracy?
7. Which parts did AI write, and what did you check yourself?
