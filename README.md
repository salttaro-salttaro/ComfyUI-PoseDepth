# ComfyUI-PoseDepth

**English** · [简体中文](README.zh-CN.md) · [Demo workflow](example_workflows/PoseDepth.json) · [Agent setup](AGENTS.md)

PoseDepth turns a single photo into an editable 3D mannequin. Pose it, move the camera, and use the depth map in any ComfyUI workflow that accepts an IMAGE. You can also download a PNG directly. The mannequin uses a generic body. It captures a pose and leaves clothing, hair, identity and background to your own workflow.

| Edited mannequin | Depth map from the same camera |
| --- | --- |
| [![Mannequin with the right hand raised and the left hand on the hip](docs/editor-en.jpg)](docs/editor-en.jpg) | [![Depth preview with the same pose, tilt and 4% pan to the right](docs/depth-en.jpg)](docs/depth-en.jpg) |

## Install and run the demo

The included standing pose works without model weights, a diffusion checkpoint or an LLM. Use a working ComfyUI installation with the V3 node API and MESH support. Tested with ComfyUI 0.47.3, frontend 1.59.15 and Python 3.13 on Linux.

Choose the commands for your installation below. Use the **same Python that runs ComfyUI**. If OpenCV is already installed, run the setup check first. You can skip the pip command if the demo dependencies pass.

**If you don't have Git**, [download the ZIP](https://github.com/salttaro-salttaro/ComfyUI-PoseDepth/archive/refs/heads/main.zip). Rename the extracted `ComfyUI-PoseDepth-main` folder to `ComfyUI-PoseDepth` and place it in `ComfyUI/custom_nodes/`. Verify the path `ComfyUI/custom_nodes/ComfyUI-PoseDepth/__init__.py`, then skip the `git clone` line below.

### Standard install or virtual environment

Open a terminal in the ComfyUI root folder containing `main.py` and activate ComfyUI's Python environment.

```sh
git clone https://github.com/salttaro-salttaro/ComfyUI-PoseDepth.git custom_nodes/ComfyUI-PoseDepth
cd custom_nodes/ComfyUI-PoseDepth
python -m pip install -r requirements.txt
python scripts/check_setup.py
```

### Windows portable

Open PowerShell in the portable root, alongside `python_embeded` and `ComfyUI`.

```powershell
git clone https://github.com/salttaro-salttaro/ComfyUI-PoseDepth.git .\ComfyUI\custom_nodes\ComfyUI-PoseDepth
.\python_embeded\python.exe -s -m pip install -r .\ComfyUI\custom_nodes\ComfyUI-PoseDepth\requirements.txt
.\python_embeded\python.exe -s .\ComfyUI\custom_nodes\ComfyUI-PoseDepth\scripts\check_setup.py
```

For a desktop installation, use its managed environment and active custom nodes folder. If the code, user data and models live in different locations, pass `--comfy-root` (the folder containing main.py), `--user-directory` and `--models-directory` to the checker. It checks local files and imports. It does not parse extra_model_paths.yaml, install packages or run inference.

### Check the demo workflow

Restart ComfyUI, reload the browser and search for **PoseDepth**. Drag [PoseDepth.json](example_workflows/PoseDepth.json) onto the canvas and run it with the default standing pose. The two built-in Preview Image nodes show **depth** on the left and **skeleton** on the right. Compare the depth preview with the thumbnail on the PoseDepth node.

[![PoseDepth connected to depth and skeleton previews for the standing pose](docs/workflow-en.jpg)](docs/workflow-en.jpg)

Click **Open pose editor**. Try “Raise right hand, left hand on hip”, click **Apply pose**, then right-drag the mannequin. Select **Depth** to check the result. **Apply to node** updates the preview. Run the workflow to send the images downstream. Save the workflow to keep the pose.

## Enable photo input

