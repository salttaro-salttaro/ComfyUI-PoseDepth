"""Read-only PoseDepth checks. Run this with ComfyUI's Python interpreter."""

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys
import warnings

MODEL = "sam_3d_body_dinov3_int8_convrot.safetensors"
SHA256 = "ba8d4c34a81bc072b3f53db5241074d370b26e3b72ae793630be5344efd28934"
CORE = {
    "main.py": (),
    "server.py": ("class PromptServer",),
    "folder_paths.py": ("get_system_user_directory",),
    "comfy_api/latest/__init__.py": ("ComfyExtension",),
    "comfy_api/latest/_io.py": ("class Mesh(", "has_intermediate_output"),
}
PHOTO = {
    "comfy_extras/nodes_sam3d_body.py": ("SAM3DBody_Loader", "SAM3DBody_Predict"),
    "comfy_extras/sam3d_body/export/glb_shared.py": (
        "OPENPOSE18_TO_MHR70",
        "OPENPOSE_HAND21_TO_MHR70_L",
        "OPENPOSE_HAND21_TO_MHR70_R",
    ),
    "comfy/ldm/sam3d_body/model/model.py": ("SAM3DBody",),
}


def find_comfy(plugin):
    for base in (plugin.parent, plugin.parent.parent, Path.cwd()):
        for root in (base, base / "ComfyUI"):
            if (root / "folder_paths.py").is_file() and (root / "main.py").is_file():
                return root
    return None


def missing_api(root, files):
    # Importing ComfyUI can parse arguments, initialize the GPU or create folders.
    for path, symbols in files.items():
        try:
            source = (root / path).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            yield path
            continue
        for symbol in symbols:
            if symbol not in source:
                yield f"{path} ({symbol})"


