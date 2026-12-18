"""Immutable, project-scoped 3D pose edits. No image synthesis is involved."""

import asyncio
import json
import shutil
from pathlib import Path
import re
import secrets
import tempfile
import time

import numpy as np

from .settings import SETTINGS

REV = re.compile("[0-9a-f]{20}")
CAMERA = ("yaw", "pitch", "roll", "pan", "panY", "span", "aim", "fov")
LABELS = {
    "arm": (
        "手",
        dict(
            up="举过头顶",
            down="垂下",
            side="侧平举",
            forward="向前平举",
            raise_="抬高",
            lower="放低",
            out="外展",
            in_="向内收",
            hip="叉腰",
            chest="放在胸前",
            on_knee="搭在膝盖上",
            head="摸头",
            wave="挥手",
            cross="抱在胸前",
            behind="放到身后",
        ),
    ),
    "leg": (
        "腿",
        dict(
            forward="向前伸",
            side="侧抬",
            up="屈膝抬高",
            down="放下",
            raise_="抬高",
            lower="放低",
            out="向外分开",
            in_="靠拢",
            cross="交叠",
            straighten="伸直",
        ),
    ),
    "elbow": ("肘", dict(bend="弯曲", straighten="伸直")),
    "knee": ("膝", dict(bend="弯曲", straighten="伸直")),
    "head": (
        "头部",
        dict(
            left="左转",
            right="右转",
            up="上仰",
            down="下俯",
            tilt_left="左倾",
            tilt_right="右倾",
            camera="转向镜头",
            center="回正",
        ),
    ),
    "torso": (
        "上身",
        dict(
            left="左转",
            right="右转",
            forward="前倾",
            back="后仰",
            tilt_left="左倾",
            tilt_right="右倾",
            center="回正",
        ),
    ),
    "body": (
        "",
        dict(left="整体左转", right="整体右转", sit="坐下", stand="站直", squat="下蹲"),
    ),
}
for _, moves in LABELS.values():
    for name in ("raise", "in"):
        if name + "_" in moves:
            moves[name] = moves.pop(name + "_")
SIDES = {"left": "左", "right": "右", "both": "双"}
JOINTS = {"nose": "头部", "neck": "颈部"}
for side in ("left", "right"):
    for part, label in {
        "shoulder": "肩",
        "elbow": "肘",
        "wrist": "手腕",
        "hip": "髋",
        "knee": "膝",
        "ankle": "脚踝",
        "toe": "脚尖",
    }.items():
        JOINTS[f"{side}_{part}"] = SIDES[side] + label
_limit = asyncio.Semaphore(3)


def checked(actions):
    """Only pass structured, bounded transformations to the kinematics layer."""
    if not isinstance(actions, list) or not 1 <= len(actions) <= 10:
        raise ValueError("请描述 1 到 10 个动作")
    out = []
    for a in actions:
        if not isinstance(a, dict) or set(a) - {"part", "move", "side", "amount"}:
            raise ValueError("动作格式不正确，请换个说法")
        part, move, side, amount = (
            a.get(k) for k in ("part", "move", "side", "amount")
        )
        if (
            not all(isinstance(v, str) for v in (part, move, side))
            or side not in SIDES
            or part not in LABELS
            or move not in LABELS[part][1]
        ):
            raise ValueError("还不支持这个动作，请换个说法")
        if type(amount) not in (int, float) or not 0 <= amount <= 360:
            raise ValueError("请检查动作角度")
        out.append(dict(part=part, move=move, side=side, amount=float(amount)))
    return out


def describe(a):
    name, moves = LABELS[a["part"]]
    side = SIDES[a["side"]] if a["part"] in ("arm", "leg", "elbow", "knee") else ""
    suffix = f" {a['amount']:g}°" if a["amount"] else ""
    return side + name + moves[a["move"]] + suffix


def resolve(project, revision):
    if revision == "base":
        return project
    if not isinstance(revision, str) or not REV.fullmatch(revision):
        raise ValueError("姿势版本号无效")
    path = project / "edits" / revision
    if not (path / "edit.json").is_file():
        raise ValueError("在当前图片中找不到该姿势版本")
    return path


def history(project, revision):
    result = []
    seen = set()
    while revision != "base":
        folder = resolve(project, revision)
        if revision in seen:
            raise ValueError("姿势记录异常")
        seen.add(revision)
        rec = json.loads((folder / "edit.json").read_text(encoding="utf-8"))
        if rec["id"] != project.name or rec["rev"] != revision:
            raise ValueError("姿势记录不匹配")
        result.append(rec)
        revision = rec["parent"]
    return list(reversed(result))


def camera_params(msg, sanitize):
    """Share camera limits between editor revisions and photo PNG exports only."""
    scene = sanitize(
        {k: msg[k] for k in CAMERA if k in msg and k not in ("span", "fov")}
    )
    span = msg.get("span", scene["span"])
    if type(span) not in (int, float) or not 0.7 <= span <= 4.5:
        raise ValueError("画幅高度范围为 0.7 到 4.5 米")
    scene["span"] = round(float(span), 2)
    if "fov" in msg:
        fov = msg["fov"]
        if type(fov) is not int or not 0 <= fov <= 80:
            raise ValueError("垂直视场角应为 0 到 80 的整数")
        scene["fov"] = fov
    return {k: scene[k] for k in CAMERA if k in scene}


