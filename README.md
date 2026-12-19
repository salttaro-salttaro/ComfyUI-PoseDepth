# ComfyUI-PoseDepth

**English** · [简体中文](README.zh-CN.md) · [Demo workflow](example_workflows/PoseDepth.json) · [Depth brush](#depth-brush) · [Agent setup](AGENTS.md)

PoseDepth turns a single photo into a 3D mannequin you can pose in ComfyUI. Drag any of **16 joint handles**, type a movement in English or Chinese, or combine the two. Move the camera from directly below to directly overhead. Send the depth map or skeleton to your workflow, or download a PNG.

Use the [depth brush](#depth-brush) to erase a leg outline under a loose skirt or paint a wider sleeve. Your edits go straight into the depth map. The mannequin keeps its pose.

| Adjusting the right wrist in Mannequin | Depth map from the same camera |
| --- | --- |
| [![Drag joints enabled with the raised right wrist highlighted in the editor](docs/editor-en.jpg)](docs/editor-en.jpg) | [![Depth preview of the adjusted arm and left hand on the hip](docs/depth-en.jpg)](docs/depth-en.jpg) |

**Already installed with Git?** From the ComfyUI folder, run `git -C custom_nodes/ComfyUI-PoseDepth pull --ff-only`. Restart ComfyUI and reload the browser tab to see the new controls.

## Install and run the demo

You can try the standing pose and depth brush without downloading model weights or setting up an LLM. Use a working ComfyUI installation with the V3 node API and MESH support. The editor and demo workflow were tested with ComfyUI 0.49.3, frontend 1.61.21 and Python 3.13 on Linux.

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

### Try a pose

1. Click **Open pose editor**. It opens in **Mannequin** view. To start with the pose shown above, type “Raise right hand, left hand on hip” and click **Apply pose**. You can also start dragging from the standing pose.
2. Turn on **Drag joints** above **Pose instructions** in the right panel. It starts off. Hover over an orange point to see its name, then drag the raised wrist down and out. The elbow bends with it.
3. Drag empty space to check the arm from the side. Hold **Alt** before dragging a point up to bring it closer to the camera or down to move it away.
4. Switch to **Depth** or **Skeleton** to check the result. In **Depth**, try painting a dot above the hand with the pencil. Click **Apply to node** to update the thumbnail, then run the workflow. The dot should appear only in the depth preview. Save the workflow to keep the pose, camera and strokes.

## Enable photo input

PoseDepth extracts the pose onto a generic body. Your generation workflow controls the person's appearance, clothing, hair and background.

1. Confirm that **Load SAM3D Body Model** and **Run SAM3D Body Prediction** exist in ComfyUI. If either is missing, update the ComfyUI installation that hosts this node.
2. Download [the SAM 3D Body DINOv3 INT8 weights from Comfy-Org](https://huggingface.co/Comfy-Org/sam-3d-body/blob/main/detection/sam_3d_body_dinov3_int8_convrot.safetensors). See the [model card and terms](https://huggingface.co/Comfy-Org/sam-3d-body). Save the file at `ComfyUI/models/detection/sam_3d_body_dinov3_int8_convrot.safetensors`. The plugin contains no model weights.
3. From the plugin folder run `python scripts/check_setup.py --verify-model` using the same interpreter. In portable Windows, append `--verify-model` to the check command above. This also verifies the default file's SHA-256. For a different compatible weight use `--require-estimator` instead. Restart ComfyUI after installation.
4. **Upload** a JPG, PNG or WebP inside the editor, or connect **Load Image → image** and run once. Run again when the connected input changes. Disconnect that input to upload inside the editor. Use a clear photo of one person with visible joints. Large images are scaled proportionally to a maximum long edge of 2048 px for estimation.

For landscape images an optional `models/detection/yolov10m.onnx` detector with `onnxruntime` can find the main person. The default path uses the whole image. The pose estimator runs in a separate process and releases its model on exit. Occluded limbs, crossed hands and unusual camera angles may need adjustment.

## Controls

| Action | Control |
| --- | --- |
| Pose instructions | Left and right refer to the subject. You can use text before or after a manual edit. |
| Drag joints | Move the head, neck, shoulders, elbows, wrists, hips, knees, ankles or toes. Dragging a wrist or ankle bends the elbow or knee while preserving bone lengths. **Show joints** on the left only displays the skeleton. |
| Cancel or undo | Press **Esc** before releasing to cancel a drag. Each completed drag adds one step to **History**. Use **Undo** or **Redo** to revisit it. |
| Orbit and zoom | Drag to orbit, scroll to zoom. Choose orthographic, natural or wide perspective. |
| Pitch | Drag vertically or enter an angle from −90° (directly below) to +90° (directly above). At either limit, use yaw to turn the view. |
| Pan | Right-drag, Shift-drag or drag with the hand tool. Pan X and Pan Y use percentages of the frame. Positive shifts move right and down, even after roll. Fit recenters both. |
| Roll | Use 90° buttons or enter −180° to 180°. Positive angles rotate clockwise. |
| Export | Choose portrait 1536 × 2048 or landscape 2048 × 1562. Softness 0 keeps raw depth edges. Click the node thumbnail to enlarge or download. |
| Language | Select English or 简体中文 in the editor. Apply to store the language for the pose description. |

### Depth brush

Set the pose, camera and output orientation first. Switch to **Depth**, then select the pencil or eraser on the left, or choose a tool at the bottom right. Click for a dot or drag for a stroke.

| Tool | What it does |
| --- | --- |
| **Paint white** | Paint on the subject or the black background. **Depth value** defaults to 255 (pure white). Lower it to paint gray, for example to match a sleeve to the depth of the arm. |
| **Erase** | Paint black (0) to remove an unwanted contour. |
| **Restore** | Brush the original depth back into part of an edit. **Reset depth** clears all strokes for the current framing. |

The example below uses one click above the fingertips with **Brush size** set to 200 px, **Feather** to 40% and **Depth value** to 255.

[![A white dot painted above the fingertips, with the brush controls at the bottom right](docs/brush-en.jpg)](docs/brush-en.jpg)

- Scroll over the image to change brush diameter in output pixels. Set **Feather** to 0 for hard edges or raise it to soften new strokes. **Softness** controls the underlying depth map.
- While a brush is active, use the bottom toolbar or press Ctrl/Cmd+Z to undo and Ctrl/Cmd+Shift+Z to redo. You can undo **Reset depth** too. Press Esc while dragging to cancel that stroke. After releasing, press Esc or click **Done** to return to camera controls.
- Click **Download depth PNG**, or click **Apply to node** and save the workflow. The `depth` image includes your edits. No separate mask connection is needed. The skeleton, mesh and pose description stay unchanged.

**Strokes stay with the current framing.** They use image coordinates. Changing the pose, camera or orientation sets them aside. Return to the same framing in this session to see them again. A link or workflow saves only the current framing and its strokes. Each framing holds up to 128 strokes. Long paths may reach the link length limit sooner. If that happens, previous strokes are preserved.

### Node outputs

| Output | Type | What it contains |
| --- | --- | --- |
| `depth` | IMAGE | Depth map with brush edits applied. Near surfaces are bright and distant surfaces are dark. Unpainted background is black. |
| `pose` | IMAGE | A color-coded body skeleton without eyes or fingers. |
| `mesh` | MESH | The posed mannequin in metres, with Y up. |
| `project` | STRING | A portable snapshot of the current skeleton, camera settings and depth brush strokes. |
| `pose_prompt` | STRING | An optional English or Chinese pose description. The node leaves your own prompts untouched. |

## Hardware and troubleshooting

- **CPU and NVIDIA CUDA** were tested with the default weights. The built-in demo and depth renderer run on the CPU. Photo estimation uses ComfyUI's device by default and retries once on CPU for recognized accelerator errors such as insufficient VRAM. A CPU-only ComfyUI installation can start with `python main.py --cpu`. Make sure there is enough free system RAM.
- **Apple Silicon, AMD and Intel GPUs** depend on PyTorch and ComfyUI support for the specific device and operations. These backends have not been tested here. To run only pose estimation on CPU, create or merge the following into `ComfyUI/user/__pose_depth/settings.json` and restart ComfyUI. Use `"auto"` to restore automatic device selection.

```json
{
  "estimate_device": "cpu"
}
```

- **Drag joints unavailable** can mean the browser lacks WebGL 2. The editor then opens in Depth. The depth brush, text instructions, camera controls and PNG downloads still work.
- **A hand or foot stops short** when the target is out of reach. Rotate the camera and try an Alt-drag to change its distance. Check extreme poses from the side because limbs can intersect the body.
- **Model not found** usually means the wrong Python, ComfyUI root, model filename or directory. The optional `sam_model` setting names a compatible file relative to `models/detection`. If the preview is empty, try **Fit** and confirm you ran once after connecting an image.
- **Pose instruction unavailable** can often be fixed with one of the example buttons. Basic commands run locally. Optionally set `ollama_model` to an installed local model for more phrasing options. This sends movement text to the loopback Ollama service. It does not send photos or rewrite prompts.

## Storage and sharing

Source images used for estimation, edit history and cache stay on the ComfyUI server under `user/__pose_depth/` until removed. A shared link or workflow contains a project ID. Anyone with access to that server and ID can see the saved source and history. Use a trusted network. Editor routes accept localhost and private IPs by default. A custom hostname behind a trusted, authenticated proxy may require `"lan_only": false`.

A saved snapshot can rebuild the current mannequin on a different installation without the photo or history. A connected Load Image node still requires its source file. Disconnect it before sharing a self-contained pose. Inspect all other nodes and embedded metadata before sharing.

Three.js is bundled under [its license](assets/vendor/LICENSE). For setup verification and test commands, see [AGENTS.md](AGENTS.md).
