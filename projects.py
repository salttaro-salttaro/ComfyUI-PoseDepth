"""Immutable pose versions and portable snapshots of the current framing and edits."""

import base64
import hashlib
import io
import json
import logging
import math
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qsl, urlencode, urlsplit

import folder_paths
import numpy as np
import torch.nn.functional as F
from PIL import Image, ImageOps

from . import pose_edit
from .engine.imported.glove import _relaxed, _unit
from .engine.imported.mannequin import write_mesh
from .engine.pose import depth_mask
from .engine.pose.from_points import roll_axes
from .engine.pose.mesh_depth import _mesh
from .engine.pose.recipe import EDITOR_SIZES
from .settings import HOME, PROJECTS, SAM, SETTINGS

TOKEN = re.compile(r"demo|[0-9a-f]{32}")
POSE_KEYS = "nose neck right_shoulder right_elbow right_wrist left_shoulder left_elbow left_wrist right_hip right_knee right_ankle left_hip left_knee left_ankle right_eye left_eye right_ear left_ear left_toe right_toe left_hand right_hand".split()
CAMERA = {
    "yaw": (0, -180, 180),
    "pitch": (0, -90, 90),
    "roll": (0, -180, 180),
    "pan": (0, -100, 100),
    "panY": (0, -100, 100),
    "span": (2.1, 0.7, 4.5),
    "aim": (0.9, 0.42, 1.65),
    "fov": (40, 0, 80),
}
_build = threading.Lock()
_estimate = threading.Lock()


def camera(values):
    out = {}
    for key, (default, low, high) in CAMERA.items():
        val = float(values.get(key, default))
        if not low <= val <= high:
            raise ValueError(f"{key} 超出范围 {low} … {high}")
        out[key] = (
            round(val, 2) if key in ("aim", "span", "pan", "panY") else round(val)
        )
    return out


def fit(xyz, scene):
    """Same vertex bounds and perspective padding as the editor's Fit button."""
    yaw, pitch, half_fov = np.deg2rad([scene["yaw"], scene["pitch"], scene["fov"] / 2])
    width, height = EDITOR_SIZES[scene["format"]]
    x, y, z = xyz.astype(float).T
    across = x * math.cos(yaw) + y * math.sin(yaw)
    front = x * math.sin(yaw) - y * math.cos(yaw)
    cp, sp, slope = math.cos(pitch), math.sin(pitch), math.tan(half_fov)
    up, toward = z * cp - front * sp, front * cp + z * sp
    offset = toward * slope
    # Target height only changes depth when looking straight up or down.
    aim = scene["aim"]
    if abs(scene["pitch"]) != 90:
        top, bottom = (1.12 * up + offset).max(), (-1.12 * up + offset).max()
        aim = max(
            0.42, min(1.65, math.floor(100 * (top - bottom) / (2.24 * cp) + 0.5) / 100)
        )
    # The target stays on the body's vertical axis as the image rotates.
    u, v = roll_axes(across, up - aim * cp, scene.get("roll", 0))
    extent = np.maximum(np.abs(u) * height / width, np.abs(v))
    half = (
        max(
            (1.12 * extent + offset).max(),
            (toward.max() + 0.081) * slope,
        )
        - aim * sp * slope
    )
    scene.update(aim=aim, span=min(4.5, max(0.7, math.ceil(200 * half) / 100)))


def demo():
    points = {"nose": [0, -0.091, 1.635], "neck": [0, 0.011, 1.51]}
    for side, sign in (("left_", 1), ("right_", -1)):
        for name, x, y, z in [
            ("eye", 0.032, -0.069, 1.66),
            ("ear", 0.072, 0.012, 1.64),
            ("shoulder", 0.17, 0, 1.45),
            ("elbow", 0.265, 0.012, 1.17),
            ("wrist", 0.31, -0.06, 0.92),
            ("hip", 0.102, 0, 0.91),
            ("knee", 0.122, -0.025, 0.49),
            ("ankle", 0.142, 0.015, 0.094),
            ("toe", 0.169, -0.164, 0.038),
        ]:
            points[side + name] = [x * sign, y, z]
        wrist = np.array(points[side + "wrist"])
        axis = _unit(wrist - points[side + "elbow"])
        points[side + "hand"] = _relaxed(wrist, axis, np.eye(3), sign, 1.0).tolist()
    return points


def encode(points):
    flat = np.concatenate(
        [np.array(points[k], dtype="<f8").reshape(-1) for k in POSE_KEYS]
    )
    return base64.urlsafe_b64encode(flat.tobytes()).decode().rstrip("=")


