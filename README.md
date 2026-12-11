# Portrait: a robot arm draws a face

<!-- Sim Jam entry. Replace every TODO. Judges score "can a developer who has
     never seen this run it?" from this file alone. -->

A UFactory Lite6 in MuJoCo draws your portrait. `run` takes a photo with the machine's webcam, traces its
strongest edges into pen strokes, and the arm draws them in a neon-lit cell, with its tool
pointing straight down. After every waypoint the service reads the arm's real end position back from the
simulator. A passing run reaches every point within 3 mm of the plan. With no webcam (or a blocked one) it
draws a built-in face instead, so the test always runs.

- Simulator: MuJoCo on a laptop (Apple Silicon Mac)
- Module: `hackathons:armfarm-portrait`
- Team: NATE DAWG (Nathaniel Sokoll-Ward)
- Video: judges' recording at the event. A full webcam-to-drawing version of this demo, with its own MuJoCo cell and live page, is at https://github.com/nsdub/armfarm-portrait-sim

## Run it

<!-- For a stranger with a Viam account and nothing else. -->

1. Create a machine in the Viam app.
2. CONFIGURE tab, JSON view, paste [`machine-configs/mujoco.json`](machine-configs/mujoco.json) or [`machine-configs/isaac.json`](machine-configs/isaac.json), whichever simulator this entry uses. Save.
3. Install viam-server on your laptop (the app's setup instructions for the machine), and start it. The
   config binds to port 8090 so it can sit beside another viam-server on 8080; drop `network` if you don't need that.
4. In LOGS, wait for `viam-labs:mujoco-sim` (about 250 MB on first start) and `hackathons:armfarm-portrait` to
   start, and for `pen-arm`, `sim-world` and `scene-cam` to be ready. The first start takes a few minutes.
5. Open `scene-cam` (CONTROL tab, or add it to Quick Test) to watch the arm draw.
6. Webcam: the `webcam` component is an image-file camera that reads `~/.armfarm/camfeed/latest.jpg`
   (change `color_image_file_path` to suit). Keep it fed from your browser, which already has camera access:
   `mkdir -p ~/.armfarm/camfeed && cp scripts/webcam_feed.py ~/.armfarm/camfeed/ && python3 ~/.armfarm/camfeed/webcam_feed.py`,
   then open http://localhost:8765 in Chrome and allow the camera. It saves a frame every second. Without it,
   `run` draws the built-in face.

## Run the task

Send these to the `simjam-test` service (CONFIGURE tab, the service's DoCommand box):

| Command | Returns |
| --- | --- |
| `{"command": "reset"}` | `{"reset": true}` |
| `{"command": "run"}` | `{"passed": true or false, "summary": "...", "metrics": {...}}` |
| `{"command": "status"}` | The last `run` result |

`run` grabs one frame from `webcam`, crops it square, finds its edges (OpenCV Canny) and keeps the longest
contours up to `max_points` points (90 by default), scaled into a 110 mm square. For each stroke it lifts the
pen over the start, lowers it to the drawing plane, follows the stroke point by point with the built-in motion
service planning every move, and lifts again. After each point it reads `get_end_position` and keeps the worst
distance from the planned point. It passes when every point was reached within `tolerance_mm` (3 mm by default).
Set `tolerance_mm` to 0.01 to see it fail. The result says which picture it drew (`source`: webcam photo or
built-in face). `reset` sends the arm home through the world's own reset.

| Service attribute | Default | Meaning |
| --- | --- | --- |
| `world` | `sim-world` | the mujoco-sim world |
| `arm` | `pen-arm` | the arm that draws |
| `camera` | none | camera to photograph; leave out to always draw the built-in face |
| `max_points` | 90 | most pen-down points in a photo drawing |
| `tolerance_mm` | 3.0 | pass limit | The task itself is `run_task` in [`src/models/simjam_test.py`](src/models/simjam_test.py).

## What can go wrong

- `run` returns an IK or "no solution" error: the drawing sits at x 240 to 360 mm, z 150 mm in front of the arm.
  If you move the arm or the drawing (CX, CY, PLANE_Z in the code), keep it within the Lite6's reach.
- Nothing moves: check LOGS for the mujoco-sim module still downloading on first start.
- `source` says built-in face: the webcam gave no frame. Check the http://localhost:8765 tab is open and says
  "sent" with a fresh time.
- Editing the config during a run resets the cell and the run fails. Leave it alone while it draws.

## Assets

None in this repository. The neon lights, pillars and floor strips are plain props and lights in the config. The Lite6 model, the world and the camera come from the `viam-labs:mujoco-sim`
module (MuJoCo Menagerie's Lite6).

## Develop

| Do | Command, from this directory |
| --- | --- |
| Rename the module (once, first) | `python3 scripts/rename.py <your-module>` |
| Register the module (once) | `viam module create --name <your-module> --public-namespace hackathons`, then `viam module update` |
| Publish a version | `viam module build start --version 0.0.1 --from-source --wait` |
| Hot reload onto one machine | `viam module reload --part-id <part id>` |
| Build locally | `./setup.sh && ./build.sh` |

## License

Apache-2.0. See [LICENSE](LICENSE).
