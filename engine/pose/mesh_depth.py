"""CPU depth control images for the photo pose editor's two camera modes."""

from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageFilter

from ..imported.passes import _rasterize
from .depth_mask import overlay
from .from_points import camera
from .recipe import output_size


def _mesh(path):
    """Read the same indexed triangle buffer as viewport.js, including edits."""
    data = path.read_bytes()
    invalid = "白模网格数据不完整，请重新上传图片"
    if len(data) < 8:
        raise ValueError(invalid)
    vertices, indices = struct.unpack_from("<II", data)
    if (
        not vertices
        or not indices
        or indices % 3
        or len(data) != 8 + 12 * vertices + 4 * indices
    ):
        raise ValueError(invalid)
    xyz = np.frombuffer(data, "<f4", 3 * vertices, 8).reshape(-1, 3)
    triangles = np.frombuffer(data, "<u4", indices, 8 + 12 * vertices).reshape(-1, 3)
    if not np.isfinite(xyz).all() or triangles.max() >= vertices:
        raise ValueError(invalid)
    return xyz, triangles


def render(folder, scene, softness=0):
    """Return an 8-bit RGB depth PNG with equal channels, near white and far dark.

    The whole mesh determines the depth range, even when framing only a detail.
    Softness 0 preserves the actual z-buffer. At 100 the smoothing radius is
    32 mm at the camera's target plane.
    """
    if type(softness) not in (float, int) or not 0 <= softness <= 100:
        raise ValueError("轮廓柔化范围为 0 到 100")
    width, height = output_size(scene)
    xyz, triangles = _mesh(Path(folder) / "mesh.bin")
    project, _ = camera(scene)
    uv, z = project(xyz, with_depth=True)
    uvz = np.column_stack((uv * [width, height], z))
    zbuf = _rasterize(uvz, triangles, width, height, perspective=bool(scene.get("fov")))
    visible = np.isfinite(zbuf)
    if not visible.any():
        raise ValueError("白模未进入画框，请调整机位")

    # Reserve 0 for the background. The farthest surface stays about 7% gray.
    near, far = z.min(), z.max()
    t = (zbuf[visible] - near) / max(far - near, 1.0e-6)
    depth = np.zeros(zbuf.shape, dtype=np.uint8)
    depth[visible] = np.rint(255 - 237 * t.clip(0, 1)).astype(np.uint8)
    image = Image.fromarray(depth.reshape(height, width))
    if softness:
        # Smooth across the silhouette as well as internal segment boundaries.
        sigma = 0.032 * (softness / 100.0) * height / scene["span"]
        image = image.filter(ImageFilter.GaussianBlur(sigma))
    if scene.get("mask"):
        paint = overlay(image.size, scene["mask"])
        image.paste(paint.getchannel("L"), mask=paint.getchannel("A"))
    return image.convert("RGB"), xyz, triangles