1. Confirm that **Load SAM3D Body Model** and **Run SAM3D Body Prediction** exist in ComfyUI. If either is missing, update the ComfyUI installation that hosts this node.
2. Download [the SAM 3D Body DINOv3 INT8 weights from Comfy-Org](https://huggingface.co/Comfy-Org/sam-3d-body/blob/main/detection/sam_3d_body_dinov3_int8_convrot.safetensors). See the [model card and terms](https://huggingface.co/Comfy-Org/sam-3d-body). Save the file at `ComfyUI/models/detection/sam_3d_body_dinov3_int8_convrot.safetensors`. The plugin contains no model weights.
3. From the plugin folder run `python scripts/check_setup.py --verify-model` using the same interpreter. In portable Windows, append `--verify-model` to the check command above. This also verifies the default file's SHA-256. For a different compatible weight use `--require-estimator` instead. Restart ComfyUI after installation.
4. **Upload** a JPG, PNG or WebP inside the editor, or connect **Load Image → image** and run once. Run again when the connected input changes. Disconnect that input to upload inside the editor. Use a clear photo of one person with visible joints. Large images are scaled proportionally to a maximum long edge of 2048 px for estimation.

For landscape images an optional `models/detection/yolov10m.onnx` detector with `onnxruntime` can find the main person. The default path uses the whole image. The pose estimator runs in a separate process and releases its model on exit. Occluded limbs, crossed hands and unusual camera angles may need adjustment.

## Controls

| Action | Control |
| --- | --- |
| Change pose | Type English or Chinese movement instructions. Left and right refer to the subject. Undo and redo use the edit history. |
| Orbit and zoom | Drag to orbit, scroll to zoom. Choose orthographic, natural or wide perspective. |
| Pan | Right-drag, Shift-drag or drag with the hand tool. Pan X and Pan Y use percentages of the frame. Positive shifts move right and down, even after roll. Fit recenters both. |
| Roll | Use 90° buttons or enter −180° to 180°. Positive angles rotate clockwise. |
| Export | Choose portrait 1536 × 2048 or landscape 2048 × 1562. Softness 0 keeps raw depth edges. Click the node thumbnail to enlarge or download. |
| Language | Select English or 简体中文 in the editor. Apply to store the language for the pose description. |

### Node outputs

| Output | Type | What it contains |
| --- | --- | --- |
| `depth` | IMAGE | Near surfaces are bright and distant surfaces are dark. The background is black. |
| `pose` | IMAGE | A color-coded body skeleton without eyes or fingers. |
| `mesh` | MESH | The posed mannequin in metres, with Y up. |
| `project` | STRING | A portable snapshot of the current skeleton and camera settings. |
| `pose_prompt` | STRING | An optional English or Chinese pose description. The node leaves your own prompts untouched. |

## Hardware and troubleshooting

- **CPU and NVIDIA CUDA** were tested with the default weights. The built-in demo and depth renderer run on the CPU. Photo estimation uses ComfyUI's device by default and retries once on CPU for recognized accelerator errors such as insufficient VRAM. A CPU-only ComfyUI installation can start with `python main.py --cpu`. Make sure there is enough free system RAM.
- **Apple Silicon, AMD and Intel GPUs** depend on PyTorch and ComfyUI support for the specific device and operations. These backends have not been tested here. To run only pose estimation on CPU, create or merge the following into `ComfyUI/user/__pose_depth/settings.json` and restart ComfyUI. Use `"auto"` to restore automatic device selection.

```json
{
  "estimate_device": "cpu"
}
```

- **No WebGL 2** on the client opens the CPU-rendered depth view automatically. You can still edit poses, adjust the camera and download PNGs.
- **Model not found** usually means the wrong Python, ComfyUI root, model filename or directory. The optional `sam_model` setting names a compatible file relative to `models/detection`. If the preview is empty, try **Fit** and confirm you ran once after connecting an image.
- **Pose instruction unavailable** can often be fixed with one of the example buttons. Basic commands run locally. Optionally set `ollama_model` to an installed local model for more phrasing options. This sends movement text to the loopback Ollama service. It does not send photos or rewrite prompts.

## Storage and sharing

Source images used for estimation, edit history and cache stay on the ComfyUI server under `user/__pose_depth/` until removed. A shared link or workflow contains a project ID. Anyone with access to that server and ID can see the saved source and history. Use a trusted network. Editor routes accept localhost and private IPs by default. A custom hostname behind a trusted, authenticated proxy may require `"lan_only": false`.

A saved snapshot can rebuild the current mannequin on a different installation without the photo or history. A connected Load Image node still requires its source file. Disconnect it before sharing a self-contained pose. Inspect all other nodes and embedded metadata before sharing.

Three.js is bundled under [its license](assets/vendor/LICENSE). For setup verification and test commands, see [AGENTS.md](AGENTS.md).
