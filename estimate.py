"""Extract a single person's 3D pose from source.png with the local SAM 3D Body model."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time

import numpy as np
from PIL import Image, ImageOps

# All three paths are supplied by the host, never by the web client.

START = time.monotonic()
BODY = (
    "nose",
    "neck",
    "right_shoulder",
    "right_elbow",
    "right_wrist",
    "left_shoulder",
    "left_elbow",
    "left_wrist",
    "right_hip",
    "right_knee",
    "right_ankle",
    "left_hip",
    "left_knee",
    "left_ankle",
    "right_eye",
    "left_eye",
    "right_ear",
    "left_ear",
)


def log(message):
    sys.stderr.write(f"[pose {time.monotonic() - START:.1f}s] {message}\n")


def offline(event, args):
    if event == "socket.getaddrinfo" or (
        event in {"socket.connect", "socket.sendto"}
        and args[0].family in (socket.AF_INET, socket.AF_INET6)
    ):
        raise PermissionError("Network disabled for local pose estimation")


def read_image(path):
    with Image.open(path, formats=["PNG"]) as source:
        source = ImageOps.exif_transpose(source)
        if "A" in source.getbands() or "transparency" in source.info:
            rgba = source.convert("RGBA")
            source = Image.new("RGB", rgba.size, "white")
            source.paste(rgba, mask=rgba.getchannel("A"))
        source = source.convert("RGB")
        source.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        return np.array(source, dtype=np.float32) / 255


def main_person(detections, width, height, resized, padding):
    """Map person boxes from the padded detector plane back to the original photo."""
    rw, rh = resized
    px, py = padding
    boxes = []
    for row in detections:
        if not np.isfinite(row).all():
            continue
        x0, y0, x1, y1, score, kind = map(float, row)
        if kind != 0 or score < 0.35:
            continue
        x0, x1 = np.clip((np.array([x0, x1]) - px) * width / rw, 0, width)
        y0, y1 = np.clip((np.array([y0, y1]) - py) * height / rh, 0, height)
        w, h = x1 - x0, y1 - y0
        if min(w, h) < 12:
            continue
        boxes.append((score * (w * h) ** 0.5, (x0, y0, w, h)))
    if not boxes:
        return None
    x, y, w, h = max(boxes, key=lambda entry: entry[0])[1]
    # A full-width reclining pose already fills the body encoder's crop.
    if w >= 0.92 * width:
        return None
    return dict(x=float(x), y=float(y), width=float(w), height=float(h))


def landscape_person(rgb, detector):
    """Find the main subject without cropping the camera input or rotating the pose."""
    height, width = rgb.shape[:2]
    if width <= height:
        return None
    if not detector.is_file():
        log("No local detector, using the entire landscape frame")
        return None
    try:
        import onnxruntime as ort
        import cv2

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        model = ort.InferenceSession(
            str(detector), sess_options=options, providers=["CPUExecutionProvider"]
        )
        side = 640
        resized = (side, max(1, round(height * side / width)))
        px, py = 0, (side - resized[1]) // 2
        padded = np.full((side, side, 3), 114 / 255, dtype=np.float32)
        padded[py : py + resized[1]] = cv2.resize(
            rgb, resized, interpolation=cv2.INTER_LINEAR
        )
        batch = np.ascontiguousarray(padded.transpose(2, 0, 1)[None])
        detections = model.run(None, {model.get_inputs()[0].name: batch})[0][0]
        box = main_person(detections, width, height, resized, (px, py))
    except Exception as exc:
        log(f"Landscape detector unavailable ({type(exc).__name__}), using full frame")
        return None
    log(f"Landscape {width}x{height}, person box {box or 'full frame'}")
    return box


def estimate(rgb, comfy_root, weights, detector, cpu=False):
    # SAM already pads the detection. Its intrinsics must refer to the complete photo.
    box = landscape_person(rgb, detector)
    sys.path.insert(0, str(comfy_root))
    os.chdir(comfy_root)
    sys.argv = sys.argv[:1]
    import torch
    import comfy.options

    if cpu:
        sys.argv.append("--cpu")
    comfy.options.enable_args_parsing()
    import folder_paths

    folder_paths.add_model_folder_path(
        "detection", str(weights.parent), is_default=True
    )
    from comfy_extras import nodes_sam3d_body as nodes
    from comfy_extras.sam3d_body.export.glb_shared import (
        OPENPOSE18_TO_MHR70,
        OPENPOSE_HAND21_TO_MHR70_L,
        OPENPOSE_HAND21_TO_MHR70_R,
    )

    from comfy.model_management import get_torch_device

    log(f"Loading local SAM 3D Body on {get_torch_device()}")
    model = nodes.SAM3DBody_Loader.execute(weights.name).args[0]
    # CPU placement can re-register quantized parameters during prediction.
    # Those buffers need normal version counters even with gradients disabled.
    with torch.no_grad():
        log("Estimating body and hands")
        data = nodes.SAM3DBody_Predict.execute(
            model,
            torch.from_numpy(rgb)[None],
            bboxes=[box] if box else None,
            run_hand_refinement=True,
            batch_size=1,
        ).args[0]
        if not data["frames"][0]:
            raise ValueError("No person found in source.png")
        person = data["frames"][0][0]
        # Recover the unposed height solely for normalizing units. No image,
        # fitted body mesh or subject-specific model parameters are exported.
        head = model.model.head_pose
        device = head.scale_mean.device

        def zeros(n):
            return torch.zeros((1, n), device=device)

        def fitted(k):
            return torch.as_tensor(person[k], device=device, dtype=torch.float32)[None]

        rest = head.mhr_forward(
            zeros(3),
            zeros(3),
            zeros(130),
            zeros(108),
            fitted("scale_params"),
            fitted("shape_params"),
            zeros(72),
        )
        height = float(rest[0, :, 1].max() - rest[0, :, 1].min())
        log(f"Standing height {height:.3f} m")
    if not 0.6 < height < 3.0:
        raise ValueError("Invalid body proportions")
    # Model space: X right, Y down and Z away from the camera.
    xyz = np.asarray(person["pred_keypoints_3d"], dtype=np.float64)[:, [0, 2, 1]]
    xyz[:, 2] *= -1
    xyz *= 1.75 / height
    out = dict(zip(BODY, xyz[OPENPOSE18_TO_MHR70]))
    out["left_hand"] = xyz[OPENPOSE_HAND21_TO_MHR70_L]
    out["right_hand"] = xyz[OPENPOSE_HAND21_TO_MHR70_R]
    out["left_toe"] = xyz[[15, 16]].mean(axis=0)
    out["right_toe"] = xyz[[18, 19]].mean(axis=0)
    pts = np.concatenate([v.reshape(-1, 3) for v in out.values()])
    if not np.isfinite(pts).all():
        raise ValueError("Invalid keypoints")
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    offset = (lo + hi) / 2
    offset[2] = lo[2] - 0.04 if hi[2] - lo[2] > 1.22 else offset[2] - 0.87
    return {key: (value - offset).round(7).tolist() for key, value in out.items()}


def main():
    if len(sys.argv) != 5 and not (len(sys.argv) == 6 and sys.argv[5] == "--cpu"):
        raise SystemExit(
            "Usage: estimate.py JOB_DIRECTORY COMFY_PATH MODEL DETECTOR [--cpu]"
        )
    folder = Path(sys.argv[1]).resolve()
    sys.dont_write_bytecode = True
    os.environ.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TRANSFORMERS_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
    )
    sys.addaudithook(offline)
    log("Reading source.png")
    points = estimate(
        read_image(folder / "source.png"),
        *map(Path, sys.argv[2:5]),
        cpu=len(sys.argv) == 6,
    )
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as tmp:
        json.dump(points, tmp, allow_nan=False, indent=2)
        tmp.write("\n")
    Path(tmp.name).replace(folder / "points.json")
    log("Saved points.json")


if __name__ == "__main__":
    main()
