"""Project a set of 3D body and hand landmarks into the viewport camera."""

import numpy as np

from .recipe import output_size

BODY = (
    "nose neck right_shoulder right_elbow right_wrist left_shoulder left_elbow "
    "left_wrist right_hip right_knee right_ankle left_hip left_knee left_ankle"
).split()


def camera_distance(scene):
    fov = scene.get("fov", 0)
    if type(fov) is not int or not 0 <= fov <= 80:
        raise ValueError("垂直视场角应为 0 到 80 的整数")
    return scene["span"] / (2 * np.tan(np.radians(fov) / 2)) if fov else 5.9


def toward_camera(scene, point=None):
    """A parallel direction for orthographic views, a ray to the lens otherwise."""
    a, p = np.radians([scene.get("yaw", 0), scene.get("pitch", 0)])
    eye = np.array([np.sin(a) * np.cos(p), -np.cos(a) * np.cos(p), np.sin(p)])
    if point is not None and scene.get("fov"):
        eye = camera_distance(scene) * eye + [0.0, 0.0, scene["aim"]] - point
        eye /= max(1.0e-8, np.linalg.norm(eye))
    return eye


def roll_axes(right, up, degrees):
    """Rotate the image clockwise in a right/up basis, before aspect scaling."""
    if not degrees:
        return right, up
    angle = np.radians(degrees)
    c, s = np.cos(angle), np.sin(angle)
    return c * right + s * up, -s * right + c * up


def camera_axes(scene):
    """Screen right, screen up and view direction towards the camera."""
    a = np.radians(scene["yaw"])
    horizontal = np.array([np.cos(a), np.sin(a), 0.0])
    eye = toward_camera(scene)
    right, up = roll_axes(horizontal, np.cross(eye, horizontal), scene.get("roll", 0))
    return right, up, eye


def camera(scene):
    """Project to normalized top-left coordinates, optionally with linear eye depth."""
    width, height = output_size(scene)
    distance = camera_distance(scene)
    perspective = bool(scene.get("fov"))
    right, up, eye = camera_axes(scene)
    axis = np.stack([right, -up], axis=1)
    # An off-axis projection shifts every depth equally, after roll and perspective.
    center = 0.5 + np.array([scene.get("pan", 0), scene.get("panY", 0)]) / 100

    def project(points, *, with_depth=False):
        relative = np.asarray(points) - [0.0, 0.0, scene["aim"]]
        xy = relative @ axis
        z = distance - relative @ eye
        if perspective:
            if np.any(z < 0.08):
                raise ValueError("相机过近，请增大画幅高度或减小视场角")
            xy *= (distance / z)[..., None]
        # span is the vertical extent in metres at the target plane.
        uv = xy * (height / scene["span"]) / [width, height] + center
        return (uv, z) if with_depth else uv

    return project, eye


def landmarks(points, scene):
    project, _ = camera(scene)
    pts = {
        k: np.asarray(points[k], dtype=float)
        for k in (*BODY, "left_eye", "right_eye", "left_ear", "right_ear")
    }
    coords = list(project([pts[k] for k in BODY]))
    # 3D head landmarks only determine whether the nose faces away.
    right = pts["left_eye"] - pts["right_eye"]
    right /= max(1.0e-8, np.linalg.norm(right))
    ahead = pts["nose"] - (pts["left_ear"] + pts["right_ear"]) / 2
    ahead -= (ahead @ right) * right
    ahead /= max(1.0e-8, np.linalg.norm(ahead))
    eye = toward_camera(scene, pts["nose"])
    if ahead @ eye <= -0.28:
        coords[0] = None
    return coords
