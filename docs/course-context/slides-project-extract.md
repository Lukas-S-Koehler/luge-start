# Project-relevant slide extract (decks 01-04)

Condensed by Claude from the lecturers' PowerPoint files on 2026-11-09 (text and picture content only; speaker notes were empty). The slides themselves are not copied into this repo.

## Deck 03: The Problem (Hollaus, Nocker)
The luge start: how does a good start work? Side view and back view of the athlete on the sled.
- **Measure with IMU** (axes x, y, z). Imagined result: clean x(t) and v(t). **Reality: drift.**
- **Measure with camera.** Imagined result: clean x(t), v(t). **Reality: noise.**
- **Measure with force-torque sensor** (Fx, Fz, left and right). Imagined result clean. **Reality: noise and model** (not part of our requirements).
- Goal: "What leads to better performance?" Isometric muscle force, force direction, timing, flexibility, kinetics, kinematics.
- **Goal for us: a camera-based system in sync with an IMU, plus visualisation and pose estimation.**
- Requirements: see CLAUDE.md. Slides 14, 15 and 19 are pictures: the MoSCoW graphic (Must have: critical for successful delivery; Should have: important but not necessary; Could have: could improve; Won't have: least critical or not appropriate now), and a "Non-requirements" slide whose content is a picture only.
- **Boundary conditions:** 2-3 people per team; the lecturer represents the client and the advisor at the same time; reference code of third parties.
- **Discuss (slides 21-25)** and "find a common ground on what it should be":
  - Geometric setup: where is the athlete, the camera, orientation of both, boundary conditions for markers?
  - IMU integration: placement, orientation, expected accelerations and angular velocities?
  - Camera: which camera, compatibility with the video package, minimum frame rate, minimum resolution?
  - Video processing: package (OpenCV, YOLO), marker detection and tracking, storage of positions, what happens on an error in any task?
  - Visualisation: packages (Tkinter, Dash), live or not, what first, logical order of tasks, what happens on an error?

## Deck 04: The next steps (How to solve it)
- Must-haves: synchronise the two measurements (9 %), GUI with measurement tab showing synchronised signals (9 %).
- Approach: **Minimum Viable Product, "Are we there yet?"** Questions to the group: where do you see your group at the moment, can you present your architecture, can you present what the components should do?
- Steps: (1) implement something so we can access IMU data, (2) access video data, (3) visualise some data, (4) combine the minimal examples into a standalone software and test it, (5) extend feature by feature and test, (6) show it to the client who tests it (**this is the exam**).

## Deck 01: Concepts and standards (background for the oral part, not graded in the FAT)
- Popular vs elite sport: popular = one fits all, low cost, large scale, simple metrics, standards by authorities (ISO, FDA); elite = individualised, costs secondary, performance is key, standards by associations (e.g. FIS), marginal gains. Elite innovations reach popular sport with a delay (e.g. within about 1-2 years, details differ strongly).
- Individualisation: anthropometry, optimal design for higher demands, wind-tunnel position, suit.
- Standards by sport (football, cycling, climbing, ski, luge ...); football ball standards as an example (rules 1863, first major ball improvement nearly a century later).

## Deck 02: Modelling and case studies (not graded in the FAT)
- Modelling gives better understanding and better performance. Methods named: finite element method, computational fluid dynamics, Newton's second law, Lagrangian modelling.
- Case studies: Streif (Daniel Albrecht crash, 22.01.2009; which phase is crucial; own shape optimisation for big air, ski jump); Seeker passing machine (release mechanism, prediction model, energy conservation, experimental validation).
