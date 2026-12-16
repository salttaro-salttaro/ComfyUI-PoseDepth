# ComfyUI-PoseDepth

[English](README.md) · **简体中文** · [示例工作流](example_workflows/PoseDepth.json) · [Agent 安装指南](AGENTS.md)

用一张单人照片提取姿势，在通用三维白模上调整动作、镜头和构图，再把深度图交给 ComfyUI 的下游节点，或者直接下载 PNG。白模只保留姿势，人物长相、衣服、头发和背景由你的工作流决定。

| 调整姿势后的白模 | 同一机位的深度图 |
| --- | --- |
| [![白模举起右手，左手叉腰](docs/editor-zh.jpg)](docs/editor-zh.jpg) | [![深度图保留相同的姿势、倾角和向右平移 4% 的构图](docs/depth-zh.jpg)](docs/depth-zh.jpg) |

## 安装和第一次运行

**不下载模型也可以先体验白模和深度导出。** 自带示例使用程序生成的站姿。请使用已能正常启动、支持 V3 节点和 MESH 类型的 ComfyUI。本次测试环境为 Linux、ComfyUI 0.47.3、前端 1.59.15 和 Python 3.13。

按安装方式选择下面的一组命令，使用**启动 ComfyUI 的同一个 Python**。如果已有可用的 OpenCV，可先运行检查脚本。示例依赖齐全时可以跳过 pip 安装。

