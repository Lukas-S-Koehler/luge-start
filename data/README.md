# data/

Local copy of recordings. **Not in git** (see `.gitignore`).

The raw recordings are kept in the team's shared Google Drive (not public, they show people). Copy the files you need here. One real take is in the Sakai submission zip (`official_15`).

Layout of one raw recording (what **Open recording...** expects; the recorder writes it):
```
data/
  official_1/
    official_1.mp4             video
    official_1.mp4.times.csv   time stamp of every frame
    official_1_imu.csv         Xsens DOT export
```
A saved bundle (**Save bundle**) is one folder with video, IMU file, tracking, sync, marks and meta; open it with **Open bundle...** or `python main.py <folder>`.

The committed example (synthetic, no people) is in `samples/synthetic_start`, not here.
