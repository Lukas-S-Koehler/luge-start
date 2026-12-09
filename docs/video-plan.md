# Submission video: detailed plan and script (2026-12-09)

Due on Sakai **Thu 10.12.2026, 23:59** (resubmissions until 20.12.2026, 23:59). No length is given `[CONFIRM]`; aim for **8-10 minutes**. The graders score each requirement from this video, so **every requirement gets its own moment, named on screen and in words** ("This is requirement M3, synchronisation").

## 0. Before recording (30 min)
1. `git checkout submission && git pull`, start the app with `./run.sh` (or `.venv/bin/python main.py`).
2. Prepare bundles so nothing waits on tracking during the recording: open `data/official_15` (Open recording...), press Synchronise, **Save bundle** as `official_15`. Same for `official_22` (for Compare). Close the app.
   Also run `python tools/results_report.py data/ --out docs/results --example official_15` once (about 10 min the first time, cached after) and open the PNGs in Preview, ready for Clip 8b.
3. macOS: System Settings > Privacy & Security: allow OBS for Screen Recording and Microphone. Turn on Do Not Disturb. Hide the Dock and desktop icons. Close other windows.
4. OBS: Settings > Video: base and output 1920x1080, 30 fps. Output: recording format MP4 (or MKV, then File > Remux to MP4), quality "High". Audio: your microphone; record 5 s and listen (no echo, no noise).
5. OBS scene "App": macOS Screen Capture of the app window only (no notifications). Scene "Talk" (optional): webcam + title slide for intro and outro.
6. App window: maximise it; matplotlib text must be readable at 1080p. Move the mouse slowly; pause 1-2 s on each result.
7. Record **one clip per section** below (Start/Stop Recording each time). A mistake costs one clip, not the video. Join the clips in iMovie (or QuickTime: Edit > Add Clip to End). Optional: a title card per section with the requirement IDs.

## 1. Script
Times are targets. "Say" is a suggestion: say it in your own words.

Key facts to have ready (from the 10 official takes, 2026-12-09): sync offset -0.03 to -0.13 s, correlation 0.95-1.00, all GOOD; IMU at 120 Hz, video 30 fps (sync resolution 10 ms, below one frame of 33 ms); the sled pitches only about +-1 deg; marker found in about 35-73 % of frames because it is lost in the push and after the sled leaves.

### Clip 1: Intro (0:00-0:40), scene Talk or title slide
- Show: title "Luge Start: synchronising video and IMU", names, course; then 5 s of the raw start video (official_15 in QuickTime).
- Say: "A luge start takes a few seconds. Coaches want the video and the IMU on one time axis. Our set-up: an ArUco marker and an Xsens DOT on the sled, a laptop camera from the side. Our Python app tracks the marker, reads the IMU, synchronises both and shows them together."

### Clip 2: Quick Start (0:40-1:20)
- Show: Terminal, `git clone <repo link>`, `cd luge-start`, `./run.sh`; the app opens on the synthetic example with the green badge.
- Say: "One command creates the environment, installs pinned packages and opens an example. The README explains it for Windows, macOS and Linux."
- Tip: record `git clone` into a fresh folder beforehand so the install has already run; show the command and the app opening.

### Clip 3: Measurement tab, open a real take (1:20-1:50)
- Click **Open recording...**, choose `official_15` (raw recording; tracking runs, about 15 s; you can cut the waiting). When tracking ends the app synchronises on its own and the badge turns green.
- Point at the info line: video 15 s, 30 fps, marker found in 73 % of frames, IMU 17 s at 120 Hz.
### Clip 3b: Synchronisation happens on opening: M3 (1:50-3:00), the most important clip
- Opening the recording already synchronises it (no button needed). Pause on the green badge: one sentence with the time shift of the IMU axis (it started first), and the correlation of video and IMU acceleration over the rocking.
- Point at the dashed line "max extension" in all plots and the phase strip: the furthest point back before the push.
- Analysis tab: point at the bottom plot, "Acceleration along x: video vs IMU": both in m/s^2 on top of each other, with r and the IMU/video amplitude ratio during rocking in the title (about 0.97-0.99 and 0.93-1.01 on takes 1 and 22). Same shape and same size: the visible proof of the sync and of both sensors. Then the velocity plot: the dashed IMU line carries the speed through the push where the camera loses the marker.
- Say: "Requirement M3. The camera and the IMU have their own clocks, so there is an unknown time offset. The video gives the sled acceleration when we differentiate marker x twice; the IMU measures the same acceleration. We low-pass both at 2 Hz and search the time shift with the highest correlation. It is a pure time shift: the curves are not changed, only moved. It needs only the rocking phase, so it works although the marker is lost in the push. On all ten official takes the result was good, correlation above 0.95, offsets around minus 0.1 seconds. The dashed line marks maximum extension, the turning point before the push, in both signals. If the correlation is doubtful, the app falls back to an event method and to manual sync."
- Mention that **Synchronise** re-runs it (e.g. after changing settings under Advanced). Then 10 s: click **Manual sync**, show the instruction, cancel or click the two landmarks. Say: "Manual sync is the fallback."