def decode(rig):
    # Fixed-size, little-endian float64. No object deserialization or decompression.
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1984}", rig):
        raise ValueError("白模快照长度不正确")
    data = np.frombuffer(base64.urlsafe_b64decode(rig), "<f8").reshape(62, 3)
    if not np.isfinite(data).all() or np.max(np.abs(data)) > 10:
        raise ValueError("白模快照的坐标无效")
    return dict(
        zip(POSE_KEYS, [*data[:20].tolist(), data[20:41].tolist(), data[41:].tolist()])
    )


def save_points(path, points, size, digest=None):
    write_mesh(points, path)
    (path / "mesh.npz").unlink(missing_ok=True)
    (path / "points.json").write_text(json.dumps(points, allow_nan=False))
    state = dict(
        source_width=size[0], source_height=size[1], phase="done", input=digest
    )
    (path / "status.json").write_text(json.dumps(state))


def create(token, points, size=(1536, 2048), source=None, digest=None):
    PROJECTS.mkdir(mode=0o700, parents=True, exist_ok=True)
    dest = PROJECTS / token
    with _build:
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=PROJECTS) as tmp:
                path = Path(tmp) / "new"
                save_points(path, points, size, digest)
                if source:
                    source.save(path / "source.png")
                path.rename(dest)
    return dest


