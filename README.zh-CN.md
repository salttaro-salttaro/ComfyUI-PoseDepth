# ComfyUI-PoseDepth

[English](README.md) · **简体中文** · [示例工作流](example_workflows/PoseDepth.json) · [深度笔刷](#深度笔刷) · [Agent 安装指南](AGENTS.md)

PoseDepth 能从一张单人照片提取姿势，在 ComfyUI 里生成可编辑的三维白模。你可以用鼠标拖动 **16 个关节点**，也可以先用中英文指令摆出大致动作，再用鼠标微调。相机能从正下方仰拍转到正上方俯拍。调整好构图后，把深度图或骨架图交给下游节点，或直接下载 PNG。

想给蓬松的裙摆留点空间，可以用[深度笔刷](#深度笔刷)擦掉裙摆下的部分腿部轮廓。想把袖口画宽一点，也可以沿手臂补一笔灰色。笔迹直接写入深度图，白模姿势保持不变。

| 在白模上调整右手腕 | 同一机位的深度图 |
| --- | --- |
| [![打开「拖动关节」后，白模举起的右手腕高亮显示](docs/editor-zh.jpg)](docs/editor-zh.jpg) | [![调整右臂后的深度图，左手仍然叉腰](docs/depth-zh.jpg)](docs/depth-zh.jpg) |

**已用 Git 安装的用户**可以在 ComfyUI 根目录运行 `git -C custom_nodes/ComfyUI-PoseDepth pull --ff-only`。更新后重启 ComfyUI，再刷新浏览器页面即可看到新控件。

## 安装和第一次运行

**无需下载模型或配置大语言模型，就能用自带站姿体验白模和深度笔刷。** 请使用已能正常启动、支持 V3 节点和 MESH 类型的 ComfyUI。编辑器和示例工作流的测试环境为 Linux、ComfyUI 0.49.3、前端 1.61.21 和 Python 3.13。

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

### 试着摆一个动作

1. 点击「打开白模编辑器」，默认进入「白模」视图。右上角可切换到「简体中文」。想试试上图的动作，可以输入「举起右手，左手叉腰」，点击「应用动作」。也可以直接从默认站姿开始拖动。
2. 在右侧「用文字调整姿势」上方打开**「拖动关节」**，这个开关默认关闭。鼠标悬停在橙色圆点上可以看到关节名。把举起的手腕往外、往下拖，手肘会跟着弯曲。
3. 拖动空白处转到侧面，检查手臂的位置。需要调整远近时，先按住 **Alt**，再向上拖动关节拉近，向下拖动推远。
4. 切到「深度图」或「骨架图」检查结果。在「深度图」里，试着用铅笔在指尖上方点一下。点击「应用到节点」更新缩略图，再运行工作流。白点应只出现在深度图里。保存工作流即可保留动作、构图和笔迹。

## 启用照片估姿

PoseDepth 从照片中提取姿势，套用到通用体型的白模上。人物长相、服装、发型和背景由你的生成工作流决定。

1. 确认 ComfyUI 中可以搜索到 **Load SAM3D Body Model** 和 **Run SAM3D Body Prediction**。缺少时请更新正在使用的 ComfyUI。
2. 从 [Comfy-Org 下载 SAM 3D Body DINOv3 INT8 权重](https://huggingface.co/Comfy-Org/sam-3d-body/blob/main/detection/sam_3d_body_dinov3_int8_convrot.safetensors)，参阅[模型说明及使用条款](https://huggingface.co/Comfy-Org/sam-3d-body)。将文件放到 `ComfyUI/models/detection/sam_3d_body_dinov3_int8_convrot.safetensors`。插件包不包含模型。
3. 在插件目录运行 `python scripts/check_setup.py --lang zh --verify-model`。Windows 便携版在上面的检查命令末尾加 `--verify-model` 即可。脚本会核对默认权重的 SHA-256。自定义兼容权重请改用 `--require-estimator`。安装完成后重启 ComfyUI。
4. 在编辑器里上传、拖入或粘贴 JPG、PNG、WebP。也可以连接 **Load Image → image**，先运行一次再打开编辑器。上游换图后需要重新运行。想在编辑器内自行上传，请先断开 image。建议用关节清楚的单人全身图。大图估姿前按比例缩小，长边最多 2048 像素。

横图默认使用完整画面。可选安装 `onnxruntime` 并放置 `models/detection/yolov10m.onnx` 来辅助定位主要人物。估姿在独立进程中执行，完成后释放模型。遮挡、交叠的手脚或夸张视角可能需要手动调整。

## 操作

| 目标 | 方法 |
| --- | --- |
| 用文字调整姿势 | 左右以人物自身为准。文字指令和鼠标拖动可以交替使用。 |
| 拖动关节 | 可调整头、颈，以及两侧的肩、肘、手腕、髋、膝、脚踝和脚尖。拖手腕或脚踝时，肘或膝会跟着弯曲，骨长保持不变。左侧的「标出关节」只用于查看骨架。 |
| 取消与撤销 | 松手前按 **Esc** 可取消本次拖动。松手后记为一步，可在「编辑历史」里撤销或重做。 |
| 转动机位、缩放 | 左键拖动环绕，滚轮缩放。支持正交、自然透视和广角。 |
| 俯仰角 | 上下拖动或输入 −90° 至 +90°。−90° 从正下方仰拍，+90° 从正上方俯拍。两端都能用方位角转动视图。 |
| 左右或上下平移 | 右键拖动、按住 Shift 拖动，或使用手形工具。横向和纵向平移按画幅宽、高的百分比计算，正值向右、向下。画面旋转后仍跟随屏幕方向。「适应画框」会回中。 |
| 顺逆时针旋转 | 点击 90° 按钮或输入 −180° 至 180°，正值为顺时针。 |
| 导出 | 竖幅 1536 × 2048，横幅 2048 × 1562。轮廓柔化为 0 时保留原始深度边缘。点击节点缩略图可放大和下载。 |
| 切换语言 | 在编辑器右上角选择 English 或简体中文。「应用到节点」会保存姿势描述的语言。 |

### 深度笔刷

先定好姿势、机位和横竖画幅，再切到 **深度图**。点画布左侧的铅笔或橡皮擦，也可以在右下角选工具。单击画一个点，按住拖动就能连续涂抹。

| 工具 | 用法 |
| --- | --- |
| **补白** | 可以在黑色背景或人物上画。**深度值** 默认为 255（纯白），调低可以画灰色。例如，补袖口时可选接近手臂的灰度。 |
| **局部擦除** | 把不需要的轮廓擦成黑色，深度值为 0。 |
| **恢复笔刷** | 把涂过的局部恢复为原始深度。点 **全部还原** 可清空当前构图的笔迹。 |

下图在指尖上方点了一笔。**笔刷大小** 为 200 px，**边缘羽化** 为 40%，**深度值** 为 255。

[![用铅笔在指尖上方补一个白色圆点，右下角可调笔刷参数](docs/brush-zh.jpg)](docs/brush-zh.jpg)

- 在画布上滚动滚轮可调笔刷直径，单位是输出图像的像素。**边缘羽化** 设为 0 可以画硬边，调高后新笔迹会柔和过渡。**轮廓柔化** 控制原始深度图的边缘。
- 笔刷开启时，可用底栏按钮或 Ctrl/Cmd+Z 撤销笔迹，用 Ctrl/Cmd+Shift+Z 重做。**全部还原** 也能撤销。拖动中按 Esc 取消这一笔，松手后按 Esc 或点 **完成** 回到相机操作。
- 点 **下载深度图 PNG**，或点 **应用到节点** 再保存工作流。`depth` 输出已包含笔迹，无需单独连接遮罩。骨架、白模网格和姿势描述保持原样。

**笔迹按画面位置保存。** 切换姿势、机位或画幅时，编辑器暂时收起原构图的笔迹。在同一次编辑中回到原构图即可继续画。分享链接和工作流只携带当前构图的笔迹。每个构图最多 128 笔，复杂曲线可能先达到链接长度上限。超限时会保留先前的笔迹。

### 节点输出

| 输出 | 类型 | 内容 |
| --- | --- | --- |
| `depth` | IMAGE | 包含笔刷修改的深度图。近白远暗，未涂画的背景为黑色。 |
| `pose` | IMAGE | 彩色身体骨架图，省略眼睛和手指。 |
| `mesh` | MESH | 当前姿势的白模网格，Y 轴向上，单位为米。 |
| `project` | STRING | 当前骨架、相机参数与深度笔迹的可移植快照。 |
| `pose_prompt` | STRING | 可选的中英文姿势描述，供手动编写提示词时参考。 |

## 硬件与排错

- **CPU 和 NVIDIA CUDA** 已实测默认模型。示例和深度渲染走 CPU。照片估姿默认跟随 ComfyUI 的设备，遇到可识别的显存不足等加速设备错误时会在 CPU 上重试一次。纯 CPU 环境可用 `python main.py --cpu` 启动 ComfyUI，请留出足够的系统内存。
- **Apple Silicon、AMD 和 Intel 显卡** 的加速能力取决于 PyTorch、ComfyUI 和硬件对相关算子的支持，本次未实机验证。如果只想让估姿走 CPU，请在 `ComfyUI/user/__pose_depth/settings.json` 新建或合并以下配置后重启服务。改回 `"auto"` 可恢复自动选择。

```json
{
  "estimate_device": "cpu"
}
```

- **「拖动关节」不可用**时，请检查浏览器是否支持 WebGL 2。缺少 WebGL 2 时编辑器会自动打开深度图，仍可使用深度笔刷、文字改动作、调整相机和下载 PNG。
- **手脚拖不到目标位置**时，可能已达到手臂或腿的伸展极限。试着转动相机，或按住 Alt 拖动来调整远近。大幅度摆姿时手脚可能穿过身体，建议从侧面检查。
- **找不到模型或预览空白** 时，检查 Python、ComfyUI 根目录、模型文件名和路径。可在设置里用 `sam_model` 指定相对于 `models/detection` 的兼容权重文件名。白模移出画面时点「适应画框」。刚连接图片时需要先运行一次。
- **动作无法识别** 时，先尝试示例按钮中的短指令。内置规则支持常用动作。可选设置 `ollama_model` 为本机已安装的模型，扩展对动作指令的理解。仅将动作文字发送到本机 Ollama 回环地址，不发送照片，不改写提示词。

## 存储与分享

估姿所用的图片、编辑历史和缓存存放在 ComfyUI 服务器的 `user/__pose_depth/`，不会自动清理。链接或工作流包含项目编号。能访问同一服务器且持有编号的人可查看源图和历史，请在可信网络中使用。编辑器默认接受本机和私网 IP 访问。使用自定义域名时，若已配置可信且带认证的反向代理，可按需设置 `"lan_only": false`。

保存进工作流的快照可在其他机器上重建当前白模，不包含照片或完整历史。已连接的 Load Image 仍需要对应文件。分享独立姿势前建议断开图片输入，并检查其他节点的文本、文件名和图片元数据。

内置 Three.js 的许可见 [vendor/LICENSE](assets/vendor/LICENSE)。安装验收及自动化测试步骤见 [AGENTS.md](AGENTS.md)。
