---
name: frame-capture
description: Capture 10 consecutive frames at the native frame rate plus one second of video, to find visual bugs a single screenshot misses - z-fighting, shadow flicker, shimmer, popping, clipping, unnatural animation. Use after changing anything visible in a 3D or 2D game (models, materials, shaders, lighting, shadows, camera, animation, particles, UI motion), when checking or reporting a visual glitch, and before a visual review.
---

# Frame capture

Two outputs, for two kinds of bug:

- **10 consecutive frames, camera locked:** flicker, z-fighting, shimmer. Frames spread across a second would skip changes that happen from one frame to the next.
- **1 second of video:** how motion looks.

## Godot

```bash
.claude/skills/frame-capture/capture.sh --godot . --scene res://scenes/main.tscn --name porch-shadows
```

Options: `--warmup 60` (frames to skip before recording, for loading and shader setup), `--fps 60`, `--out <dir>`. Arguments after `--` go to the game, so a debug flag can place the camera. `GODOT=<path>` picks the Godot binary; match the version in `project.godot`.

It opens a real window for a short time, because headless Godot renders nothing. It uses Movie Maker mode, so every frame is saved losslessly at a fixed time step. That also means it **cannot show stutter or a low frame rate**; measure those with a profiler.

The scene has to start by itself where the bug is. If the project starts at a menu, or its camera moves, use or add a small debug scene or flag that fixes the camera on the subject.

## Everything else

Record a clip with the project's own tools, then split it:

```bash
.claude/skills/frame-capture/capture.sh --video clip.mp4 --start 2.0 --name shoreline
```

- **iOS Simulator:** `xcrun simctl io <udid> recordVideo --codec h264 clip.mp4`, stopped with Ctrl-C (SIGINT).
- **Browser (Three.js, canvas):** screenshots taken in a loop are not consecutive frames. If the project can step its loop by a fixed 1/60 s, step and screenshot 60 times, then use `--frames <dir of PNGs>`. Otherwise record the screen.

Compression in a recorded clip can look like shimmer or hide it. Say so when a finding rests on one.

## Reading the result

The output folder is `.ai/captures/<date-time>-<name>/`, which git ignores:

| File | Use |
|---|---|
| `sheet.png` | all 10 frames; look here first |
| `frames/01.png` … `10.png` | full size |
| `diff-sheet.png` | change between neighbouring frames, brightened 8 times |
| `clip.mp4` | one second, for people |
| `second.png` | 10 frames spread over that second, for judging animation without playing video |

With the camera locked and nothing moving, the diff should be black. Bright bands where two surfaces meet suggest z-fighting; bright speckle along shadow edges suggests shadow flicker. Real motion, particles, wind and TAA also show up, so confirm in the frames before calling it a bug.

Take at least one capture per thing that changed, from the angle a player sees. For flicker, also try a grazing angle and a far distance, where it is worst.

## Keeping evidence

For a bug that stays open, put the capture folder's path in the handoff's **Bugs** section. Captures are local to this Mac, so if `/Volumes/home/GamesDev` is mounted, copy that folder to `/Volumes/home/GamesDev/<repo>-logs/<date>-<name>/` and give that path instead. Do not commit captures.
