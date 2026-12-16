"""Continuous, all-quad hands for a 16-vertex forearm cuff."""

import numpy as np


def _unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


def _across(axis, hint):
    x = hint - np.dot(hint, axis) * axis
    if np.linalg.norm(x) < 1e-7:
        x = np.cross(axis, np.eye(3)[np.argmin(abs(axis))])
    return _unit(x)


def _relaxed(wrist, forearm, basis, sign, scale):
    """Neutral OpenPose hand in millimetres, thumb toward the front."""
    x = _across(forearm, -basis[1])
    y = sign * np.cross(forearm, x)
    local = np.array(
        [
            [0, 0, 0],
            [22, 23, 19],
            [36, 31, 45],
            [45, 36, 75],
            [47, 42, 96],
            [31, 3, 77],
            [33, 6, 116],
            [34, 12, 139],
            [34, 21, 156],
            [9, -3, 81],
            [9, 2, 122],
            [9, 9, 149],
            [9, 19, 166],
            [-11, -2, 76],
            [-13, 4, 113],
            [-14, 14, 137],
            [-14, 25, 152],
            [-29, 2, 67],
            [-34, 8, 96],
            [-36, 18, 112],
            [-36, 30, 124],
        ]
    )
    return wrist + (local * (0.001 * scale)) @ np.array([x, y, forearm])


def _digit(cage, loop, path, across, radius):
    """Parallel-transport the cross section through the two bend points."""
    a, b, c, d = path
    first, middle, last = map(_unit, np.diff(path, axis=0))
    angle = np.arange(len(loop))[:, None] * (2 * np.pi / len(loop))
    for pos, axis, taper in (
        (a + 0.43 * (b - a), first, 1.0),
        (b, _unit(first + middle), 0.93),
        (c, _unit(middle + last), 0.81),
        (d - 0.60 * radius * last, last, 0.66),
    ):
        across = _across(axis, across)
        up = np.cross(axis, across)
        ring = cage.add(
            pos + radius * taper * (np.cos(angle) * across + np.sin(angle) * up)
        )
        ring = cage.align(loop, ring)
        cage.bridge(loop, ring)
        loop = ring
    cage.cap(loop, d + 0.16 * radius * last)


def hand(cage, wrist_ring, wrist, elbow, hand_points, basis, sign):
    """Grow a palm and all five fingers from the open wrist loop."""
    s = cage.s
    forearm = _unit(wrist - elbow)
    if not forearm.any():
        forearm = -basis[2]
    h = np.asarray(hand_points, float)
    if h.shape == (21, 3) and np.isfinite(h).all():
        h = wrist + (h - h[0])
    else:
        h = None
    if h is not None:
        z = h[[5, 9, 13, 17]].mean(axis=0) - wrist
        x = _across(_unit(z), h[5] - h[17])
        spacing = np.diff(h[[17, 13, 9, 5]], axis=0) @ x
        lengths = np.linalg.norm(np.diff(h[1:].reshape(5, 4, 3), axis=1), axis=2)
        if (
            not 0.035 * s < np.linalg.norm(z) < 0.15 * s
            or np.dot(_unit(z), forearm) < -0.35
            or spacing.min() < 0.007 * s
            or spacing.max() > 0.050 * s
            or lengths.min() < 0.006 * s
            or lengths.max() > 0.083 * s
        ):
            h = None
    if h is None:
        h = _relaxed(wrist, forearm, basis, sign, s)

    # Palm frame: +x from pinky to index, +z along the metacarpals.
    k = h[[17, 13, 9, 5]]
    z = _unit(k.mean(axis=0) - wrist)
    x = _across(z, k[-1] - k[0])
    y = np.cross(z, x)
    r = np.clip((k[-1] - k[0]) @ x / 0.060, 0.78 * s, 1.18 * s)
    web = (k[1:] + k[:-1]) * 0.5
    knuckle = np.array(
        [k[0] - 0.010 * r * x, web[0], k[1], web[1], k[2], web[2], k[3] + 0.011 * r * x]
    )
    width = (knuckle - wrist) @ x
    # Six edges across each broad face and two at either side.
    rings = []
    for t, spread, thick in (
        (0.16, 0.66, 0.018),
        (0.57, 0.97, 0.019),
        (0.84, 1.0, 0.016),
        (1.0, 1.0, 0.013),
    ):
        mid = wrist + t * (knuckle - wrist) + (spread - t) * width[:, None] * x
        offsets = (
            thick * r * np.array([0.64, 0.96, 1.0, 1.0, 1.0, 0.96, 0.64])[:, None] * y
        )
        points = np.vstack(
            (
                mid - offsets,
                mid[-1] + 0.002 * r * x,
                (mid + offsets)[::-1],
                mid[0] - 0.002 * r * x,
            )
        )
        rings.append(cage.add(points))
    cage.bridge(wrist_ring, cage.align(wrist_ring, rings[0]))
    lo, hi, upper, rim = rings

    # Leave two adjacent faces open on the thumb side. Extruding this
    # boundary shares every edge with the palm, without a separate thumb cap.
    start = 7 if (h[1] - wrist) @ y > 0 else 5
    for i in range(16):
        j = (i + 1) % 16
        if i not in (start, start + 1):
            cage.quad(lo[i], lo[j], hi[j], hi[i])
    socket = np.r_[lo[start : start + 3], hi[start : start + 3][::-1]]
    # A little clearance keeps the first loop outside the sloping palm wall.
    thumb = h[1:5] + 0.003 * r * (0.55 * x + (1 if start == 7 else -1) * y)
    _digit(cage, socket, thumb, x, 0.012 * r)
    cage.bridge(hi, upper)
    cage.bridge(upper, rim)

    # Adjacent fingers share the two vertical edges across each web.
    centers = np.r_[rim[15], cage.add(web), rim[7]]
    cuts = (0, 1, 3, 5, 6)
    # Fitted middle and ring fingers can sit closer than their diameters.
    gap = np.min((h[9:13] - h[13:17]) @ x)
    clearance = np.clip((0.020 * r - gap) * 0.5, 0.0, 0.003 * r)
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        socket = np.r_[rim[a : b + 1], centers[i + 1], rim[14 - b : 15 - a], centers[i]]
        j = 17 - 4 * i
        path = h[j : j + 4] + x * (-1.2, -1.0, 1.0, 1.2)[i] * clearance
        _digit(cage, socket, path, x, (0.0082, 0.0087, 0.0091, 0.0100)[i] * r)
