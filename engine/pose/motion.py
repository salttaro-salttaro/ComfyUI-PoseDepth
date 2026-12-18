"""Landmark-only pose edits in metres. Left/right are the subject's own sides.

apply(points, actions, scene) returns (JSON-compatible points, warnings). Actions
are evaluated in order. Angles are degrees. No camera, pose or source is modified.
"""

from copy import deepcopy

import numpy as np

from .from_points import camera_axes, camera_distance, toward_camera

X, Y, Z = np.eye(3)
HEAD = ("nose", "left_eye", "right_eye", "left_ear", "right_ear")
SIDES = ("left", "right")
MOVES = {
    "arm": "up down side forward raise lower out in hip chest on_knee head wave cross behind",
    "leg": "forward side up down raise lower out in cross straighten",
    "elbow": "bend straighten",
    "knee": "bend straighten",
    "head": "left right up down tilt_left tilt_right camera center",
    "torso": "left right forward back tilt_left tilt_right center",
    "body": "left right sit stand squat",
}
MOVES = {part: frozenset(verbs.split()) for part, verbs in MOVES.items()}


def _unit(v, fallback=Z):
    length = np.linalg.norm(v)
    return v / length if length > 1e-9 else np.asarray(fallback, float)


def _normal(v, axis):
    """Unit component of v perpendicular to a unit axis, even at a pole."""
    r = v - np.dot(v, axis) * axis
    if np.linalg.norm(r) < 1e-8:
        v = np.eye(3)[np.argmin(np.abs(axis))]
        r = v - np.dot(v, axis) * axis
    return _unit(r)


def _rot(axis, degrees):
    x, y, z = a = _unit(axis)
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    skew = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return c * np.eye(3) + (1.0 - c) * np.outer(a, a) + s * skew


def _angle(a, b):
    return np.degrees(np.arccos(np.clip(_unit(a) @ _unit(b), -1.0, 1.0)))


def _align(before, after):
    a, b = _unit(before), _unit(after)
    axis = np.cross(a, b)
    return _rot(
        _normal(X, a) if np.linalg.norm(axis) < 1e-8 else axis,
        np.degrees(np.arctan2(np.linalg.norm(axis), a @ b)),
    )


def _frame(across, up=Z):
    """Columns are anatomical left, back, up. World front is -Y at zero yaw."""
    up = _unit(up)
    left = _normal(across, up)
    return np.column_stack((left, np.cross(up, left), up))


def _sweep(v, toward, degrees, fallback):
    axis = np.cross(v, toward)
    if np.linalg.norm(axis) < 1e-8:
        axis = np.cross(v, fallback)
    return _rot(axis, min(degrees, _angle(v, toward))) @ v


def _distance(samples, start, end):
    axis = end - start
    t = np.clip((samples - start) @ axis / max(1e-12, axis @ axis), 0, 1)
    return np.linalg.norm(samples - start - t[..., None] * axis, axis=-1)


