"""Deployment settings live in ComfyUI's private user storage, outside the plugin."""

import json
from pathlib import Path

import folder_paths

HOME = Path(folder_paths.get_system_user_directory("pose_depth"))
PROJECTS = HOME / "projects"
settings_file = HOME / "settings.json"
SETTINGS = (
    json.loads(settings_file.read_text("utf-8")) if settings_file.is_file() else {}
)
SAM = SETTINGS.get("sam_model", "sam_3d_body_dinov3_int8_convrot.safetensors")
