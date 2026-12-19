"""ComfyUI same-origin editor. No external service, redirects, or arbitrary files."""

import asyncio
from functools import wraps
import io
import ipaddress
import logging
from pathlib import Path
import secrets
import subprocess
from urllib.parse import urlsplit

from aiohttp import web
from PIL import Image, UnidentifiedImageError

from . import projects, pose_edit
from .engine.pose.body_guide import draw_guide
from .engine.pose.depth_mask import overlay
from .engine.pose.messages import localized_record, translate
from .engine.pose.mesh_depth import render
from .engine.pose.recipe import output_size
from .settings import SETTINGS

ROOT = Path(__file__).resolve().parent
PUBLIC = {
    "editor.html",
    "style.css",
    "editor.css",
    "editor.js",
    "depth_brush.js",
    "viewport.js",
    "icons.js",
    "vendor/three.core.js",
    "vendor/three.module.js",
    "i18n.js",
}
BASE = "/pose_depth/editor/"
ID = r"{token:demo|[0-9a-f]{32}}"
PHOTO = BASE + "api/photo/" + ID
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
}
UPLOAD_LIMIT = 12 * 1024**2
tasks = {}
slots = asyncio.Semaphore(2)
log = logging.getLogger(__name__)


def language(request):
    tag = request.headers.get("X-Pose-Language") or request.headers.get(
        "Accept-Language", ""
    )
    return "zh" if tag.lower().startswith("zh") else "en"


def protected(fn):
    @wraps(fn)
    async def handle(request):
        # The editor serves source images to anyone who has their project link.
        if SETTINGS.get("lan_only", True):
            host = urlsplit("//" + request.host).hostname
            try:
                if not (
                    ipaddress.ip_address(request.remote).is_private
                    and (host == "localhost" or ipaddress.ip_address(host).is_private)
                ):
                    raise web.HTTPForbidden()
            except ValueError:
                raise web.HTTPForbidden() from None
        if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            raise web.HTTPForbidden()
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc.lower() != request.host.lower():
            raise web.HTTPForbidden()
        try:
            response = await fn(request)
        except (
            FileNotFoundError,
            UnidentifiedImageError,
            Image.DecompressionBombError,
            ValueError,
            TypeError,
            OverflowError,
        ) as exc:
            msg = (
                str(exc)
                if isinstance(exc, ValueError)
                else "项目或文件无效，请重新打开白模"
            )
            response = web.json_response(
                {"error": translate(msg, language(request))}, status=400
            )
        response.headers.update(HEADERS)
        return response

    return handle


async def body(request, limit):
    if request.content_length is None or request.content_length > limit:
        raise ValueError("上传文件或参数过大")
    if limit == UPLOAD_LIMIT:
        if request.content_type not in ("image/png", "image/jpeg", "image/webp"):
            raise ValueError("仅支持 PNG、JPEG、WebP 静态图片")
        return await request.read()
    if request.content_type != "application/json":
        raise ValueError("需要 JSON 格式的参数")
    data = await request.json()
    if not isinstance(data, dict):
        raise ValueError("请检查项目参数")
    return data


async def local(request):
    return await asyncio.to_thread(projects.local, request.match_info["token"])


def render_png(folder, scene, softness, kind):
    if kind == "guide":
        image = draw_guide(folder, scene)
    elif kind == "depth":
        image, _, _ = render(folder, scene, softness)
    elif kind == "mask" and scene.get("mask"):
        # Repaint only the transparent overlay, without rerasterizing the mesh.
        image = overlay(output_size(scene), scene["mask"])
    else:
        raise web.HTTPNotFound()
    out = io.BytesIO()
    image.save(out, "PNG", compress_level=3)
    return out.getvalue()


async def estimate(token, image):
    try:
        await asyncio.to_thread(projects.estimate, image, None, token)
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired):
        log.exception("PoseDepth estimation failed")
        tasks[token] = dict(
            id=token,
            phase="error",
            error="姿势估计失败，请检查 SAM 3D Body 模型、可用内存和 ComfyUI 日志",
        )
        asyncio.get_running_loop().call_later(300, tasks.pop, token, None)
    else:
        tasks.pop(token, None)


def register(routes):
    @routes.post("/pose_depth/snapshot")
    @protected
    async def snapshot(request):
        data = await body(request, 16384)
        async with slots:
            *_, state = await asyncio.to_thread(
                projects.resolve, data.get("project", "")
            )
        return web.json_response({"project": state})

    @routes.post(BASE + "api/photo")
    @protected
    async def upload(request):
        if sum(isinstance(task, asyncio.Task) for task in tasks.values()) >= 6:
            raise ValueError("当前队列已满，请稍后重试")
        async with slots:
            img = await asyncio.to_thread(
                projects.from_bytes, await body(request, UPLOAD_LIMIT)
            )
        token = secrets.token_hex(16)
        tasks[token] = asyncio.create_task(estimate(token, img))
        return web.json_response(
            dict(
                id=token,
                phase="estimate",
                source_width=img.width,
                source_height=img.height,
            )
        )

    @routes.get(PHOTO)
    @protected
    async def info(request):
        token = request.match_info["token"]
        if token in tasks:
            task = tasks[token]
            if isinstance(task, dict):
                return web.json_response(
                    {**task, "error": translate(task["error"], language(request))}
                )
            return web.json_response(dict(id=token, phase="estimate"))
        root = await local(request)
        state = projects.read_info(root)
        return web.json_response(
            {
                "phase": state["phase"],
                "id": token,
                "source_width": state["source_width"],
                "source_height": state["source_height"],
                "has_source": (root / "source.png").is_file(),
            }
        )

    @routes.get(PHOTO + "/history")
    @protected
    async def history(request):
        data = await asyncio.to_thread(
            pose_edit.history, await local(request), request.query.get("rev", "base")
        )
        return web.json_response({"entries": [localized_record(r) for r in data]})

    @routes.post(PHOTO + "/edit")
    @protected
    async def edit(request):
        data = await body(request, 16384)
        item = await pose_edit.edit(await local(request), data, projects.camera)
        return web.json_response(localized_record(item))

    @routes.post(PHOTO + "/joint")
    @protected
    async def joint(request):
        data = await body(request, 4096)
        result = await pose_edit.joint_edit(await local(request), data, projects.camera)
        if data["commit"]:
            return web.json_response(localized_record(result))
        return web.Response(body=result, content_type="application/octet-stream")

    @routes.get(BASE + "photo-data/" + ID + "/{name}")
    @protected
    async def asset(request):
        root = await local(request)
        name = request.match_info["name"]
        folder = pose_edit.resolve(root, request.query.get("rev", "base"))
        if name in ("mesh.bin", "joints.json", "source.png"):
            return web.FileResponse((root if name == "source.png" else folder) / name)
        if not name.endswith(".png"):
            raise web.HTTPNotFound()
        scene, softness = projects.params(request.query, "portrait")
        async with slots:
            png = await asyncio.to_thread(
                render_png, folder, scene, softness, name[:-4]
            )
        return web.Response(body=png, content_type="image/png")

    @routes.get(BASE + "{asset:.*}")
    @protected
    async def editor(request):
        name = request.match_info["asset"]
        if name == "PoseDepth.json":
            return web.FileResponse(ROOT / "example_workflows" / name)
        if name not in PUBLIC:
            raise web.HTTPNotFound()
        return web.FileResponse(ROOT / "assets" / name)
