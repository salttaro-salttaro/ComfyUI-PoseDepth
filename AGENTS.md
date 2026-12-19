# PoseDepth installation for agents

This file describes how to install and validate the ComfyUI custom node from a checkout or an extracted release. The user guides are [English](README.md) and [简体中文](README.zh-CN.md). Follow the user's choices of installation, device and language.

## 1. Locate the running installation

- Identify the ComfyUI code root by `main.py`, `folder_paths.py` and `comfy_api/`. Inspect the running process, launcher or desktop settings to find its Python interpreter, user directory, model search paths and active custom nodes directory. In a portable Windows installation, use `python_embeded\python.exe -s` alongside the ComfyUI folder. In a virtual environment, use that environment's Python.
- In the commands below `python` means this interpreter. Run commands from the plugin folder. With a nonstandard desktop layout, supply the actual paths to the checker. The models directory contains `detection/` and the user directory contains `__pose_depth/`. The checker does not read `extra_model_paths.yaml`.
- Keep one installed copy. Place the plugin at `custom_nodes/ComfyUI-PoseDepth/`, with `__init__.py` directly inside. If a checkout already exists outside ComfyUI, a single directory link is sufficient on systems that support it. Preserve any user changes and existing data when updating.

## 2. Check dependencies and install what is missing

```sh
python -c "import sys; print(sys.executable)"
python scripts/check_setup.py
```

Append `--lang zh` for Chinese output. If path discovery fails, use the equivalent of

```sh
python scripts/check_setup.py --comfy-root "/path/to/ComfyUI" --user-directory "/path/to/user" --models-directory "/path/to/models"
```

Read both demo and photo results. The default exit code covers demo readiness only. Check import failures before changing packages. For a missing OpenCV import, install the plugin requirements into the selected interpreter with `python -m pip install -r requirements.txt`. Reuse an existing working cv2 provider. Preserve the host's PyTorch build, GPU drivers and package constraints. Missing ComfyUI APIs require a compatible host. Recheck after any change.

## 3. Configure only what the user needs

- The bundled demo, motion commands, camera, PNG export, depth and mesh outputs need no model download or language service.
- For photo input check `python scripts/check_setup.py --require-estimator`. The host must supply the SAM3D Body loader, prediction and OpenPose export mappings. Use [Comfy-Org's model page](https://huggingface.co/Comfy-Org/sam-3d-body/blob/main/detection/sam_3d_body_dinov3_int8_convrot.safetensors) and [model terms](https://huggingface.co/Comfy-Org/sam-3d-body) for the default weight. When downloading as part of setup, save to a temporary file, verify the SHA-256 below, then move it to `models/detection/sam_3d_body_dinov3_int8_convrot.safetensors`. Reuse matching files.
- The expected SHA-256 is `ba8d4c34a81bc072b3f53db5241074d370b26e3b72ae793630be5344efd28934`. Run `python scripts/check_setup.py --verify-model` for this file. For a custom compatible weight, set `sam_model` relative to `models/detection` and check with `--require-estimator` plus the supplier's checksum.
- Default `estimate_device` is `auto`. If the user wants CPU estimation only, or an accelerator has incompatible operators, merge `{"estimate_device":"cpu"}` into `user/__pose_depth/settings.json` with UTF-8 JSON. Preserve other keys. A CPU-only host may need the ComfyUI startup flag `--cpu`. Model loading happens in a separate process. A detected accelerator is not proof of successful model inference.
- The optional landscape detector and Ollama are unnecessary for normal setup. Leave them disabled unless needed. Manual generation prompts remain under user control.

## 4. Verify the installation

1. Check for active jobs and preserve work before restarting the correct ComfyUI instance. Reload the entire browser tab. Verify that `GET /api/object_info/PoseDepthEditor` returns this node and `GET /api/pose_depth/editor/editor.html` returns the editor. Use the actual local ComfyUI origin. The default editor access policy accepts localhost and private IP addresses.
2. Run [the sample workflow](example_workflows/PoseDepth.json) with the default standing pose. Compare both previews with the screenshot below. Open the editor, switch between English and Chinese and apply “Raise right hand” or “举起右手”.
   - With WebGL 2, check that **Mannequin** opens with **Drag joints** off. Enable it, drag the raised wrist, and check that releasing the mouse adds one history entry. Cancel a second drag with Esc. Without WebGL 2, use Depth and text instructions.
   - Try pitch at −90° and +90°, then return to 0°. Roll by −23° and set Pan X to +12.5% and Pan Y to −6.25%. Apply to the node and reopen it. The pose and both offsets should persist with dragging off. Verify the portrait PNG is 1536 × 2048 and matches the preview. Fit should recenter the subject.
   - In **Depth**, use **Paint white** to add a dot on the black background. Erase part of the dot, try **Restore**, then undo the last stroke. Apply the edits, save and reopen the workflow. Check that the downloaded PNG, node thumbnail and queued depth preview agree, and the skeleton is unchanged. See the [depth brush example](README.md#depth-brush).
3. When photo estimation was requested, test a permitted single-person image with Load Image connected to `image`. Run once, change the framing and run again. Confirm the second run reuses the pose. Keep test photos and private workflows out of the repository. If no input image is available, report the model checks and demo separately from unverified photo inference.
4. Report the selected installation path, interpreter, check results, device tested and unresolved issues. Give the user the working local editor link. Keep setup local unless they request publishing.

### Visual checks

The unedited demo should show depth on the left and the skeleton on the right. The depth map should match the node thumbnail. Check the five outputs in order against the table in the README.

[![Default standing pose with depth and skeleton previews](docs/workflow-en.jpg)](docs/workflow-en.jpg)

The separate example below uses “Raise right hand, left hand on hip” followed by a manual drag of the right wrist. The camera has a −6° roll and a 4% pan to the right. Compare the raised hand and feet against the frame edges in both views. For the offsets in step 2, use the actual editor framing as the reference.

| Edited mannequin | Matching depth preview |
| --- | --- |
| [![Right hand raised and left hand on hip](docs/editor-en.jpg)](docs/editor-en.jpg) | [![Depth view of the same pose and framing](docs/depth-en.jpg)](docs/depth-en.jpg) |

## Development checks

Run in the plugin directory with the ComfyUI Python environment. The tests use temporary projects and synthetic poses. For a checkout outside the standard directory structure, include the ComfyUI code root on PYTHONPATH.

```sh
python -m unittest discover -s tests
python scripts/check_setup.py
```

The project stores the camera, pose and language in one snapshot. When changing a camera parameter, verify the editor, the node preview request, the serialized workflow, all PNG exports and the queued node output together. Keep node ID, output order and saved project compatibility stable. Release archives should contain the plugin folder and the bundled Three.js license. Exclude local settings, caches, user files, model weights and Git metadata.
