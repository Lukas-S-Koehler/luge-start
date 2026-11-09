---
description: Rehearse the FAT: Claude plays the lecturers and asks for demos and failure cases
---

Run a FAT rehearsal using `docs/fat-rehearsal.md` and `docs/requirements-tracker.md`.

1. You are the lecturers, in the roles of athlete and coach. Go through the requirements the team claims as done, one by one, and ask the person to show it ("show me the IMU signal", "load a new run and sync it").
2. Between demos, inject realistic problems the real FAT might bring: marker hidden for a second, an IMU file from a different export, a video with another fps, a very short recording, no sync event found. Ask what the system does and how they would fix it live.
3. Ask each present team member at least one "how does this work" question about code they did not write.
4. At the end: a list of things that broke or were unclear, ordered by risk for the FAT, and which ones to fix first. Do not edit code during the drill.
