"""Describe the current skeleton in anatomical and screen coordinates."""

import numpy as np

from .from_points import camera, toward_camera
from .motion import SIDES, _angle, _frame, _unit

_NAMES = {"left": "左", "right": "右"}


def _location(uv, zh):
    x, y = uv
    if not (0 <= x <= 1 and 0 <= y <= 1):
        return ""
    side = -1 if x < 0.4 else 1 if x > 0.6 else 0
    height = -1 if y < 0.38 else 1 if y > 0.62 else 0
    if zh:
        corner = ("", "右", "左")[side] + ("", "下", "上")[height]
        return "画面" + (corner + "方" if corner else "中央")
    across = ("", "right", "left")[side]
    vertical = ("", "bottom", "top")[height]
    where = (vertical + " " + across).strip() or "center"
    return f"at the {where} of the frame"


def _posture(p, axis, hip, shoulders, zh):
    up = _unit(shoulders - hip)
    lean = np.degrees(np.arctan2(axis @ up, up[2]))
    knees = np.array([p[s + "_knee"] for s in SIDES])
    ankles = np.array([p[s + "_ankle"] for s in SIDES])
    if abs(up[2]) < 0.32:
        return ("躯干接近水平" if zh else "Torso nearly horizontal"), "horizontal"
    if up[2] < 0:
        return ("肩部低于髋部" if zh else "Shoulders below hips"), "inverted"
    if knees[:, 2].min() >= hip[2] - 0.2:
        crouch = (
            lean > 17
            and np.mean((knees - ankles) @ axis) > 0.12
            and hip[2] - ankles[:, 2].max() > 0.08
        )
        kind = "Crouching" if crouch else "Seated"
    elif hip[2] - ankles[:, 2].min() > 0.64:
        kind = "Standing"
    else:
        kind = "Legs bent"
    if zh:
        pose = {
            "Crouching": "蹲姿",
            "Seated": "坐姿",
            "Standing": "站姿",
            "Legs bent": "屈腿姿势",
        }[kind]
        if abs(lean) > 12:
            pose += "，上身" + ("前倾" if lean > 0 else "后仰")
    else:
        pose = kind
        if abs(lean) > 12:
            pose += ", leaning " + ("forward" if lean > 0 else "back")
    return pose, kind


def _arm(p, side, front, hip, shoulders, seated):
    shoulder, elbow, wrist, ear, knee, joint = [
        p[side + "_" + k] for k in ("shoulder", "elbow", "wrist", "ear", "knee", "hip")
    ]
    bend = _angle(shoulder - elbow, wrist - elbow)
    relative = wrist - hip
    if wrist[2] > p["nose"][2] + 0.09:
        return "手举过头顶", "hand raised overhead"
    if np.linalg.norm(wrist - ear) < 0.15:
        return "手靠近头侧", "hand near the head"
    if np.linalg.norm(wrist - knee) < 0.16:
        return "手靠近膝盖", "hand near the knee"
    if relative @ front < -0.11:
        if seated and relative[2] < 0.09 and bend > 125:
            return "手在身后呈支撑姿势", "hand braced behind the body"
        return "手伸到身后", "hand behind the back"
    if (
        0.045 < relative[2] < 0.24
        and np.linalg.norm(wrist - joint) < 0.23
        and bend < 135
    ):
        return "手叉腰", "hand on hip"
    if wrist[2] > shoulder[2] + 0.065:
        return "手抬过肩部", "hand raised above shoulder height"
    if bend > 145 and abs(wrist[2] - shoulder[2]) < 0.14:
        if (wrist - shoulder) @ front > 0.3:
            return "臂向前平伸", "arm extended forward at shoulder height"
        return "臂向侧面平举", "arm extended sideways at shoulder height"
    if bend < 130:
        chest = hip + 0.68 * (shoulders - hip)
        if np.linalg.norm(wrist - chest) < 0.28 and (wrist - chest) @ front > 0.04:
            return "臂弯曲，手靠近胸前", "arm bent in front of the chest"
        return "臂屈肘", "elbow bent"
    if wrist[2] < shoulder[2] - 0.35:
        return "臂自然下垂", "arm hanging naturally"
    return "臂伸展", "arm extended"


def _leg(p, side, front, eye, project, standing):
    hip, knee, ankle = [p[side + "_" + k] for k in ("hip", "knee", "ankle")]
    angle = _angle(hip - knee, ankle - knee)
    reach = ankle - hip
    if angle > 145:
        if reach @ eye > 0.52 and abs(reach[2]) < 0.46:
            return "腿伸向镜头", "leg extended toward the camera"
        if reach @ front > 0.38:
            return "腿向前伸直", "leg stretched forward"
        if reach @ front < -0.38:
            return "腿向后伸直", "leg stretched back"
        if abs(reach[2]) < 0.45:
            return "腿向侧面伸展", "leg extended sideways"
        return ("", "") if standing else ("腿伸直", "leg straight")
    if knee[2] > hip[2] + 0.10 or (angle < 125 and standing):
        uv = project(knee)
        at = _location(uv, True)
        if at:
            return "腿屈膝抬起，膝盖位于" + at, "knee bent and raised " + _location(
                uv, False
            )
        return "腿屈膝抬起", "knee bent and raised"
    if angle < 125:
        return "腿屈膝", "knee bent"
    return "腿微屈", "knee slightly bent"