### Clip 3c: Marker position: M2 (3:00-3:40)
- Point at the M2 plot: marker x (direction of travel; the sled moves to the left in the video) and z (up) in metres. Point at a hatched band.
- Say: "Requirement M2: the camera and marker. Each frame is searched for ArUco marker 42; around the last position first, the whole image after a loss. We use one coordinate system for camera and IMU: x is the direction of travel, set by the final push, and up is positive. The image's own axes, x to the right and y down, are flipped to match, so x here is the sled's forward position from its start and z is up, the same as the IMU's z. z stays flat: the floor is level, it moves less than a centimetre. Maximum extension is the lowest point of x before the push. The marker is 150 millimetres, about 56 pixels in the image, which gives the scale in the plot title: about 2.7 millimetres per pixel, so positions are in metres. Hatched bands are frames where the marker was lost: in the fastest part of the push the marker is blurred. We show that instead of inventing data."

### Clip 4: IMU, M1 (3:40-4:40)
- Point at the M1 acceleration plot, then the pitch plot, then the pitch-rate plot. Point at the phase strip on top (rest, rocking, push, glide).
- Say: "Requirement M1: the IMU. Top: the sled acceleration forward and up, gravity removed. Pale is raw, bold is low-passed at 3 Hz: the raw signal is full of wheel vibration. Then the pitch of the seat, and omega, the pitch rate, each in its own plot. Alpha comes from a complementary filter: the gyroscope for fast changes, the accelerometer for the long-term tilt. We learned that the accelerometer mistakes forward acceleration for tilt, so the filter trusts the gyro over a whole rocking cycle. The IMU sits on the sprung seat and is mounted about eleven degrees tilted, so we plot the change from the still start: the rocking only adds one to two degrees. The raw gyro is dominated by wheel vibration, so the y-axis is scaled to the filtered line; the IMU is mounted with a sideways axis along the sled, and the app turns its data into the same x-forward, z-up system automatically."
- Optional: open Advanced, tick "show raw IMU axes" for 3 s, untick.
- Say (M4): "Requirement M4: this measurement tab shows all synchronised signals on one time axis, the video clock."

### Clip 5b: Synchronised video in the Measurement tab: O1 (4:50-5:20)
- Still in the **Measurement** tab: the video panel on the left. Press **Play** for 3 s, then click in a plot just before max extension: the video jumps there and the black line moves through all plots. Step with **<** **>** to the max-extension frame.
- Say: "Optional O1: the synchronised video is embedded in the measurement tab. The black line in every plot is the frame you see; clicking a plot jumps the video there. At the dashed max-extension line the sled is at its furthest point back."

### Clip 6: Analysis tab: O5 (5:20-6:00)
- Switch to **Analysis**. Press **Play** for 3-4 s, then drag the slider, then **<** / **>** frame steps, then click in a plot to jump.
- Say: "Optional O5: the full video player in the analysis tab. The cursor line moves through all plots with the video frame; play at different speeds, step frame by frame, drag, click a plot or a marker in the list to jump. The ring and trail on the video show the tracked marker." (Click the max-extension marker in the list.)
- Scroll to the **Start summary (video + IMU)** box under the plots. Point at three lines: max extension time, pull-back distance, push peak acceleration and speed gained.
- Say: "The start summary turns the synchronised data into coach numbers: when the athlete reached maximum extension, how far back they pulled, and, from the IMU, how hard and how much faster the final push made the sled. For this take the push peaks at about 1.9 m/s squared and adds about 1.4 m/s in 1.1 s."

