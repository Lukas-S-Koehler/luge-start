# Architecture

Goal of this page: be able to answer "Could you present your architecture? What should each component do?" (lecturers' slide 05, deck 04) in two minutes at the whiteboard.

## Data flow
```
video file ──► vision.tracker.track_marker() ──► MarkerTrack (t_s, x_px, y_px)
                                                      │
                                           sync.events.find_event_video()
                                                      │ Event
IMU file ───► io.imu_csv.load_imu() ───► ImuRecording        ▼
                    │                          sync.estimate.estimate_offset() ──► SyncResult (offset_s)
         sync.events.find_event_imu() ── Event ───────────▲
                    │
                    └──────────► sync.estimate.shift_imu() ──► ImuRecording on the video timeline
                                                      │
                                                      ▼
                                gui/app.py  Measurement tab: synchronised signals (M4)
                                        optional: video (O1), save (O2), markers (O3)
                                        Analysis tab: load (O4), video player (O5), pose (O6)
```

## Components
| Module | Job | In | Out | Requirement |
|---|---|---|---|---|
| `vision/tracker.py` | Find the marker in every frame | video path | `MarkerTrack` | M2 |
| `io/imu_csv.py` | Read the IMU export | file path | `ImuRecording` | M1 |
| `sync/events.py` | Find the shared physical event in each signal | `MarkerTrack`, `ImuRecording` | `Event` | M3 |
| `sync/estimate.py` | Compute and apply the time shift | two `Event`s | `SyncResult`, shifted `ImuRecording` | M3 |
| `gui/app.py` | Show everything, let the user act | all of the above | window | M4 and optionals |
| `io/bundle.py` (later) | Save and load a measurement in one agreed form | all of the above | files | O2, O3, O4 |

Contracts live in `lugestart/models.py`. Keep them stable: if a contract changes, tell the team, because three modules depend on it.

## Rules that keep it simple
- Processing modules (`vision`, `io`, `sync`) know nothing about Tkinter. The GUI calls them. That lets us test them in a notebook and keeps the GUI thin.
- Long work (reading a video) must not freeze the window: run it in a thread or process frames in small steps with `after()`. Decide when the first video is loaded in the GUI.
- Every function that can fail returns a clear message to the GUI instead of crashing (see CLAUDE.md rule 9).

## Update this page when the design changes
Add a dated line below for every architecture decision.
- 2026-11-09: initial design from the course README and slides (stubs only).
