"""A continuous subdivision mannequin from world-space landmarks in metres.

Z is up, front is -Y. Limb rings share edges with the trunk, so touching
hands and knees retain their own surfaces in folded poses.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

if __package__:
    from .passes import export_mesh
    from .glove import hand
else:
    from passes import export_mesh
    from glove import hand

X, Y, Z = np.eye(3)


def _length(v):
    return float(np.linalg.norm(v))


def _unit(v, fallback=Z):
    length = _length(v)
    return v / length if length > 1e-8 else np.asarray(fallback, float)


def _frame(z, hint=X):
    """An orthonormal frame, using hint for the transverse axis."""
    z = _unit(z)
    y = np.cross(z, hint)
    if _length(y) < 1e-6:
        y = np.cross(z, np.eye(3)[np.argmin(np.abs(z))])
    y = _unit(y)
    return np.array([np.cross(y, z), y, z])


def _subdivide(v, f):
    """One Catmull-Clark pass over an oriented, closed quad cage."""
    a, b = f.ravel(), np.roll(f, -1, axis=1).ravel()
    key = np.minimum(a, b) * len(v) + np.maximum(a, b)
    codes, edges = np.unique(key, return_inverse=True)
    if (np.bincount(edges) != 2).any() or np.bincount(edges, a - b).any():
        raise ValueError("白模表面连接错误")
    centers = v[f].mean(axis=1)
    mid = (v[codes // len(v)] + v[codes % len(v)]) * 0.5
    edge_xyz = mid * 0.5
    around = centers.repeat(4, axis=0)
    np.add.at(edge_xyz, edges, around * 0.25)
    valence = np.bincount(a)[:, None]
    delta = np.zeros_like(v)
    np.add.at(delta, a, around + 2 * mid[edges] - 3 * v[a])
    pts = v + delta / valence**2
    e = edges.reshape(f.shape) + len(v)
    c = np.arange(len(f))[:, None] + len(v) + len(mid)
    quads = np.stack((f, e, np.broadcast_to(c, f.shape), np.roll(e, 1, axis=1)), -1)
    return np.vstack((pts, edge_xyz, centers)), quads.reshape(-1, 4)


class _Cage:
    def __init__(self, scale):
        self.s = scale
        self.v = []
        self.f = []

    def add(self, xyz):
        start = len(self.v)
        self.v.extend(xyz)
        return np.arange(start, len(self.v))

    def quad(self, a, b, c, d):
        self.f.append((a, b, c, d))

    def bridge(self, a, b):
        if len(a) != len(b):
            raise ValueError("白模轮廓点数不一致")
        self.f.extend(zip(a, np.roll(a, -1), np.roll(b, -1), b))

    def align(self, prev, nxt):
        # Discrete parallel transport. Prevent a sudden twist at a limb root.
        first = np.array([self.v[i] for i in prev])
        last = np.array([self.v[i] for i in nxt])
        offsets = (np.arange(len(nxt))[:, None] + np.arange(len(nxt))) % len(nxt)
        dist = np.square(last[offsets] - first).sum((1, 2))
        return np.asarray(nxt)[offsets[dist.argmin()]]

    def cap(self, ring, xyz):
        (center,) = self.add([xyz])
        for i in range(0, len(ring), 2):
            self.quad(ring[i], ring[i + 1], ring[(i + 2) % len(ring)], center)

    def ring(self, center, basis, rx, ry, n=16, prev=None):
        t = np.arange(n)[:, None] * (2 * np.pi / n)
        loop = self.add(center + rx * np.cos(t) * basis[0] + ry * np.sin(t) * basis[1])
        if prev is not None:
            self.bridge(prev, self.align(prev, loop))
        return loop

    def surface(self, subdivisions):
        used, indices = np.unique(
            np.array(self.f, dtype=np.int64).ravel(), return_inverse=True
        )
        verts = np.asarray(self.v, float)[used]
        quads = indices.reshape(-1, 4)
        # Redistribute control points at tight bends before subdivision.
        a = quads.ravel()
        b = np.roll(quads, -1, axis=1).ravel()
        mean = np.zeros_like(verts)
        np.add.at(mean, a, verts[b])
        offset = mean / np.bincount(a)[:, None] - verts
        verts += offset * np.minimum(
            0.48,
            0.005
            * self.s
            / np.maximum(1e-9, np.linalg.norm(offset, axis=1, keepdims=True)),
        )
        for _ in range(subdivisions):
            verts, quads = _subdivide(verts, quads)
        tris = np.vstack((quads[:, [0, 1, 2]], quads[:, [2, 3, 0]]))
        return verts.astype("<f4"), tris.astype("<i4")


def _limb(body, root, origin, hinge, end, hint, arm):
    """Sweep a tapered sleeve. Extend the outside of a bend in an arc,
    compress the inside into the angle bisector at the elbow or knee."""
    s = body.s
    a, b = hinge - origin, end - hinge
    u, v = _unit(a, -Z), _unit(b, -Z)
    x, y, _ = _frame(u, hint)
    normal = _unit(np.cross(u, v), x)
    inward = np.cross(normal, u)
    angle = np.arccos(np.clip(u @ v, -1.0, 1.0))
    radius = (0.034 if arm else 0.050) * s
    miter = min(np.tan(angle * 0.5), 2.35)
    clearance = min(0.36 * min(_length(a), _length(b)), radius * max(1.25, miter + 0.6))
    segments = (
        [(0.28, 0.049, 0.050), (0.43, 0.046, 0.047), (0.62, 0.041, 0.043)]
        if arm
        else [
            (0.13, 0.078, 0.088),
            (0.29, 0.080, 0.085),
            (0.47, 0.074, 0.076),
            (0.62, 0.063, 0.066),
        ]
    )
    loop = root
    for t, rx, ry in segments:
        if _length(a) * (1 - t) < clearance + 0.014 * s:
            continue
        loop = body.ring(origin + t * a, (x, y), s * rx, s * ry, prev=loop)
    t = np.arange(16)[:, None] * (2 * np.pi / 16)
    cross = np.cos(t) * x + np.sin(t) * y
    side = cross @ normal[:, None]
    bend = cross @ inward[:, None]
    loops = [hinge - clearance * u + radius * 1.045 * cross]
    # The inside of an acute bend needs less material than the outside.
    dist = np.clip(bend * radius * miter, 0.0, 0.85 * clearance)
    for phase in (0.0, 0.5, 1.0):
        phi = angle * phase
        radial = inward * np.cos(phi) - u * np.sin(phi)
        tangent = u * np.cos(phi) + inward * np.sin(phi)
        offset = radius * bend * radial
        if phase == 0.5:
            offset = np.where(
                bend > 0,
                0.5
                * (
                    radius
                    * bend
                    * (inward - u * np.sin(angle) + inward * np.cos(angle))
                    + dist * (v - u)
                ),
                offset,
            )
        else:
            ease = np.interp(angle, [0.0, 1.0, 2.4], [0.47, 0.32, 0.13])
            offset += (2 * phase - 1) * (dist + ease * (clearance - dist)) * tangent
        loops.append(hinge + radius * side * normal + offset)
    x2 = normal * (normal @ x) + (inward * np.cos(angle) - u * np.sin(angle)) * (
        inward @ x
    )
    x2, y2, _ = _frame(v, x2)
    loops.append(
        hinge
        + clearance * v
        + radius * (1.05 if arm else 1.02) * (np.cos(t) * x2 + np.sin(t) * y2)
    )
    for xyz in loops:
        ring = body.add(xyz)
        body.bridge(loop, body.align(loop, ring))
        loop = ring
    segments = (
        [
            (0.31, 0.039, 0.037),
            (0.52, 0.033, 0.032),
            (0.78, 0.025, 0.023),
            (0.95, 0.023, 0.019),
        ]
        if arm
        else [
            (0.26, 0.055, 0.058),
            (0.43, 0.050, 0.054),
            (0.63, 0.038, 0.039),
            (0.81, 0.029, 0.030),
            (0.92, 0.027, 0.026),
        ]
    )
    for t, rx, ry in segments:
        if t * _length(b) < clearance + 0.005 * s:
            continue
        loop = body.ring(hinge + t * b, (x2, y2), rx * s, ry * s, prev=loop)
    return loop


def _foot(body, loop, knee, ankle, toe, pelvis, sign):
    x, y, _ = pelvis
    s = body.s
    forward = _unit(-y + 0.10 * sign * x)
    if toe is not None and _length(toe - ankle) > 0.07 * s:
        ray = _unit(toe - ankle)
        _, up, _ = _frame(ray, x)
        forward = _unit(ray + 0.295 * up)
    lateral, up, _ = _frame(forward, x)
    down = _unit(ankle - knee, -Z)
    # Continue through the heel and arch into a simple, rounded toe box.
    loop = body.ring(
        ankle - 0.006 * s * forward,
        _frame(down + 0.45 * forward, lateral),
        0.033 * s,
        0.041 * s,
        prev=loop,
    )
    loop = body.ring(
        ankle - s * (0.002 * forward + 0.038 * up),
        _frame(0.63 * down + forward, lateral),
        0.039 * s,
        0.057 * s,
        prev=loop,
    )
    for d, halfwidth, bottom, top in (
        (0.049, 0.042, -0.082, 0.007),
        (0.083, 0.043, -0.075, -0.009),
        (0.135, 0.051, -0.077, -0.023),
        (0.176, 0.043, -0.073, -0.028),
        (0.192, 0.022, -0.065, -0.037),
    ):
        center = ankle + s * (d * forward + 0.5 * (bottom + top) * up)
        loop = body.ring(
            center, (lateral, up), s * halfwidth, s * (top - bottom) * 0.5, prev=loop
        )
    body.cap(loop, ankle + s * (0.2 * forward - 0.051 * up))


def _head(body, loop, points, shoulder, basis):
    x, y, z = basis
    s = body.s
    neck = points.get("neck", shoulder)
    left, right = points.get("left_ear"), points.get("right_ear")
    le, re = points.get("left_eye"), points.get("right_eye")
    ears = left is not None and right is not None
    eyes = le is not None and re is not None
    if ears and _length(left - right) > 0.04 * s:
        x = _unit(left - right)
    elif eyes and _length(le - re) > 0.018 * s:
        x = _unit(le - re)
    if ears:
        center = (left + right) * 0.5
    elif eyes:
        center = (le + re) * 0.5 + s * (0.075 * y - 0.012 * z)
    elif "nose" in points:
        center = points["nose"] + s * (0.093 * y + 0.016 * z)
    else:
        center = neck + s * (0.18 * z - 0.018 * y)
    if not 0.06 * s < _length(center - shoulder) < 0.34 * s:
        center = shoulder + s * (0.18 * z - 0.018 * y)
    up = _unit(center - shoulder + s * (0.055 * z + 0.017 * y))
    hx, hy, hz = _frame(up, x)
    if ears and "nose" in points:
        front = points["nose"] - center + 0.016 * s * hz
        front -= hx * np.dot(hx, front)
        if _length(front) > 0.045 * s and np.dot(front, hy) < 0:
            hx, hy, hz = _frame(_unit(hz + 2 * np.cross(_unit(front), hx)), hx)
    axis = center - shoulder
    loop = body.ring(
        shoulder + 0.34 * axis, _frame(axis, basis[0]), 0.045 * s, 0.046 * s, 24, loop
    )
    loop = body.ring(
        shoulder + 0.53 * axis,
        _frame(axis, hx + basis[0]),
        0.041 * s,
        0.044 * s,
        24,
        loop,
    )
    # The back of the skull rises from the neck. The jaw projects forward.
    profile = [
        (-0.080, 0.044, 0.051, -0.011),
        (-0.087, 0.048, 0.064, -0.024),
        (-0.067, 0.061, 0.073, -0.017),
        (-0.043, 0.070, 0.084, -0.008),
        (-0.022, 0.075, 0.090, -0.004),
        (-0.008, 0.076, 0.091, 0),
        (0.018, 0.078, 0.093, 0.001),
        (0.049, 0.079, 0.091, 0.002),
        (0.082, 0.069, 0.078, 0.005),
        (0.108, 0.047, 0.052, 0.008),
        (0.121, 0.022, 0.026, 0.009),
    ]
    t = np.arange(24)[:, None] * (2 * np.pi / 24)
    for h, rx, ry, off in profile:
        # Minimal nose ridge gives a readable facing direction in profile.
        nose = np.interp(h, [-0.043, -0.022, -0.008, 0.018], [0.0, 0.025, 0.018, 0.0])
        bump = nose * np.maximum(-np.sin(t), 0.0) ** 65
        lift = np.interp(h, [-0.080, -0.043], [0.032, 0.0]) * np.sin(t)
        xyz = center + s * (
            rx * np.cos(t) * hx + (ry * np.sin(t) + off - bump) * hy + (h + lift) * hz
        )
        ring = body.add(xyz)
        body.bridge(loop, body.align(loop, ring))
        loop = ring
    body.cap(loop, center + s * (0.124 * hz + 0.009 * hy))


def _build(p, subdivisions=2):
    def mid(key):
        return (p["left_" + key] + p["right_" + key]) * 0.5

    def across(key):
        return p["left_" + key] - p["right_" + key]

    hip, shoulder = mid("hip"), mid("shoulder")
    spine = shoulder - hip
    lengths = [_length(spine) / 0.52]
    for side in ("left_", "right_"):
        for a, b, ref in (
            ("shoulder", "elbow", 0.30),
            ("elbow", "wrist", 0.255),
            ("hip", "knee", 0.43),
            ("knee", "ankle", 0.42),
        ):
            lengths.append(_length(p[side + a] - p[side + b]) / ref)
    s = float(np.clip(np.median(lengths), 0.68, 1.4))
    body = _Cage(s)
    torso = _frame(spine, across("shoulder"))
    # Tilt the pelvis part way towards the thighs in a seated pose.
    lateral = _unit(across("hip"), torso[0])
    thighs = _unit(mid("knee") - hip, -Z)
    up = torso[2] - 0.84 * thighs
    pelvis = _frame(up - (up @ lateral) * lateral, lateral)
    # A 24-point section gives two half-loops for the leg openings.
    # The final five rings also bound two 4 x 4 openings at the shoulders.
    t = np.arange(24)[:, None] * (2 * np.pi / 24)
    hip_w = np.clip((across("hip") @ pelvis[0]) / (s * 0.19), 0.88, 1.28)
    chest_w = np.clip((across("shoulder") @ torso[0]) / (s * 0.355), 0.84, 1.25)
    profile = [
        (-0.032, 0.158, 0.112, 0.010),
        (0.063, 0.160, 0.114, 0.012),
        (0.161, 0.143, 0.100, 0.006),
        (0.29, 0.114, 0.084, 0),
        (0.41, 0.114, 0.085, -0.002),
        (0.55, 0.138, 0.100, -0.006),
        (0.686, 0.158, 0.112, -0.009),
        (0.765, 0.165, 0.111, -0.009),
        (0.843, 0.169, 0.107, -0.006),
        (0.936, 0.172, 0.090, 0),
        (0.997, 0.155, 0.073, 0),
        (1.048, 0.115, 0.058, 0),
    ]
    rings = []
    for h, rx, ry, off in profile:
        mix = np.clip((h - 0.05) / 0.64, 0, 1)
        rise = np.clip((h + 0.032) / 0.20, 0.0, 1.0)
        frame = _frame(
            (1 - rise) * pelvis[2] + rise * torso[2],
            (1 - mix) * pelvis[0] + mix * torso[0],
        )
        x, y, z = frame
        slope = (1 - mix) * (across("hip") @ z) + mix * (across("shoulder") @ z)
        width = (
            rx
            * s
            * (
                1
                + (hip_w - 1) * max(0, 1 - h / 0.38)
                + (chest_w - 1) * max(0, (h - 0.36) / 0.68)
            )
        )
        tilt = np.clip(slope / 2, -0.09 * s, 0.09 * s) * abs(2 * mix - 1)
        center = hip + h * _length(spine) * z + s * off * y
        ring = body.add(
            center + np.cos(t) * (width * x + tilt * z) + ry * s * np.sin(t) * y
        )
        if rings:
            for i in range(24):
                if len(rings) >= len(profile) - 4 and (i + 2) % 12 < 4:
                    continue
                j = (i + 1) % 24
                body.quad(rings[-1][i], rings[-1][j], ring[j], ring[i])
        rings.append(ring)
    loop = body.ring(
        shoulder + 0.078 * spine, torso, 0.065 * s, 0.050 * s, 24, rings[-1]
    )
    _head(body, loop, p, shoulder, torso)
    # Midline is shared by both leg loops and curves under the pelvis.
    crotch = body.add(
        [
            hip + s * (d * pelvis[1] - h * pelvis[2])
            for d, h in ((-0.035, 0.068), (0.01, 0.088), (0.054, 0.068))
        ]
    )
    for name, sign, k in (("left_", 1, 0), ("right_", -1, 12)):
        shoulder_pt, elbow, wrist, hip_pt, knee, ankle = (
            p[name + part]
            for part in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
        )
        # Orient the edges along the hole boundary (as seen from the limb).
        root = np.r_[
            rings[-5][(k + np.arange(-2, 3)) % 24],
            [r[(k + 2) % 24] for r in rings[-4:-1]],
            rings[-1][(k + np.arange(2, -3, -1)) % 24],
            [r[(k - 2) % 24] for r in rings[-4:-1][::-1]],
        ]
        out = sign * torso[0]
        arm = _unit(elbow - shoulder_pt, -Z)
        cap = _frame(out + 0.95 * arm, sign * torso[1])
        center = shoulder_pt + s * (0.012 * out + 0.027 * arm - 0.008 * torso[2])
        loop = body.ring(center, cap, 0.061 * s, 0.064 * s, prev=root)
        loop = _limb(body, loop, shoulder_pt, elbow, wrist, sign * torso[1], True)
        hand(body, loop, wrist, elbow, p.get(name + "hand"), torso, sign)
        leg = np.r_[rings[0][(k + np.arange(6, -7, -1)) % 24], crotch[::sign]]
        loop = _limb(body, leg, hip_pt, knee, ankle, sign * pelvis[0], False)
        _foot(body, loop, knee, ankle, p.get(name + "toe"), pelvis, sign)
    return body.surface(subdivisions)


def preview_mesh(points):
    """A lighter mesh.bin followed by joint positions, never written to disk."""
    verts, faces = _build(points, subdivisions=1)
    header = np.asarray([len(verts), faces.size], dtype="<u4").tobytes()
    joints = {k: v.tolist() for k, v in points.items() if v.shape == (3,)}
    return b"".join(
        (header, verts.tobytes(), faces.tobytes(), json.dumps(joints).encode())
    )


def write_mesh(points, folder):
    """Write mesh.npz, browser geometry and the supplied individual landmarks."""
    p = {
        name: np.asarray(value, dtype=float)
        for name, value in points.items()
        if value is not None
    }
    p = {
        key: value
        for key, value in p.items()
        if np.isfinite(value).all()
        and (value.shape == (3,) or key in ("left_hand", "right_hand"))
    }
    verts, faces = _build(p)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as work:
        work = Path(work)
        np.savez(work / "mesh.npz", verts=verts, faces=faces)
        export_mesh(work / "mesh.npz", work)
        marks = {
            k: v.tolist() for k, v in p.items() if k not in ("left_hand", "right_hand")
        }
        (work / "joints.json").write_text(
            json.dumps(marks, indent=2) + "\n", encoding="utf-8"
        )
        for name in ("mesh.npz", "joints.json", "mesh.bin"):
            (work / name).replace(folder / name)