class _Editor:
    def __init__(self, points, scene):
        self.p = {k: np.array(v, dtype=float, copy=True) for k, v in points.items()}
        self.warnings = []
        self.scene = scene
        required = set(HEAD) | {"neck"}
        for side in SIDES:
            for key in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
                required.add(side + "_" + key)
        if required - self.p.keys():
            raise ValueError("缺少必要的人体关节")
        for key, point in self.p.items():
            shape = (21, 3) if key in ("left_hand", "right_hand") else (3,)
            if point.shape != shape or not np.isfinite(point).all():
                raise ValueError("关节坐标无效 " + key)

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def mid(self, name):
        return 0.5 * (self.p["left_" + name] + self.p["right_" + name])

    def frame(self, name="shoulder", upright=True):
        up = Z if upright else self.mid("shoulder") - self.mid("hip")
        return _frame(self.p["left_" + name] - self.p["right_" + name], up)

    def around(self, center, rotation, keys):
        for key in keys:
            self.p[key] = (self.p[key] - center) @ rotation.T + center

    def upper(self, rotation):
        keys = [
            k for k in self.p if k.endswith(("_shoulder", "_elbow", "_wrist", "_hand"))
        ]
        self.around(self.mid("hip"), rotation, [*keys, *HEAD, "neck"])

    def limit(self, value, low, high, label):
        actual = float(np.clip(value, low, high))
        if abs(value - actual) > 1e-5:
            self.warn(f"{label}超过可动范围，已限制到 {abs(actual):.0f}°。")
        return actual

    def head(self, move, amount):
        # The guide's visibility calculation uses this same ear/nose axis.
        left = _unit(self.p["left_eye"] - self.p["right_eye"], X)
        front = _normal(self.p["nose"] - self.mid("ear"), left)
        old = np.column_stack((left, -front, np.cross(front, left)))
        basis = self.frame()

        def angles(direction):
            x, y, z = basis.T @ direction
            return np.degrees(np.arctan2(x, -y)), np.degrees(
                np.arcsin(np.clip(z, -1.0, 1.0))
            )

        yaw, pitch = angles(front)
        roll_matrix = (basis @ _rot(Z, yaw) @ _rot(X, -pitch)).T @ old
        roll = np.degrees(np.arctan2(roll_matrix[0, 2], roll_matrix[0, 0]))
        if move == "camera":
            yaw, pitch = angles(toward_camera(self.scene, self.p["neck"]))
            roll = 0
        elif move == "center":
            yaw = pitch = roll = 0
        elif move in ("left", "right"):
            yaw += (1 if move == "left" else -1) * (amount or 28.0)
        elif move in ("up", "down"):
            pitch += (1 if move == "up" else -1) * (amount or 18.0)
        else:
            roll += (1 if move == "tilt_left" else -1) * (amount or 14.0)
        yaw = self.limit(yaw, -82, 82, "转头角度")
        pitch = self.limit(pitch, -58, 50, "抬头或低头角度")
        roll = self.limit(roll, -38, 38, "歪头角度")
        target = basis @ _rot(Z, yaw) @ _rot(X, -pitch) @ _rot(Y, roll)
        self.around(self.p["neck"], target @ old.T, HEAD)

    def torso(self, move, amount):
        base = self.frame("hip")
        current = self.frame(upright=False)
        left, back, _ = self.frame().T
        up = current[:, 2]
        if move == "center":
            rotation = base @ current.T
        elif move in ("left", "right"):
            initial = np.degrees(np.arctan2(base[:, 1] @ left, base[:, 0] @ left))
            delta = (1 if move == "left" else -1) * (amount or 25.0)
            rotation = _rot(
                Z, self.limit(initial + delta, -65, 65, "转体角度") - initial
            )
        elif move in ("forward", "back"):
            initial = np.degrees(np.arctan2(-back @ up, up[2]))
            delta = (1 if move == "forward" else -1) * (amount or 15.0)
            rotation = _rot(
                left, self.limit(initial + delta, -35, 75, "躯干俯仰角度") - initial
            )
        else:
            initial = np.degrees(np.arctan2(left @ up, up[2]))
            delta = (1 if move == "tilt_left" else -1) * (amount or 15.0)
            rotation = _rot(
                back, self.limit(initial + delta, -40, 40, "侧倾角度") - initial
            )
        self.upper(rotation)

    def body(self, move, amount):
        if move in ("left", "right"):
            self.around(
                self.mid("hip"),
                _rot(Z, (1 if move == "left" else -1) * (amount or 30)),
                self.p,
            )
            return
        # Presets keep the hip midpoint in plan and place both feet back on the floor.
        pose = {
            "stand": (0.0, 5.0, 4.0),
            "sit": (9.0, 90.0, 4.0),
            "squat": (32.0, 94.0, 35.0),
        }
        lean, thigh, shin = pose[move]
        frame = self.frame("hip")
        left, back, _ = frame.T
        floor = min(
            self.p[s + "_toe"][2]
            if s + "_toe" in self.p
            else self.p[s + "_ankle"][2] - 0.10
            for s in SIDES
        )
        if move == "stand" and floor > 0.2:
            floor = 0.04
        upper = _rot(left, lean) @ frame
        self.upper(upper @ self.frame(upright=False).T)
        for side in SIDES:
            leg = _Chain(self, side, False)
            out = left * leg.sign
            u = _unit(
                _rot(left, -thigh) @ -Z + (0.13 if move == "squat" else 0.06) * out
            )
            v = _unit(_rot(left, shin) @ -Z + 0.035 * out)
            leg.set(
                leg.a + u * leg.l1,
                leg.a + u * leg.l1 + v * leg.l2,
                _unit(-back + 0.10 * out - 0.62 * Z),
            )
        feet = [
            self.p[s + "_toe"][2]
            if s + "_toe" in self.p
            else self.p[s + "_ankle"][2] - 0.10
            for s in SIDES
        ]
        for key in self.p:
            self.p[key] += (floor - min(feet)) * Z

    def run(self, action):
        if not isinstance(action, dict):
            raise ValueError("动作格式无效")
        part, move = action.get("part"), action.get("move")
        side = action.get("side", "both")
        if (
            not isinstance(part, str)
            or not isinstance(move, str)
            or part not in MOVES
            or move not in MOVES[part]
        ):
            raise ValueError(f"不支持的动作 {part}/{move}")
        if side not in (*SIDES, "both"):
            raise ValueError("左右方向无效")
        try:
            amount = float(action.get("amount", 0))
        except (TypeError, ValueError):
            raise ValueError("动作角度需要是非负数") from None
        if not np.isfinite(amount) or amount < 0:
            raise ValueError("动作角度需要是非负数")
        if part in ("head", "torso", "body"):
            getattr(self, part)(move, amount)
            return
        if part == "leg" and move == "cross" and side == "both":
            side = "left"
            self.warn("翘腿需要一侧支撑，已将左腿搭在右腿上。")
        for selected in SIDES if side == "both" else (side,):
            chain = _Chain(self, selected, part in ("arm", "elbow"))
            if part in ("elbow", "knee") or move == "straighten":
                chain.hinge(move, amount)
            elif part == "arm":
                chain.arm(move, amount)
            else:
                chain.leg(move, amount)