def _paired(phrases, zh):
    """Combine matching anatomical sides while preserving asymmetric poses."""
    if phrases[0] == phrases[1]:
        cn, en = phrases[0]
        if not cn:
            return ""
        if zh:
            return "双" + cn
        noun, _, rest = en.partition(" ")
        if rest in ("on hip", "near the knee"):
            rest += "s"
        return f"both {noun}s {rest}"
    if zh:
        return "，".join(_NAMES[s] + cn for s, (cn, _) in zip(SIDES, phrases) if cn)
    return ", ".join(s + " " + en for s, (_, en) in zip(SIDES, phrases) if en)


def _head(p, scene, front, zh):
    # Direction follows the nose and ears. Pupils and gaze are not in the rig.
    left = _unit(p["left_eye"] - p["right_eye"])
    nose = p["nose"] - (p["right_ear"] + p["left_ear"]) * 0.5
    face = _unit(nose - left * (nose @ left))
    pitch = np.degrees(np.arcsin(np.clip(face[2], -1, 1)))
    yaw = np.degrees(np.arctan2(np.cross(front, face)[2], front @ face))
    details = []
    if abs(yaw) >= 17:
        side = "left" if yaw > 0 else "right"
        details.append(
            "头转向自身" + _NAMES[side] + "侧"
            if zh
            else "head turned to the subject’s " + side
        )
    if abs(pitch) >= 14:
        if pitch > 0:
            details.append("抬头" if zh else "head raised")
        else:
            details.append("低头" if zh else "head lowered")
    if _angle(face, toward_camera(scene, p["nose"])) < 15:
        details.append("面朝镜头" if zh else "facing the camera")
    return ("，" if zh else ", ").join(details)


def _view(scene, p, front, torso, project, zh):
    angle = _angle(front, toward_camera(scene) * [1, 1, 0])
    if angle < 8:
        view = "正面" if zh else "Front view"
    elif angle < 26:
        view = "正面略偏侧" if zh else "Slightly angled front view"
    elif angle < 70:
        view = "斜前方" if zh else "Front three-quarter view"
    elif angle < 110:
        view = "侧面" if zh else "Side view"
    elif angle < 160:
        view = "斜后方" if zh else "Rear three-quarter view"
    else:
        view = "背面" if zh else "Back view"
    if scene["pitch"] >= 10:
        view += "俯拍" if zh else " from above"
    elif scene["pitch"] <= -10:
        view += "仰拍" if zh else " from below"
    elif zh:
        view += "取景"
    roll = scene.get("roll", 0)
    if roll:
        if zh:
            direction = "顺时针" if roll > 0 else "逆时针"
            view += f"（画面{direction}旋转{abs(roll)}°）"
        else:
            direction = "clockwise" if roll > 0 else "counterclockwise"
            view += f", frame rotated {abs(roll)}° {direction}"
    uv = project(list(p.values()))
    extent = np.ptp(uv, axis=0)
    if (
        np.all((uv >= 0.025) & (uv <= 0.975))
        and (extent.max() if roll else extent[1]) > 0.5
    ):
        view += "，全身入画" if zh else ", full body in frame"
    if scene.get("fov", 0) >= 58:
        view += "，广角透视" if zh else ", wide-angle perspective"
    if scene.get("fov", 0):
        _, center_z = project(torso, with_depth=True)
        near = []
        for side in SIDES:
            ankle = p[side + "_ankle"]
            foot = ankle * 0.65 + p.get(side + "_toe", ankle) * 0.35
            for cn, en, xyz in (
                ("脚", "foot", foot),
                ("手", "hand", p[side + "_wrist"]),
            ):
                uv, z = project(xyz, with_depth=True)
                at = _location(uv, zh)
                if at and z < center_z * 0.7:
                    detail = (
                        f"，{_NAMES[side]}{cn}靠近镜头，在{at}显得较大"
                        if zh
                        else f". The {side} {en} is close to the camera and appears larger {at}"
                    )
                    near.append((z, detail))
        if near:
            view += min(near)[1]
    return view


def describe(points, scene):
    """Describe the pose using only the skeleton, camera and chosen language."""
    zh = scene.get("lang", "en") == "zh"
    p = {
        k: np.asarray(v, dtype=float)
        for k, v in points.items()
        if not k.endswith("_hand")
    }
    project, eye = camera(scene)
    hip = (p["left_hip"] + p["right_hip"]) * 0.5
    shoulders = (p["left_shoulder"] + p["right_shoulder"]) * 0.5
    front = -_frame(p["left_shoulder"] - p["right_shoulder"])[:, 1]
    pelvis = -_frame(p["left_hip"] - p["right_hip"])[:, 1]
    pose, kind = _posture(p, pelvis, hip, shoulders, zh)
    arms = [_arm(p, s, front, hip, shoulders, kind == "Seated") for s in SIDES]
    legs = [_leg(p, s, pelvis, eye, project, kind == "Standing") for s in SIDES]
    parts = [pose, _head(p, scene, front, zh), _paired(arms, zh), _paired(legs, zh)]
    view = _view(scene, p, front, (hip + shoulders) * 0.5, project, zh)
    if zh:
        return "，".join(filter(None, parts)) + "。" + view + "。"
    return ", ".join(filter(None, parts)) + ". " + view + "."
