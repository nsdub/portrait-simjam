"""The simjam-test service: reset the scene, run the task once, report the result.

Judges and the Sim Jam check script send this service three DoCommands:

    {"command": "reset"}   -> {"reset": true}
    {"command": "run"}     -> {"passed": true, "summary": "<one line>", "metrics": {...}}
    {"command": "status"}  -> the last run's result

Write your task in `run_task`, and anything your scene needs before a run in
`reset`. Add attributes and dependencies as your scene needs them.
"""

import math
import time
from typing import ClassVar, Mapping, Optional, Sequence, Tuple

from typing_extensions import Self
from viam.components.arm import Arm
from viam.components.camera import Camera
from viam.components.generic import Generic as GenericComponent
from viam.proto.common import Pose, PoseInFrame
from viam.services.motion import Motion
from viam.logging import getLogger
from viam.proto.app.robot import ComponentConfig
from viam.proto.common import ResourceName
from viam.resource.base import ResourceBase
from viam.resource.easy_resource import EasyResource
from viam.resource.types import Model, ModelFamily
from viam.services.generic import Generic
from viam.utils import ValueTypes, struct_to_dict

LOGGER = getLogger(__name__)


class SimJamTest(Generic, EasyResource):
    # The middle part is your module's name. scripts/rename.py sets it here, in meta.json and in the machine configs.
    MODEL: ClassVar[Model] = Model(ModelFamily("hackathons", "armfarm-portrait"), "simjam-test")

    world: GenericComponent
    arm: Arm
    last_result: Optional[dict] = None

    @classmethod
    def new(cls, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> Self:
        resource = super().new(config, dependencies)
        resource.reconfigure(config, dependencies)
        return resource

    @classmethod
    def validate_config(cls, config: ComponentConfig) -> Tuple[Sequence[str], Sequence[str]]:
        """Check the attributes and return the names of the resources this service depends on.

        viam-server starts the required dependencies first and passes them to
        `new` and `reconfigure`. TODO: add your arm, gripper, camera, ...
        """
        attrs = struct_to_dict(config.attributes)
        world = str(attrs.get("world", "sim-world"))
        optional = [str(attrs["camera"])] if attrs.get("camera") else []
        return [world, str(attrs.get("arm", "pen-arm")), str(attrs.get("motion", "builtin"))], optional

    def reconfigure(self, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> None:
        attrs = struct_to_dict(config.attributes)
        world = str(attrs.get("world", "sim-world"))
        self.world = dependencies[GenericComponent.get_resource_name(world)]
        self.arm_name = str(attrs.get("arm", "pen-arm"))
        self.arm = dependencies[Arm.get_resource_name(self.arm_name)]
        self.motion = dependencies[Motion.get_resource_name(str(attrs.get("motion", "builtin")))]
        self.tol_mm = float(attrs.get("tolerance_mm", 3.0))
        self.camera = dependencies.get(Camera.get_resource_name(str(attrs["camera"]))) if attrs.get("camera") else None
        self.max_points = int(attrs.get("max_points", 90))
        self.source = "built-in face"

    async def reset(self) -> dict:
        """Put the scene back to its starting state."""
        # The world's own reset sends arms home and props back to their spawn poses.
        await self.world.do_command({"command": "reset"})
        self.last_result = None
        # TODO: anything else your scene needs before a run.
        return {"reset": True}

    async def run_task(self) -> dict:
        """Your task: drive the robot once, then decide whether it passed.

        Return {"passed": bool, "summary": "<one line>", "metrics": {...}}.
        `run` adds the run time to metrics, so you don't need to time it.
        As shipped it moves nothing.
        """
        # The Lite6 draws a portrait (face outline, two eyes, a smile) with its tool pointing straight down on a
        # drawing plane in front of it. After every waypoint the real end position is read back from the
        # simulator; the run passes when every point was reached within tolerance_mm of the plan.
        strokes = await self.picture()
        worst, points = 0.0, 0
        for stroke in strokes:
            x, y = stroke[0]
            await self.move(pen_pose(x, y, LIFT_MM))  # pen up over the start
            for x, y in stroke:
                await self.move(pen_pose(x, y, 0.0))
                p = await self.arm.get_end_position()
                worst = max(worst, math.dist((p.x, p.y, p.z), (CX + x, CY + y, PLANE_Z)))
                points += 1
            x, y = stroke[-1]
            await self.move(pen_pose(x, y, LIFT_MM))
        passed = points > 0 and worst <= self.tol_mm
        return {
            "passed": passed,
            "summary": f"{'PASS' if passed else 'FAIL'}: drew {self.source} in {len(strokes)} strokes, {points} points, worst "
                       f"{worst:.2f} mm off the plan (limit {self.tol_mm:g} mm)",
            "metrics": {"source": self.source, "strokes": len(strokes), "points": points, "worst_mm": round(worst, 3)},
        }

    async def picture(self):
        # A photo from the webcam when one is configured, traced into pen strokes; the built-in face otherwise.
        self.source = "built-in face"
        if self.camera is None:
            return face_strokes()
        try:
            images, _ = await self.camera.get_images()
            strokes = photo_strokes(images[0].data, self.max_points)
            if strokes:
                self.source = "webcam photo"
                return strokes
            LOGGER.warning("webcam photo gave no strokes; drawing the built-in face")
        except Exception as error:  # a missing or blocked camera must not sink the run
            LOGGER.warning(f"webcam failed ({error}); drawing the built-in face")
        return face_strokes()

    async def move(self, pose):
        # the simulated arm leaves IK to Viam: the motion service plans every move
        await self.motion.move(component_name=self.arm_name, destination=PoseInFrame(reference_frame="world", pose=pose))

    async def run(self) -> dict:
        """Run the task once, time it, and keep the result for `status`."""
        start = time.monotonic()
        try:
            result = await self.run_task()
        except Exception as e:
            LOGGER.exception("run_task failed")
            result = {"passed": False, "summary": f"run_task raised {type(e).__name__}: {e}", "metrics": {}}
        result.setdefault("metrics", {})["run_time_s"] = round(time.monotonic() - start, 2)
        self.last_result = result
        return result

    async def status(self) -> dict:
        """The result of the last run."""
        return self.last_result or {"passed": None, "summary": "no run yet", "metrics": {}}

    async def do_command(
        self,
        command: Mapping[str, ValueTypes],
        *,
        timeout: Optional[float] = None,
        **kwargs,
    ) -> Mapping[str, ValueTypes]:
        cmd = command.get("command")
        if cmd == "reset":
            return await self.reset()
        if cmd == "run":
            return await self.run()
        if cmd == "status":
            return await self.status()
        raise ValueError(f"Unknown command {cmd!r}. Use reset, run or status.")


# the drawing: a 120 mm face centred CX, CY on a plane PLANE_Z above the floor, in the arm's base frame (mm)
CX, CY, PLANE_Z, LIFT_MM = 300.0, 0.0, 150.0, 25.0


def pen_pose(x, y, lift):
    """Tool straight down (orientation vector -z) over picture point x, y, raised by lift mm."""
    return Pose(x=CX + x, y=CY + y, z=PLANE_Z + lift, o_x=0, o_y=0, o_z=-1, theta=0)


def arc(cx, cy, rx, ry, a0, a1, n):
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def face_strokes():
    """Outline, two eyes, a smile: picture x is the arm's +x (away from it), y is its +y."""
    return [
        arc(0, 0, 60, 48, 0, 2 * math.pi, 16),        # face
        arc(15, -18, 7, 7, 0, 2 * math.pi, 6),        # eye
        arc(15, 18, 7, 7, 0, 2 * math.pi, 6),         # eye
        arc(-12, 0, 22, 24, math.pi * 0.75, math.pi * 1.25, 6),  # smile
    ]


def photo_strokes(data, max_points, half_mm=55.0):
    """Trace a photo's strongest edges into strokes on the drawing plane, at most max_points points."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return []
    h, w = img.shape
    side = min(h, w)
    img = img[(h - side) // 2:(h + side) // 2, (w - side) // 2:(w + side) // 2]
    img = cv2.resize(img, (320, 320))
    img = cv2.GaussianBlur(cv2.equalizeHist(img), (5, 5), 0)
    edges = cv2.Canny(img, 60, 140)
    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    contours = sorted(contours, key=lambda c: -cv2.arcLength(c, False))
    strokes, used = [], 0
    for c in contours:
        if cv2.arcLength(c, False) < 40:
            break
        pts = cv2.approxPolyDP(c, 3.0, False).reshape(-1, 2)
        if len(pts) < 2 or used + len(pts) > max_points:
            continue
        # image right is the arm's -y, image up is the arm's +x
        strokes.append([((160 - v) / 160 * half_mm, (160 - u) / 160 * half_mm) for u, v in pts])
        used += len(pts)
    return strokes