class _Chain:
    """Two rigid shafts and a distal hand or toe attached to the end joint."""

    def __init__(self, edit, side, arm):
        self.edit, self.p, self.is_arm = edit, edit.p, arm
        self.side, self.other = (side + "_", "right_" if side == "left" else "left_")
        self.sign = 1 if side == "left" else -1
        self.label = ("左" if side == "left" else "右") + ("臂" if arm else "腿")
        names = (
            ("shoulder", "elbow", "wrist", "hand")
            if arm
            else ("hip", "knee", "ankle", "toe")
        )
        self.root, self.joint, self.end, self.tip = [self.side + k for k in names]
        self.a, self.b, self.c = [self.p[k] for k in (self.root, self.joint, self.end)]
        self.l1, self.l2 = (
            np.linalg.norm(self.b - self.a),
            np.linalg.norm(self.c - self.b),
        )
        if min(self.l1, self.l2) < 1e-6:
            raise ValueError(self.label + "缺少有效的骨段长度")
        left, back, _ = edit.frame("shoulder" if arm else "hip").T
        self.out, self.front = self.sign * left, -back
        self.bend = _angle(self.b - self.a, self.c - self.b)

    def set(self, b, c, tip_direction=None):
        if self.tip in self.p:
            offset = self.p[self.tip] - self.c
            if tip_direction is None:
                rotation = _align(self.c - self.b, c - b)
            else:
                old = offset[[5, 9, 13, 17]].mean(axis=0) if self.is_arm else offset
                rotation = _align(old, tip_direction)
            self.p[self.tip] = c + offset @ rotation.T
        self.p[self.joint], self.p[self.end] = b, c

    def hinge(self, move, amount):
        # Keep the root and proximal shaft fixed. Very straight limbs have an
        # unstable hinge plane, so choose anatomical flexion instead of noise.
        old = self.c - self.b
        shaft = _unit(self.b - self.a)
        if move == "bend":
            angle = self.bend + (amount or 42.0)
        else:
            angle = max(0.0, self.bend - amount) if amount else 3.0
        angle = np.radians(
            self.edit.limit(angle, 0, 148 if self.is_arm else 143, self.label)
        )
        pole = (
            (self.front + 0.65 * Z - 0.15 * self.out)
            if self.is_arm
            else -self.front - 0.45 * Z
        )
        normal = _normal(old if self.bend > 12 else pole, shaft)
        direction = np.cos(angle) * shaft + np.sin(angle) * normal
        self.set(self.b, self.b + self.l2 * direction)

    def _clear(self, center, radius, axis, pole, goal):
        """Choose a swivel around the reach axis with lower capsule overlap."""
        perpendicular = _normal(pole, axis)
        angles = np.deg2rad(np.arange(-165, 181, 15))[:, None]
        joints = center + radius * (
            np.cos(angles) * perpendicular
            + np.sin(angles) * np.cross(axis, perpendicular)
        )
        t = np.linspace(0.25, 1.0, 6)[None, :, None]
        upper = self.a + t * (joints[:, None] - self.a)
        lower = goal + t * (joints[:, None] - goal)
        samples = np.concatenate((upper, lower), axis=1)
        score = 0.00048 * (1.0 - np.cos(angles[:, 0]))
        barriers = []
        if self.is_arm:
            barriers.extend(
                [
                    (self.edit.mid("hip"), self.edit.mid("shoulder"), 0.153),
                    (self.edit.mid("ear"), self.edit.mid("ear"), 0.122),
                ]
            )
            for side in (self.side, self.other):
                barriers.append((self.p[side + "hip"], self.p[side + "knee"], 0.099))
            barriers.append(
                (self.p[self.other + "elbow"], self.p[self.other + "wrist"], 0.06)
            )
        else:
            barriers.extend(
                [
                    (self.p[self.other + "hip"], self.p[self.other + "knee"], 0.124),
                    (self.p[self.other + "knee"], self.p[self.other + "ankle"], 0.096),
                ]
            )
        for start, end, clearance in barriers:
            separation = np.min(_distance(samples, start, end), axis=1)
            score += np.maximum(0.0, clearance - separation) ** 2
        return joints[score.argmin()]

    def reach(self, target, pole, tip_direction=None):
        # Law of cosines. A maximum bend prevents an inverted elbow or knee.
        length = np.linalg.norm(target - self.a)
        low = np.sqrt(
            self.l1**2
            + self.l2**2
            + 2 * self.l1 * self.l2 * np.cos(np.radians(148 if self.is_arm else 143))
        )
        radius = np.clip(length, low, self.l1 + self.l2)
        if abs(length - radius) > 0.005:
            self.edit.warn(
                f"{self.label}够不到指定位置，已移至可达边界，仍相差约 {abs(length - radius) * 100:.0f} 厘米。"
            )
        axis = _unit(target - self.a, _unit(self.c - self.a))
        goal = self.a + radius * axis
        along = (radius**2 + self.l1**2 - self.l2**2) / (2 * radius)
        height = np.sqrt(max(0.0, self.l1**2 - along**2))
        joint = self._clear(self.a + along * axis, height, axis, pole, goal)
        self.set(joint, goal, tip_direction)

    def extend(self, direction, pole, bend, tip_direction=None):
        radius = np.sqrt(
            self.l1**2 + self.l2**2 + 2 * self.l1 * self.l2 * np.cos(np.radians(bend))
        )
        self.reach(self.a + radius * _unit(direction), pole, tip_direction)

    def relative(self, move, amount):
        out, fwd = self.out, self.front
        offset = self.c - self.a
        toward = {"raise": Z, "lower": -Z, "out": out, "in": -out}[move]
        angle = amount or (22 if move in ("raise", "lower") else 13)
        if move == "in":
            # Stop at the midline when bringing two limbs together.
            origin = self.edit.mid("shoulder" if self.is_arm else "hip")
            margin = 0.045 if self.is_arm else 0.055
            allowed = np.degrees(
                np.arcsin(
                    np.clip(
                        (self.out @ (self.a - origin) - margin)
                        / max(1e-8, np.linalg.norm(offset)),
                        -1.0,
                        1.0,
                    )
                )
            )
            angle = min(angle, max(0.0, _angle(offset, toward) - 90.0 + allowed))
        new = _sweep(offset, toward, angle, fwd)
        if self.is_arm:
            pole = self.b - self.a
            if move == "in":
                new += fwd * max(0.0, 0.18 - new @ fwd)
                new *= np.linalg.norm(offset) / np.linalg.norm(new)
                pole = out - 0.45 * fwd
            self.reach(self.a + new, pole)
        else:
            self.set(self.a + _align(offset, new) @ (self.b - self.a), self.a + new)

    def arm(self, move, amount):
        o, f = self.out, self.front
        if move in ("raise", "lower", "in", "out"):
            self.relative(move, amount)
        elif move in ("up", "down", "side", "forward"):
            if move == "up":
                direction, pole = Z + 0.16 * o + 0.07 * f, o - 0.30 * f
            elif move == "down":
                direction, pole = -Z + 0.16 * o + 0.08 * f, o - 0.75 * f
            else:
                angle = np.radians(self.edit.limit(amount or 90.0, 0, 175, self.label))
                heading = o if move == "side" else f + 0.04 * o
                direction, pole = (
                    np.sin(angle) * heading - np.cos(angle) * Z,
                    -Z + 0.35 * o - 0.24 * f,
                )
            self.extend(direction, pole, 14 if move == "down" else 8, direction)
        elif move == "wave":
            self.reach(
                self.a + 0.89 * self.l1 * o + 0.12 * f + 0.45 * self.l2 * Z,
                o - Z,
                Z + 0.11 * o,
            )
        elif move == "on_knee":
            knee = self.p[self.side + "knee"]
            self.reach(
                knee + 0.080 * Z - 0.075 * f + 0.012 * o,
                o - 0.45 * f - 0.42 * Z,
                f - 0.27 * Z,
            )
        elif move == "hip":
            self.reach(
                self.p[self.side + "hip"] + 0.124 * Z + 0.091 * o + 0.025 * f,
                o - 0.44 * f,
                -Z - 0.28 * o,
            )
        elif move == "head":
            self.reach(
                self.p[self.side + "ear"] + 0.066 * o + 0.035 * f - 0.016 * Z,
                o + 0.35 * f - 0.12 * Z,
                Z - 0.48 * o,
            )
        elif move == "behind":
            self.reach(
                self.edit.mid("hip") + 0.155 * Z + 0.052 * o - 0.168 * f,
                o - 0.65 * f,
                -o + 0.30 * Z,
            )
        elif move in ("chest", "cross"):
            hip, neck = self.edit.mid("hip"), self.edit.mid("shoulder")
            front = -self.edit.frame(upright=False)[:, 1]
            crossed = move == "cross"
            target = hip + (0.66 if crossed else 0.72) * (neck - hip)
            if crossed:
                # Leave a forearm's thickness between the two crossing shafts.
                target += (0.240 if self.sign > 0 else 0.161) * front - 0.093 * o
                target += self.sign * 0.053 * _unit(neck - hip)
            else:
                target += 0.167 * front + 0.080 * o
            pole = 0.65 * o - Z + (1.0 if crossed and self.sign > 0 else 0.25) * f
            self.reach(target, pole, -o + 0.35 * Z if crossed else -o + 0.83 * Z)

    def leg(self, move, amount):
        o, f = self.out, self.front
        if move in ("raise", "lower", "out", "in"):
            self.relative(move, amount)
        elif move in ("forward", "side", "down"):
            if move == "down":
                direction = -Z + 0.065 * o
            else:
                lateral = move == "side"
                angle = np.radians(
                    self.edit.limit(
                        amount or (55 if lateral else 90),
                        0,
                        95 if lateral else 125,
                        self.label,
                    )
                )
                direction = np.sin(angle) * (o if lateral else f) - np.cos(angle) * Z
            self.extend(direction, f + 0.25 * Z, 8)
        elif move == "up":
            angle = np.radians(self.edit.limit(amount or 85.0, 0.0, 120.0, self.label))
            knee = self.a + self.l1 * _unit(
                np.sin(angle) * f - np.cos(angle) * Z + 0.064 * o
            )
            self.set(knee, knee + self.l2 * _unit(-Z - 0.18 * f))
        elif move == "cross":
            knee = self.p[self.other + "knee"]
            if self.edit.mid("knee")[2] > self.edit.mid("hip")[2] - 0.22:
                self.reach(
                    knee + 0.094 * Z - 0.025 * o + 0.016 * f, o + 0.48 * Z + 0.68 * f
                )
            else:
                self.reach(
                    self.p[self.other + "ankle"] - 0.030 * o + 0.153 * f + 0.056 * Z,
                    f + 0.16 * o,
                )


