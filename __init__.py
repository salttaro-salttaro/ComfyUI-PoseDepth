"""PoseDepth for ComfyUI."""

import json

import numpy as np
import torch
from comfy_api.latest import ComfyExtension, io

from . import projects, routes
from .engine.pose.body_guide import draw_guide
from .engine.pose.caption import describe
from .engine.pose.mesh_depth import render
from .engine.pose.messages import translate

WEB_DIRECTORY = "./web"


def tensor(image):
    return torch.from_numpy(np.array(image)).float().div_(255.0).unsqueeze(0)


class PoseDepthEditor(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="PoseDepthEditor",
            has_intermediate_output=True,
            display_name="PoseDepth · Pose Editor",
            category="image/3d",
            search_aliases=["PoseDepth", "白模", "pose", "mannequin", "depth"],
            description="Create a 3D mannequin from a photo of one person or a saved pose. Adjust the pose and camera, then export a depth map or skeleton.",
            inputs=[
                io.String.Input(
                    "project",
                    default="",
                    placeholder="Open the editor or paste a project link",
                    dynamic_prompts=False,
                ),
                io.Image.Input(
                    "image",
                    optional=True,
                    tooltip="Optional single photo. Run once after connecting or changing it.",
                ),
            ],
            outputs=[
                io.Image.Output(
                    display_name="depth",
                    tooltip="Near is bright and far is dark. Use the depth brush to paint white or gray, erase to black, or restore original depth.",
                ),
                io.Image.Output(
                    display_name="pose", tooltip="Body joints without eyes or fingers."
                ),
                io.Mesh.Output(
                    display_name="mesh", tooltip="Mannequin mesh in metres, Y up."
                ),
                io.String.Output(
                    display_name="project",
                    tooltip="Portable snapshot of the current skeleton, framing and depth brush strokes.",
                ),
                io.String.Output(
                    display_name="pose_prompt",
                    tooltip="Pose description from the joints and camera, in the chosen editor language.",
                ),
            ],
        )

    @classmethod
    def execute(cls, project="", image=None):
        try:
            folder, scene, softness, state = projects.resolve(project, image)
            depth, xyz, triangles = render(folder, scene, softness)
            pose = draw_guide(folder, scene)
        except (ValueError, FileNotFoundError) as exc:
            lang = "zh" if isinstance(project, str) and "lang=zh" in project else "en"
            raise ValueError(translate(str(exc), lang)) from exc
        points = xyz[:, [0, 2, 1]].copy()
        points[:, 2] *= -1
        mesh = io.Mesh.Type(
            torch.from_numpy(points)[None],
            torch.from_numpy(triangles.astype(np.int64))[None],
        )
        return io.NodeOutput(
            tensor(depth),
            tensor(pose),
            mesh,
            state,
            describe(json.loads((folder / "points.json").read_text()), scene),
            ui={"pose_depth_project": [state], "pose_depth_requested": [project]},
        )


class PoseDepthExtension(ComfyExtension):
    async def get_node_list(self):
        return [PoseDepthEditor]


async def comfy_entrypoint():
    from server import PromptServer

    routes.register(PromptServer.instance.routes)
    return PoseDepthExtension()