def clean(msg, sanitize):
    if not isinstance(msg, dict) or set(msg) - set(CAMERA) - {"rev", "text"}:
        raise ValueError("请检查姿势参数")
    text = msg.get("text")
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 300 or "\x00" in text:
        raise ValueError("请输入 1 到 300 字的动作描述")
    text.encode("utf-8")
    return msg.get("rev", "base"), text.strip(), camera_params(msg, sanitize)


def interpret(folder, text):
    from .engine.pose import language

    # Allow short follow-ups. Only the selected predecessor supplies context.
    previous = folder / "edit.json"
    if previous.is_file() and re.fullmatch(
        r"(?:请|再|继续|稍微|往|向|多|少|给我)*(?:抬[高起]?|放低|降低|垂下|伸直|弯曲|外展|往外|往内|抬高|往上|往下)(?:一?点[儿]?|一些|一点点|些|点点|[零一两二三四五六七八九十百0-9.]+[度°])?[吧。！! ]*",
        text,
    ):
        actions = json.loads(previous.read_text(encoding="utf-8"))["actions"]
        if actions and actions[-1]["part"] in ("arm", "leg", "elbow", "knee"):
            a = actions[-1]
            text = SIDES[a["side"]] + LABELS[a["part"]][0] + text
    actions, source = language.parse(text, model=SETTINGS.get("ollama_model"))
    return checked(actions), source


def edit_sync(project, rev, text, scene):
    from .engine.pose.motion import apply

    old = resolve(project, rev)
    actions, source = interpret(old, text)
    before = json.loads((old / "points.json").read_text())
    points, warnings = apply(before, actions, scene)
    return _save(
        project,
        rev,
        before,
        points,
        text=text,
        actions=actions,
        source=source,
        summary="，".join(describe(a) for a in actions),
        warnings=warnings,
        camera=scene,
    )


def joint_sync(folder, rev, scene, joint, dx, dy, depth, commit):
    from .engine.imported.mannequin import preview_mesh
    from .engine.pose.motion import drag_joint

    before = json.loads((resolve(folder, rev) / "points.json").read_text())
    if joint not in before:
        raise ValueError("缺少必要的人体关节")
    points, warnings = drag_joint(before, scene, joint, dx, dy, depth)
    if not commit:
        return preview_mesh(points)
    title = "拖动" + JOINTS[joint]
    return _save(
        folder,
        rev,
        before,
        points,
        text=title,
        actions=[],
        source="manual",
        summary=title,
        joint=joint,
        warnings=warnings,
        camera=scene,
    )


async def joint_edit(project, msg, sanitize):
    allowed = {"rev", "joint", "dx", "dy", "depth", "commit"}
    joint, dx, dy = msg.get("joint"), msg.get("dx"), msg.get("dy")
    depth, commit = msg.get("depth", False), msg.get("commit")
    if (
        set(msg) - set(CAMERA) - allowed
        or not isinstance(joint, str)
        or joint not in JOINTS
        or any(type(v) not in (int, float) or not -8 <= v <= 8 for v in (dx, dy))
        or type(depth) is not bool
        or type(commit) is not bool
    ):
        raise ValueError("请检查关节和拖动距离")
    rev = msg.get("rev", "base")
    scene = camera_params(msg, sanitize)
    async with _limit:
        return await asyncio.to_thread(
            joint_sync, project, rev, scene, joint, dx, dy, depth, commit
        )


def _save(project, rev, before, points, **record):
    from .engine.imported.mannequin import write_mesh

    if set(points) != set(before):
        raise ValueError("姿势关键点不完整，请尝试其他描述")
    for name, v in points.items():
        a = np.asarray(v, dtype=float)
        if (
            a.shape != np.shape(before[name])
            or not np.isfinite(a).all()
            or np.max(np.abs(a)) > 10
        ):
            raise ValueError("动作超出可用范围，请减小幅度")
        points[name] = a.tolist()
    # A new demo branch never changes the public sample or another visitor's pose.
    demo = project.name == "demo"
    target = project.parent / secrets.token_hex(16) if demo else project
    new = secrets.token_hex(10)
    record.update(id=target.name, rev=new, parent=rev, time=time.time())
    if not demo:
        (target / "edits").mkdir(exist_ok=True, mode=0o700)
    container = target.parent if demo else target / "edits"
    with tempfile.TemporaryDirectory(dir=container, prefix=".edit-") as tmp:
        tmp = Path(tmp)
        root = tmp / "project"
        if demo:
            root.mkdir(mode=0o700)
            for f in ("source.png", "points.json", "joints.json", "mesh.bin"):
                if (project / f).is_file():
                    shutil.copyfile(project / f, root / f)
            meta = json.loads((project / "status.json").read_text())
            (root / "status.json").write_text(json.dumps({**meta, "id": target.name}))
            dest = root / "edits" / new
        else:
            dest = tmp / new
        dest.mkdir(parents=True, mode=0o700)
        (dest / "points.json").write_text(json.dumps(points, allow_nan=False))
        write_mesh(points, dest)
        # The browser consumes mesh.bin. Edits never need an intermediate renderer mesh.
        (dest / "mesh.npz").unlink(missing_ok=True)
        (dest / "edit.json").write_text(
            json.dumps(record, ensure_ascii=False, allow_nan=False), encoding="utf-8"
        )
        if demo:
            root.rename(target)
        else:
            dest.rename(target / "edits" / new)
    return record


async def edit(project, msg, sanitize):
    rev, text, scene = clean(msg, sanitize)
    resolve(project, rev)
    async with _limit:
        return await asyncio.to_thread(edit_sync, project, rev, text, scene)