def _swing(scene, pivot, point, target, depth, limit):
    """Rotate a rigid segment onto the cursor ray, keeping its current side."""
    old, new = point - pivot, target - pivot
    if not depth:
        ray = toward_camera(scene, target)
        normal = new - (new @ ray) * ray
        # The closest point on the ray is also the fallback outside the reach disk.
        height = np.sqrt(max(0.0, old @ old - normal @ normal))
        sign = 1 if old @ toward_camera(scene, point) >= 0 else -1
        new = normal + sign * height * ray
    if np.linalg.norm(new) < 1e-8 or np.linalg.norm(old) < 1e-8:
        return np.eye(3)
    return _align(old, _sweep(old, new, limit, _normal(X, _unit(old))))


def drag_joint(points, scene, joint, dx, dy, depth=False):
    """Displacements are fractions of the height of the camera frame."""
    edit = _Editor(points, scene)
    p = edit.p
    point = p[joint]
    right, up, eye = camera_axes(scene)
    height = scene["span"]
    if scene["fov"]:
        height *= 1 - ((point - Z * scene["aim"]) @ eye) / camera_distance(scene)
    target = point + height * (-dy * eye if depth else dx * right - dy * up)

    if joint in ("neck", "nose"):
        if joint == "neck":
            edit.upper(_swing(scene, edit.mid("hip"), point, target, depth, 75))
        else:
            edit.around(
                p["neck"], _swing(scene, p["neck"], point, target, depth, 65), HEAD
            )
    else:
        side, part = joint.split("_")
        arm = part in ("shoulder", "elbow", "wrist")
        chain = _Chain(edit, side, arm)
        if joint == chain.end:
            # Carry the old bend plane with the limb. Straight limbs need a
            # stable anatomical pole until there is enough bend to measure.
            if chain.bend < 12:
                pole = chain.out - 0.4 * chain.front - Z if arm else chain.front
            else:
                swing = _align(chain.c - chain.a, target - chain.a)
                pole = swing @ (chain.b - chain.a)
            chain.reach(target, pole)
        elif joint == chain.joint:
            rotation = _swing(scene, chain.a, point, target, depth, 170)
            edit.around(chain.a, rotation, [chain.joint, chain.end, chain.tip])
        elif joint == chain.root:
            # Tilt the shoulder girdle or pelvis without stretching its width.
            center = edit.mid(part)
            rotation = _swing(scene, center, point, target, depth, 35)
            ends = (
                ("_shoulder", "_elbow", "_wrist", "_hand")
                if arm
                else ("_hip", "_knee", "_ankle", "_toe")
            )
            keys = [k for k in p if k.endswith(ends)]
            if arm:
                keys.extend((*HEAD, "neck"))
            edit.around(center, rotation, keys)
        else:
            rotation = _swing(scene, chain.c, point, target, depth, 65)
            edit.around(chain.c, rotation, [chain.tip])
    return p, edit.warnings


def apply(points, actions, scene):
    """Edit the skeleton in action order. Unreachable goals return Chinese warnings."""
    edit = _Editor(deepcopy(points), scene)
    for action in actions:
        edit.run(action)
    if any(not np.isfinite(point).all() for point in edit.p.values()):
        raise ValueError("无法计算有效的姿态坐标")
    return {key: value.tolist() for key, value in edit.p.items()}, edit.warnings