### Clip 7: Markers: O3 (6:00-6:40)
- Show the marker list (movement start, max extension, peak speed: set automatically). Move the cursor to the first push, **Add at cursor**, name it "1st push". **Rename** one, **Delete** one.
- Say: "Optional O3: markers in the signals. Three landmarks are set automatically, more by hand. They are stored with the data."

### Clip 8: Save, load, compare: O2 + O4 (6:40-7:40)
- **Save bundle** as `official_15_demo`. Show the folder in Finder: video, IMU file, tracking, sync, marks, meta.
- **Open bundle** `official_15_demo`: everything comes back, including the markers and the sync.
- **Compare...** with `official_22`: two starts overlaid, aligned on max extension.
- Say: "Optional O2: one save button writes video, signals, sync and markers into one folder, one unique form. O4: the analysis tab loads saved measurements and visualises them; Compare overlays two starts aligned on maximum extension, so a coach can compare attempts."

### Clip 8b: Does the sync work on every take? (7:40-8:20)
- Show `docs/results/sync_all_takes.png` (all 10 takes, video and IMU acceleration overlaid after the shift), then `sync_summary.png` (offset and correlation per take), then `correlation_curve.png` for official_15. Optional: `pitch_filter.png` when someone asks about alpha, `tracking_coverage.png` when talking about the grey band.
- Say: "We ran the same sync on all ten official takes with one script, tools/results_report.py. Every take synchronises with a correlation between 0.95 and 0.998, and the offsets lie between 26 and 128 milliseconds. The correlation curve has one clear peak, so the shift is not ambiguous. Anyone can reproduce these figures from the repo."

### Clip 9: Limits and next steps (8:20-9:00)
- Show the hatched band in the marker plot again.
- Say: "Limits: in the fastest part of the push the marker is blurred and lost; inside the hatched band we do not draw velocity or acceleration from the video; the IMU covers the push, and its integrated velocity matches the video speed when the marker reappears. A camera with a shorter exposure would fix that. The metre scale is valid in the marker plane, for motion parallel to the image. Pose estimation, O6, is not implemented. All third-party code is referenced in the repo and AI use is documented."

### Clip 10 (optional, Windows): recording a new take (9:00-9:30)
- Only with a Windows laptop, Python 3.10 and the Movella SDK: open "Record a new take", show the camera preview and the IMU connection.
- Say: "The app can also record a new take: webcam and Xsens DOT together; analysis runs on any computer."

### Clip 11: Outro (9:30-9:40)
- Show the GitHub page and README Quick Start. Say the repo link.

## 2. Requirement coverage check (tick while watching the final video)
| ID | Where in the video | Named aloud? |
|---|---|---|
| M1 IMU alpha, omega, x-z | Clip 4 | [ ] |
| M2 marker x, y | Clip 3c | [ ] |
| M3 sync | Clip 3b | [ ] |
| M4 measurement tab, synced signals | Clip 4 | [ ] |
| O1 synced video in the measurement tab | Clip 5b | [ ] |
| O2 save button | Clip 8 | [ ] |
| O3 markers | Clip 7 | [ ] |
| O4 analysis tab save/load/visualise | Clip 8 | [ ] |
| O5 video player + vertical line | Clip 6 | [ ] |
| Results on all takes | Clip 8b | [ ] |
| Start summary | Clip 6 | [ ] |
| O6 pose | Clip 9 (not done, said so) | [ ] |
| Quick Start | Clip 2 | [ ] |

## 3. Submission
1. Watch the joined video once at full screen: readable, audible, every row above ticked. Export 1080p MP4 (iMovie: Share > File, 1080p, quality High). If the file is too big for Sakai, use 720p.
2. Merge `submission` into `main` on GitHub (Pull request > Merge), so the repo link opens on the final code.
3. Make the repo public (GitHub > Settings > General > Danger Zone > Change visibility). Agreed: public as it is, history included.
4. Zips: `git archive -o luge-start.zip main` (code backup) and the saved bundle as example data: `zip -r luge-start-example-official_15.zip official_15`. Check the README Quick Start with that zip on a clean folder once.
5. Sakai "Hand in your Project": upload the video and both zips, paste the repo link. Resubmissions are possible until 20.12.2026 23:59 if anything needs fixing.