def local(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("白模项目编号无效")
    path = PROJECTS / token
    if token == "demo" and not path.is_dir():
        return create(token, demo())
    if not (path / "status.json").is_file():
        raise FileNotFoundError(
            "找不到这个白模项目。请使用含有快照的工作流，或重新上传图片。"
        )
    return path


def read_info(folder):
    return json.loads((folder / "status.json").read_text())


def parse(text):
    if not isinstance(text, str) or len(text) > 8192:
        raise ValueError("白模项目链接无效")
    text = text.strip() or "demo"
    if TOKEN.fullmatch(text):
        return text, {}
    url = urlsplit(text)
    if not TOKEN.fullmatch(url.fragment):
        raise ValueError("请粘贴完整的白模项目链接")
    return url.fragment, dict(parse_qsl(url.query, max_num_fields=25))


def params(values, default_format):
    scene = camera(values)
    if "fov" not in values and ("aim" in values or "span" in values):
        scene["fov"] = 0
    scene["lang"] = "zh" if values.get("lang") == "zh" else "en"
    scene["format"] = values.get("format", default_format)
    if scene["format"] not in EDITOR_SIZES:
        raise ValueError("画幅应选择 portrait 或 landscape")
    if values.get("mask"):
        scene["mask"] = depth_mask.decode(values["mask"], EDITOR_SIZES[scene["format"]])
    softness = int(values.get("softness", 15))
    if not 0 <= softness <= 100:
        raise ValueError("柔化值应在 0 到 100 之间")
    return scene, softness


def resolve(text, image=None):
    token, values = parse(text)
    rig = values.get("rig")
    rev = values.get("rev", "base")
    if values.get("v", "1") != "1":
        raise ValueError("请更新 PoseDepth 以读取该工作流")
    if image is not None:
        digest, img = from_tensor(image)
        if not (rig and values.get("input") == digest):
            folder = estimate(img, digest)
            if token != folder.name:
                values, rev, rig = {"lang": values.get("lang")}, "base", None
            token = folder.name
    try:
        root = local(token)
        folder = pose_edit.resolve(root, rev)
        points = json.loads((folder / "points.json").read_text())
    except (FileNotFoundError, ValueError):
        if not rig:
            raise
        points = decode(rig)
        fingerprint = values.get("input", "")
        if not re.fullmatch(r"[a-f0-9]{64}", fingerprint):
            fingerprint = ""
        token = hashlib.sha256((rig + fingerprint).encode()).hexdigest()[:32]
        root = folder = create(
            token,
            points,
            EDITOR_SIZES.get(values.get("format"), (1536, 2048)),
            digest=fingerprint or None,
        )
        rev = "base"
    packed = encode(points)
    if rig and packed != rig:
        raise ValueError("快照和本地姿势版本不匹配")
    meta = read_info(root)
    default_format = (
        "landscape" if meta["source_width"] > meta["source_height"] else "portrait"
    )
    scene, softness = params(values, default_format)
    if not ("span" in values or "aim" in values):
        fit(_mesh(folder / "mesh.bin")[0], scene)
    state = dict(v=1, **scene, softness=softness)
    if "mask" in scene:
        state["mask"] = values["mask"]
    # Keep old workflow snapshots stable when framing controls are at zero.
    for key in ("roll", "pan", "panY"):
        if not state[key]:
            del state[key]
    if rev != "base":
        state["rev"] = rev
    if values.get("view") in ("depth", "pose"):
        state["view"] = values["view"]
    if meta.get("input"):
        state["input"] = meta["input"]
    state["rig"] = packed
    return folder, scene, softness, "?" + urlencode(state) + "#" + root.name


def normalize(im):
    w, h = im.size
    if (
        min(w, h) < 64
        or max(w, h) > 12000
        or w * h > 24000000
        or getattr(im, "is_animated", False)
    ):
        raise ValueError("请使用 64 像素以上、2400 万像素以内的静态图片")
    im = ImageOps.exif_transpose(im)
    im.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
    if im.mode != "RGB":
        rgba = im.convert("RGBA")
        im = Image.new("RGB", rgba.size, "white")
        im.paste(rgba, mask=rgba.getchannel("A"))
    if max(hi - lo for lo, hi in im.getextrema()) < 6:
        raise ValueError("未找到可见主体，请换一张人物图")
    return im.copy()


def from_bytes(data):
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as im:
        return normalize(im)


def from_tensor(tensor):
    if tensor.ndim != 4 or tensor.shape[0] != 1 or tensor.shape[3] not in (3, 4):
        raise ValueError("每个白模节点一次接收一张 RGB 或 RGBA 人物图片")
    pixels = tensor.detach()
    h, w = pixels.shape[1:3]
    if max(h, w) > 2048:
        # Reduce large upstream tensors before converting the image to a full CPU array.
        factor = 2048 / max(h, w)
        size = (max(1, round(h * factor)), max(1, round(w * factor)))
        channels = pixels.movedim(-1, 1).float()
        if channels.shape[1] == 4:
            alpha = channels[:, 3:4].clamp(0, 1)
            channels = channels[:, :3] * alpha + (1 - alpha)
        pixels = F.interpolate(
            channels, size=size, mode="bilinear", align_corners=False, antialias=True
        ).movedim(1, -1)
    array = pixels[0].cpu().float().numpy()
    im = normalize(Image.fromarray(np.rint(array.clip(0, 1) * 255).astype(np.uint8)))
    return hashlib.sha256(str(im.size).encode() + im.tobytes()).hexdigest(), im


def run_estimator(cmd, device):
    # The child does not inherit ComfyUI command-line flags. Honor --cpu and
    # keep the user's other nodes on their original device.
    setting = SETTINGS.get("estimate_device", "auto")
    if setting not in ("auto", "cpu"):
        raise ValueError("estimate_device must be auto or cpu")
    cpu = setting == "cpu" or device in ("cpu", "privateuseone")
    for force_cpu in [True] if cpu else [False, True]:
        proc = subprocess.run(
            cmd + (["--cpu"] if force_cpu else []), capture_output=True, timeout=600
        )
        if not proc.returncode:
            return
        error = proc.stderr.decode(errors="replace")
        # Warnings at startup may name torch.cuda even on unrelated failures.
        last_line = error.strip().split("\n")[-1].lower()
        if force_cpu or not any(
            key in last_line
            for key in (
                "out of memory",
                "cuda",
                "hip error",
                "mps",
                "xpu",
                "notimplementederror",
                "not implemented for",
                "not supported on",
                "unsupported dtype",
                "device type",
                "not compiled with",
            )
        ):
            break
        logging.getLogger(__name__).warning(
            "SAM 3D Body failed on the accelerator. Retrying on CPU. %s", error[-500:]
        )
    raise RuntimeError(
        "SAM 3D Body estimation failed. Check the weights, available memory and ComfyUI version.\n"
        + error[-900:]
    )


def estimate(img, digest=None, token=None):
    """Run SAM in a short-lived process so it releases its model after estimation."""
    with _estimate:
        index = HOME / "cache" / digest if digest else None
        if index and index.is_file():
            cached = index.read_text().strip()
            if (
                TOKEN.fullmatch(cached)
                and (PROJECTS / cached / "status.json").is_file()
            ):
                return local(cached)
        weights = folder_paths.get_full_path("detection", SAM)
        if not weights:
            raise ValueError(
                f"请将 {SAM} 放在 ComfyUI/models/detection 中，或使用已有白模快照"
            )
        detector = (
            folder_paths.get_full_path("detection", "yolov10m.onnx") or "missing.onnx"
        )
        PROJECTS.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=PROJECTS) as tmp:
            img.save(Path(tmp) / "source.png")
            cmd = [
                sys.executable,
                "-s",
                str(Path(__file__).with_name("estimate.py")),
                tmp,
                str(Path(folder_paths.__file__).parent),
                weights,
                detector,
            ]
            from comfy.model_management import get_torch_device

            run_estimator(cmd, get_torch_device().type)
            points = json.loads((Path(tmp) / "points.json").read_text())
        folder = create(token or secrets.token_hex(16), points, img.size, img, digest)
        if index:
            index.parent.mkdir(exist_ok=True)
            index.write_text(folder.name)
        return folder