**没有安装 Git** 也可以[下载 ZIP](https://github.com/salttaro-salttaro/ComfyUI-PoseDepth/archive/refs/heads/main.zip)。将解压出的 `ComfyUI-PoseDepth-main` 文件夹改名为 `ComfyUI-PoseDepth`，放入 `ComfyUI/custom_nodes/`。确认文件路径为 `ComfyUI/custom_nodes/ComfyUI-PoseDepth/__init__.py`，然后跳过下面的 `git clone` 那一行。

### 常规安装或虚拟环境

在包含 `main.py` 的 ComfyUI 根目录打开终端，激活 ComfyUI 使用的 Python 环境后运行

```sh
git clone https://github.com/salttaro-salttaro/ComfyUI-PoseDepth.git custom_nodes/ComfyUI-PoseDepth
cd custom_nodes/ComfyUI-PoseDepth
python -m pip install -r requirements.txt
python scripts/check_setup.py --lang zh
```

### Windows 便携版

在同时包含 `python_embeded` 和 `ComfyUI` 的便携版根目录打开 PowerShell，运行

```powershell
git clone https://github.com/salttaro-salttaro/ComfyUI-PoseDepth.git .\ComfyUI\custom_nodes\ComfyUI-PoseDepth
.\python_embeded\python.exe -s -m pip install -r .\ComfyUI\custom_nodes\ComfyUI-PoseDepth\requirements.txt
.\python_embeded\python.exe -s .\ComfyUI\custom_nodes\ComfyUI-PoseDepth\scripts\check_setup.py --lang zh
```

桌面版请使用它管理的 Python 环境和实际加载的自定义节点目录。代码、用户数据、模型分开放置时，可给检查脚本传入 `--comfy-root`（含 main.py 的目录）、`--user-directory` 和 `--models-directory`。脚本只检查本地文件和库，不自动读取 extra_model_paths.yaml、不安装软件，也不运行模型。

### 检查示例工作流

重启 ComfyUI，刷新整个页面，搜索 **PoseDepth**。将 [PoseDepth.json](example_workflows/PoseDepth.json) 拖入画布，先用默认站姿运行一次。两个内置的图片预览节点分别显示**深度图**（左）和**骨架图**（右）。左侧深度图应与 PoseDepth 节点上的缩略图一致。

[![PoseDepth 连接两个预览节点，展示默认站姿的深度图和骨架图](docs/workflow-zh.jpg)](docs/workflow-zh.jpg)

点击「打开白模编辑器」，在右上角切换到「简体中文」。输入「举起右手，左手叉腰」，点「应用动作」，再用右键拖动人物。切到「深度图」查看效果，点「应用到节点」更新缩略图，运行工作流后将图片送给下游。保存工作流可保留当前构图和动作。

## 启用照片估姿

1. 确认 ComfyUI 中可以搜索到 **Load SAM3D Body Model** 和 **Run SAM3D Body Prediction**。缺少时请更新正在使用的 ComfyUI。
2. 从 [Comfy-Org 下载 SAM 3D Body DINOv3 INT8 权重](https://huggingface.co/Comfy-Org/sam-3d-body/blob/main/detection/sam_3d_body_dinov3_int8_convrot.safetensors)，参阅[模型说明及使用条款](https://huggingface.co/Comfy-Org/sam-3d-body)。将文件放到 `ComfyUI/models/detection/sam_3d_body_dinov3_int8_convrot.safetensors`。插件包不包含模型。
3. 在插件目录运行 `python scripts/check_setup.py --lang zh --verify-model`。Windows 便携版在上面的检查命令末尾加 `--verify-model` 即可。脚本会核对默认权重的 SHA-256。自定义兼容权重请改用 `--require-estimator`。安装完成后重启 ComfyUI。
4. 在编辑器里上传、拖入或粘贴 JPG、PNG、WebP。也可以连接 **Load Image → image**，先运行一次再打开编辑器。上游换图后需要重新运行。想在编辑器内自行上传，请先断开 image。建议用关节清楚的单人全身图。大图估姿前按比例缩小，长边最多 2048 像素。

横图默认使用完整画面。可选安装 `onnxruntime` 并放置 `models/detection/yolov10m.onnx` 来辅助定位主要人物。估姿在独立进程中执行，完成后释放模型。遮挡、交叠的手脚或夸张视角可能需要手动调整。

## 操作

| 目标 | 方法 |
| --- | --- |
| 改动作 | 输入中英文动作指令，左右以人物自身为准。可从编辑历史撤销、重做。 |
| 转动机位、缩放 | 左键拖动环绕，滚轮缩放。支持正交、自然透视和广角。 |
| 左右或上下平移 | 右键拖动、按住 Shift 拖动，或使用手形工具。横向和纵向平移按画幅宽、高的百分比计算，正值向右、向下。画面旋转后仍跟随屏幕方向。「适应画框」会回中。 |
| 顺逆时针旋转 | 点击 90° 按钮或输入 −180° 至 180°，正值为顺时针。 |
| 导出 | 竖幅 1536 × 2048，横幅 2048 × 1562。轮廓柔化为 0 时保留原始深度边缘。点击节点缩略图可放大和下载。 |
| 切换语言 | 在编辑器右上角选择 English 或简体中文。「应用到节点」会保存姿势描述的语言。 |

### 节点输出

| 输出 | 类型 | 内容 |
| --- | --- | --- |
| `depth` | IMAGE | 近白远暗、背景全黑的几何深度图。 |
| `pose` | IMAGE | 彩色身体骨架图，省略眼睛和手指。 |
| `mesh` | MESH | 当前姿势的白模网格，Y 轴向上，单位为米。 |
| `project` | STRING | 当前骨架与相机参数的可移植快照。 |
| `pose_prompt` | STRING | 可选的中英文姿势描述，供手动编写提示词时参考。 |

## 硬件与排错

- **CPU 和 NVIDIA CUDA** 已实测默认模型。示例和深度渲染走 CPU。照片估姿默认跟随 ComfyUI 的设备，遇到可识别的显存不足等加速设备错误时会在 CPU 上重试一次。纯 CPU 环境可用 `python main.py --cpu` 启动 ComfyUI，请留出足够的系统内存。
- **Apple Silicon、AMD 和 Intel 显卡** 的加速能力取决于 PyTorch、ComfyUI 和硬件对相关算子的支持，本次未实机验证。如果只想让估姿走 CPU，请在 `ComfyUI/user/__pose_depth/settings.json` 新建或合并以下配置后重启服务。改回 `"auto"` 可恢复自动选择。

```json
{
  "estimate_device": "cpu"
}
```

- **浏览器没有 WebGL 2** 时自动进入服务器渲染的深度视图，仍可调整动作和相机、预览及下载 PNG。
- **找不到模型或预览空白** 时，检查 Python、ComfyUI 根目录、模型文件名和路径。可在设置里用 `sam_model` 指定相对于 `models/detection` 的兼容权重文件名。白模移出画面时点「适应画框」。刚连接图片时需要先运行一次。
- **动作无法识别** 时，先尝试示例按钮中的短指令。内置规则支持常用动作。可选设置 `ollama_model` 为本机已安装的模型，扩展对动作指令的理解。仅将动作文字发送到本机 Ollama 回环地址，不发送照片，不改写提示词。

## 存储与分享

估姿所用的图片、编辑历史和缓存存放在 ComfyUI 服务器的 `user/__pose_depth/`，不会自动清理。链接或工作流包含项目编号。能访问同一服务器且持有编号的人可查看源图和历史，请在可信网络中使用。编辑器默认接受本机和私网 IP 访问。使用自定义域名时，若已配置可信且带认证的反向代理，可按需设置 `"lan_only": false`。

保存进工作流的快照可在其他机器上重建当前白模，不包含照片或完整历史。已连接的 Load Image 仍需要对应文件。分享独立姿势前建议断开图片输入，并检查其他节点的文本、文件名和图片元数据。

内置 Three.js 的许可见 [vendor/LICENSE](assets/vendor/LICENSE)。安装验收及自动化测试步骤见 [AGENTS.md](AGENTS.md)。
