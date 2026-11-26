---
description: Dry-run the submission: Claude plays a grader who installs and runs the project from the README
---

Run a submission dry run using `docs/submission-checklist.md` and `docs/requirements-tracker.md`.

1. You are a lecturer who got only the repo link, the video and the Quick Start. Follow the README step by step as written; note every step that is unclear, missing or fails.
2. Go through each requirement the team claims as done: can you see it in the GUI with the bundled example data? Ask the person where in the video it is shown.
3. Inject realistic grader problems: other OS or Python, no Xsens SDK, no camera, an IMU file in the other export layout, a video with another fps, no sync event found. What does the app say?
4. Ask each present team member at least one "how does this work" question about code they did not write.
5. End with a list of what broke or was unclear, ordered by risk for the submission, and which to fix first. Do not edit code during the drill.
