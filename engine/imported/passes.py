"""Rasterize and export indexed, Z-up mannequin geometry."""

from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


def _mesh(path):
    with np.load(path, allow_pickle=False) as data:
        verts = np.ascontiguousarray(data["verts"], dtype="<f4")
        faces = data["faces"]
    if (
        verts.ndim != 2
        or verts.shape[1] != 3
        or not len(verts)
        or not np.isfinite(verts).all()
        or len(verts) >= 2**32
    ):
        raise ValueError("Expected finite Nx3 world-space vertices")
    if (
        faces.ndim != 2
        or faces.shape[1] != 3
        or not len(faces)
        or not np.issubdtype(faces.dtype, np.integer)
        or faces.size >= 2**32
        or faces.min() < 0
        or faces.max() >= len(verts)
    ):
        raise ValueError("Expected Mx3 triangles indexing verts")
    return verts, np.ascontiguousarray(faces, dtype="<u4")


def export_mesh(npz_path, folder):
    """Write viewport.js mesh.bin and a joint map for an unrigged mesh."""
    verts, faces = _mesh(npz_path)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as work:
        path = Path(work) / "mesh.bin"
        with path.open("wb") as f:
            np.asarray([len(verts), faces.size], dtype="<u4").tofile(f)
            verts.tofile(f)
            faces.tofile(f)
        joints = Path(work) / "joints.json"
        joints.write_text("{}\n", encoding="utf-8")
        joints.replace(folder / joints.name)
        path.replace(folder / path.name)


def _runs(counts, limit=196608):
    """Expand runs in bounded batches, including triangles covering the frame."""
    ends = np.cumsum(counts)
    if not len(ends):
        return
    # Each row or column run is at most one image dimension long.
    i = start = 0
    while i < len(ends):
        j = int(ends.searchsorted(start + limit, side="right"))
        ids = np.repeat(np.arange(i, j, dtype=np.int32), counts[i:j])
        if len(ids):
            offset = np.arange(start, ends[j - 1]) - (ends[ids] - counts[ids])
            yield ids, offset
        i, start = j, ends[j - 1]


def _rasterize(uvz, faces, width, height, *, perspective=False):
    """Two-sided, half-open scanline intervals with a per-sample Z buffer."""
    zbuf = np.full(width * height, np.inf, np.float32)
    # At 1 degree vertical FoV and 4.5 m span the target is about 258 m away.
    far = 300.0 if perspective else 30.0

    def edge(x, size):
        return np.ceil(x - 0.5).clip(0, size).astype(np.int32)

    for first in range(0, len(faces), 16384):
        tri = uvz[faces[first : first + 16384]]
        if perspective:
            # Reciprocal eye depth is linear across projected triangles.
            tri[:, :, 2] = 1.0 / tri[:, :, 2]
        order = np.argsort(tri[:, :, 1], axis=1)
        a, b, c = np.take_along_axis(tri, order[:, :, None], axis=1).transpose(1, 2, 0)
        lo, hi = edge(a[1], height), edge(c[1], height)
        for ids, dy in _runs(hi - lo):
            rows = lo[ids] + dy
            y = rows + 0.5
            # Find X and Z on the long edge and the active short edge.
            side = np.where(y < b[1, ids], 0, 2)
            v = tri[ids, order[ids, side]].T
            t = (y - a[1, ids]) / (c[1, ids] - a[1, ids])
            s = (y - b[1, ids]) / (v[1] - b[1, ids])
            x0 = a[0, ids] + t * (c[0, ids] - a[0, ids])
            x1 = b[0, ids] + s * (v[0] - b[0, ids])
            z0 = a[2, ids] + t * (c[2, ids] - a[2, ids])
            z1 = b[2, ids] + s * (v[2] - b[2, ids])
            left = edge(np.minimum(x0, x1), width)
            right = edge(np.maximum(x0, x1), width)
            for run, dx in _runs(right - left):
                x = left[run] + dx
                pix = rows[run] * width + x
                u = (x + 0.5 - x0[run]) / (x1[run] - x0[run])
                z = z0[run] + u * (z1[run] - z0[run])
                if perspective:
                    z = 1.0 / z
                z = z.astype(np.float32)
                # Clip as viewport.js does, then resolve all overlapping faces.
                z[(z < 0.05) | (z > far)] = np.inf
                np.minimum.at(zbuf, pix, z)
    return zbuf