def devices(torch):
    backends = []
    for name in ("cuda", "xpu", "mps", "npu", "mlu"):
        api = getattr(torch.backends if name == "mps" else torch, name, None)
        try:
            if api and api.is_available():
                rocm = name == "cuda" and getattr(torch.version, "hip", None)
                backends.append("ROCm" if rocm else name.upper())
        except (AttributeError, RuntimeError, OSError):
            continue
    return backends + ["CPU"]


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def arguments(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    args, _ = parser.parse_known_args(argv)

    def t(en, zh):
        return zh if args.lang == "zh" else en

    parser.description = t(
        "Check PoseDepth locally. No downloads or inference.",
        "在本机检查 PoseDepth，不下载文件或运行推理。",
    )
    parser.add_argument(
        "-h", "--help", action="help", help=t("Show this message", "显示帮助")
    )
    parser.add_argument(
        "--comfy-root",
        type=Path,
        help=t("Folder containing main.py", "main.py 所在的目录"),
    )
    parser.add_argument(
        "--user-directory",
        type=Path,
        help=t("Override ComfyUI/user", "指定 ComfyUI 的 user 目录"),
    )
    parser.add_argument(
        "--models-directory",
        type=Path,
        help=t("Override ComfyUI/models", "指定 ComfyUI 的 models 目录"),
    )
    parser.add_argument(
        "--require-estimator",
        action="store_true",
        help=t("Require photo dependencies too", "同时要求照片估姿依赖完整"),
    )
    parser.add_argument(
        "--verify-model",
        action="store_true",
        help=t(
            "Require photo dependencies and verify the default model SHA-256",
            "同时要求照片估姿依赖完整，并校验默认模型的 SHA-256",
        ),
    )
    return parser.parse_args(argv), t, parser.description


def check_model(path, verify, t):
    print(f"SAM 3D Body  {path}")
    try:
        if not path.is_file():
            return t("Model file missing.", "模型文件缺失。")
        with path.open("rb") as stream:
            header = stream.read(128)
        if len(header) < 128 or header.startswith(b"version https://git-lfs."):
            return t(
                "Incomplete download or Git LFS pointer.",
                "下载不完整或仅有 Git LFS 指针。",
            )
        if verify:
            actual = digest(path)
            print(f"SHA-256  {actual}")
            if actual != SHA256:
                return t(
                    "Checksum differs from the default model.", "校验值与默认模型不符。"
                )
    except (OSError, ValueError) as exc:
        return str(exc)


def main(argv=None):
    args, t, description = arguments(argv)
    print(f"Python {sys.version.split()[0]}  {sys.executable}")
    print(description)
    plugin = Path(__file__).absolute().parents[1]
    root = args.comfy_root or find_comfy(plugin) or find_comfy(plugin.resolve())
    if not root:
        print(
            t(
                "Cannot locate ComfyUI. Set --comfy-root to the folder containing main.py.",
                "未找到 ComfyUI。请用 --comfy-root 指定 main.py 所在的目录。",
            )
        )
        return 1
    root = root.expanduser().resolve()
    settings = (
        (args.user_directory or root / "user").expanduser()
        / "__pose_depth"
        / "settings.json"
    )
    detection = (args.models_directory or root / "models").expanduser() / "detection"
    print(f"ComfyUI  {root}")
    demo = list(missing_api(root, CORE))
    photo = list(missing_api(root, PHOTO))
    if demo or photo:
        print(
            t(
                "Missing ComfyUI files or APIs. Check the path and update ComfyUI as needed.",
                "缺少 ComfyUI 文件或接口。请检查路径，必要时更新 ComfyUI。",
            )
        )
    if sys.version_info < (3, 10):
        demo.append("Python >= 3.10")
    options = {}
    try:
        if settings.exists():
            options = json.loads(settings.read_text(encoding="utf-8"))
            if not isinstance(options, dict):
                raise ValueError(t("Expected a JSON object", "需要 JSON 对象"))
            print(f"settings  {settings}")
        else:
            print(t("Defaults", "使用默认设置"), f" ({settings})")
    except (ValueError, OSError) as exc:
        demo.append(f"{settings} ({exc})")
        options = {}

    for group, names in (
        (demo, ("numpy", "PIL.Image", "cv2", "aiohttp", "torch")),
        (photo, ("safetensors", "scipy.signal", "tqdm", "typing_extensions")),
    ):
        for name in names:
            try:
                mod = importlib.import_module(name)
                if name == "torch":
                    print(f"PyTorch {mod.__version__}  {', '.join(devices(mod))}")
            except Exception as exc:
                # A native library may be present but fail to load.
                group.append(f"{name} ({exc})")
    device = options.get("estimate_device", "auto")
    print(f"estimate_device = {device}")
    if device not in ("auto", "cpu"):
        photo.append(
            t(
                "Use auto or cpu for estimate_device.",
                "请将 estimate_device 设为 auto 或 cpu。",
            )
        )
    model = options.get("sam_model", MODEL)
    if (
        not isinstance(model, str)
        or not model
        or Path(model).is_absolute()
        or ".." in Path(model).parts
    ):
        photo.append(
            t(
                "Set sam_model to a filename under models/detection.",
                "sam_model 应为 models/detection 下的文件名。",
            )
        )
    else:
        issue = check_model(detection / model, args.verify_model, t)
        if issue:
            photo.append(issue)

    for label, errors in (
        (t("Demo requirements", "示例依赖"), demo),
        (t("Additional photo requirements", "照片估姿附加依赖"), photo),
    ):
        status = t("Check", "请检查") if errors else t("OK", "通过")
        print(f"[{status}] {label}")
        for issue in errors:
            print(f"  - {issue}")
    if demo:
        print(
            t(
                "Use ComfyUI's Python with the plugin requirements installed.",
                "请使用已安装插件依赖的 ComfyUI Python 环境。",
            )
        )
    elif photo:
        print(
            t(
                "You can open the demo without photo estimation.",
                "可以先打开示例，无需照片估姿。",
            )
        )
    return int(bool(demo or (photo and (args.require_estimator or args.verify_model))))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    warnings.filterwarnings("ignore", "The pynvml package is deprecated", FutureWarning)
    raise SystemExit(main())
