# data/

Local copy of recordings. **Not in git** (see `.gitignore`).

Source of truth: the team's shared Google Drive folder `[CONFIRM link]`. Copy the files you need here.

Suggested layout (adjust to what the recordings look like and write the final layout into `docs/decisions.md`):
```
data/
  run01/
    video.mp4
    imu.csv
    notes.txt      # who, when, camera position, marker size, anything odd
```

Keep one tiny synthetic sample (a few seconds, no people) in `data/sample/` as the example data the graders load (see docs/submission-checklist.md).
