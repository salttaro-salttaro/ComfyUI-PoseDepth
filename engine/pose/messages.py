"""Localize diagnostics and action history without rewriting saved edits."""

import re

TRANSLATIONS = {
    "项目或文件无效，请重新打开白模": "Invalid project or file. Open the editor again.",
    "上传文件或参数过大": "The upload or request is too large.",
    "仅支持 PNG、JPEG、WebP 静态图片": "Choose a still PNG, JPEG or WebP image.",
    "需要 JSON 格式的参数": "Expected JSON.",
    "请检查项目参数": "Check the project settings.",
    "姿势估计失败，请检查 SAM 3D Body 模型、可用内存和 ComfyUI 日志": "Pose estimation failed. Check the SAM 3D Body model, available memory and ComfyUI logs.",
    "当前队列已满，请稍后重试": "The queue is full. Try again shortly.",
    "白模快照长度不正确": "Invalid snapshot length.",
    "白模快照的坐标无效": "Invalid snapshot coordinates.",
    "白模项目编号无效": "Invalid project ID.",
    "找不到这个白模项目。请使用含有快照的工作流，或重新上传图片。": "Project unavailable. Load a workflow with an embedded snapshot or upload the photo again.",
    "白模项目链接无效": "Invalid project link.",
    "请粘贴完整的白模项目链接": "Paste the complete project link.",
    "画幅应选择 portrait 或 landscape": "Choose portrait or landscape.",
    "柔化值应在 0 到 100 之间": "Use a softness between 0 and 100.",
    "深度笔迹无效或过长，请检查项目链接": "Invalid or oversized depth brush data. Check the project link.",
    "请更新 PoseDepth 以读取该工作流": "Update PoseDepth to load this workflow.",
    "快照和本地姿势版本不匹配": "The snapshot does not match the local pose.",
    "请使用 64 像素以上、2400 万像素以内的静态图片": "Choose a still image of at least 64 × 64 pixels and at most 24 megapixels.",
    "未找到可见主体，请换一张人物图": "No subject found. Choose a photo of one person.",
    "每个白模节点一次接收一张 RGB 或 RGBA 人物图片": "Use one RGB or RGBA image per node.",
    "没能确定姿势。请说明部位、左右和动作，例如“右手叉腰，头向左转”。": "Specify the body part, side and movement. Try “right hand on hip, turn head left”.",
    "请用阿拉伯数字或完整中文数字写角度。": "Use digits or complete Chinese numerals for the angle.",
    "请用大于 0、最多 360 的正数角度，并写明方向。": "Use an angle above 0° and up to 360°. Specify the direction.",
    "请使用简短动作，例如“左手叉腰”，或在本地配置 Ollama 模型。": "Try a short command like “left hand on hip”, or configure a local Ollama model.",
    "本地语言模型暂不可用。请改用简短动作，如“左手叉腰”。": "The local language model is unavailable. Try “left hand on hip”.",
    "当前仅支持把手搭在同侧膝盖上。": "Each hand can only rest on the knee on the same side.",
    "请写一句姿势指令。": "Enter a pose instruction.",
    "请缩短指令，一次最多调整 10 个动作。": "Shorten the instruction to at most 10 movements.",
    "这里只处理姿势动作，请去掉其他要求。": "Enter pose changes only. Remove other requests.",
    "没有要执行的动作。请直接描述希望改变的姿势。": "No movement found. Describe the change you want to make.",
    "一次最多调整 10 个动作。": "Adjust up to 10 movements at a time.",
    "请在角度后标明“度”或 °。": "Add “degrees” or ° after the angle.",
    "请描述 1 到 10 个动作": "Describe 1 to 10 movements.",
    "动作格式不正确，请换个说法": "Invalid movement. Try rephrasing.",
    "还不支持这个动作，请换个说法": "Unsupported movement. Try rephrasing.",
    "请检查动作角度": "Check the movement angle.",
    "姿势版本号无效": "Invalid pose revision.",
    "在当前图片中找不到该姿势版本": "This pose revision does not belong to the current image.",
    "姿势记录异常": "Invalid pose history.",
    "姿势记录不匹配": "Pose history does not match the project.",
    "画幅高度范围为 0.7 到 4.5 米": "Frame height must be between 0.7 and 4.5 m.",
    "垂直视场角应为 0 到 80 的整数": "Use a whole number from 0° to 80° for vertical field of view.",
    "请检查姿势参数": "Check the pose settings.",
    "请检查关节和拖动距离": "Check the joint and drag distance.",
    "请输入 1 到 300 字的动作描述": "Use 1 to 300 characters for the pose instruction.",
    "姿势关键点不完整，请尝试其他描述": "Some landmarks are missing. Try rephrasing.",
    "动作超出可用范围，请减小幅度": "The movement is out of range. Try a smaller change.",
    "相机过近，请增大画幅高度或减小视场角": "The camera is too close. Increase frame height or reduce the field of view.",
    "白模网格数据不完整，请重新上传图片": "Incomplete mesh data. Upload the image again.",
    "轮廓柔化范围为 0 到 100": "Edge softness must be between 0 and 100.",
    "白模未进入画框，请调整机位": "The mannequin is outside the frame. Use Fit to bring it back.",
    "白模表面连接错误": "Invalid mesh connectivity.",
    "白模轮廓点数不一致": "Inconsistent vertex counts on the mannequin.",
    "缺少必要的人体关节": "Required body joints are missing.",
    "动作格式无效": "Invalid action format.",
    "左右方向无效": "Choose left, right or both.",
    "动作角度需要是非负数": "Movement angles must be nonnegative.",
    "翘腿需要一侧支撑，已将左腿搭在右腿上。": "Crossed the left leg over the right for support.",
    "无法计算有效的姿态坐标": "Unable to calculate valid pose coordinates.",
}

_LABELS = {
    "转头角度": "Head rotation",
    "抬头或低头角度": "Head pitch",
    "歪头角度": "Head tilt",
    "转体角度": "Torso rotation",
    "躯干俯仰角度": "Torso pitch",
    "侧倾角度": "Side bend",
    "左臂": "Left arm",
    "右臂": "Right arm",
    "左腿": "Left leg",
    "右腿": "Right leg",
}


def translate(text, lang="en"):
    """Translate messages produced by the engine, leaving user input alone."""
    if lang == "zh":
        return text
    if m := re.fullmatch(
        r"请将 (.+) 放在 ComfyUI/models/detection 中，或使用已有白模快照", text
    ):
        return f"Place {m[1]} in ComfyUI/models/detection or load a saved snapshot."
    if m := re.fullmatch(r"(\w+) 超出范围 (.+)", text):
        return f"{m[1]} is outside the range {m[2]}."
    if text in TRANSLATIONS:
        return TRANSLATIONS[text]
    if m := re.fullmatch(r"关节坐标无效 (\w+)", text):
        return f"Invalid coordinates for {m[1]}."
    if m := re.fullmatch(r"不支持的动作 (\w+/\w+)", text):
        return f"Unsupported movement {m[1]}."
    if m := re.fullmatch(r"(.+)缺少有效的骨段长度", text):
        return f"{_LABELS.get(m[1], 'Limb')} has an invalid bone length."
    if m := re.fullmatch(r"(.+)超过可动范围，已限制到 (\d+)°。", text):
        return f"{_LABELS.get(m[1], 'Movement')} limited to {m[2]}°."
    if m := re.fullmatch(
        r"(.+)够不到指定位置，已移至可达边界，仍相差约 (\d+) 厘米。", text
    ):
        return f"{_LABELS.get(m[1], 'Limb')} reached its limit about {m[2]} cm short of the target."
    return text


# Each title describes a change, independent of the language of the user's input.
_LIMB_MOVES = {
    "raise": "higher",
    "lower": "lower",
    "out": "outward",
    "in": "inward",
}
_FLEX = {"bend": "bent", "straighten": "straightened"}
_TILT = {
    "left": "turned left",
    "right": "turned right",
    "tilt_left": "tilted left",
    "tilt_right": "tilted right",
    "center": "centered",
}
_TITLES = {
    "arm": {
        **_LIMB_MOVES,
        "up": "overhead",
        "down": "down",
        "side": "to the side",
        "forward": "forward",
        "hip": "on hip",
        "chest": "at chest",
        "on_knee": "on knee",
        "head": "on head",
        "wave": "waving",
        "cross": "across chest",
        "behind": "behind back",
    },
    "leg": {
        **_LIMB_MOVES,
        "forward": "forward",
        "side": "to the side",
        "up": "lifted",
        "down": "down",
        "cross": "crossed",
        "straighten": "straightened",
    },
    "elbow": _FLEX,
    "knee": _FLEX,
    "head": {**_TILT, "up": "up", "down": "down", "camera": "facing camera"},
    "torso": {**_TILT, "forward": "leaning forward", "back": "leaning back"},
    "body": {
        "left": "Turn left",
        "right": "Turn right",
        "sit": "Sit",
        "stand": "Stand",
        "squat": "Squat",
    },
}


def _title(action):
    part, side, move = (action[k] for k in ("part", "side", "move"))
    title = _TITLES[part][move]
    if part in ("arm", "leg", "elbow", "knee"):
        if part == "arm" and move in (
            "hip",
            "on_knee",
            "chest",
            "head",
            "wave",
            "behind",
        ):
            part = "hand"
            if side == "both" and move in ("hip", "on_knee"):
                title += "s"
        title = f"{side.capitalize()} {part}{'s' if side == 'both' else ''} {title}"
    elif part != "body":
        title = f"{part.capitalize()} {title}"
    if action["amount"]:
        title += f" {action['amount']:g}°"
    return title


def localized_record(record):
    """Send both localized labels so switching language needs no new request."""
    if record.get("source") == "manual":
        joint = record["joint"]
        label = "head" if joint == "nose" else joint.replace("_", " ")
        title = "Drag " + label
    else:
        title = ", ".join(_title(a) for a in record["actions"])
    return {
        **record,
        "summary_en": title,
        "warnings_en": [translate(w) for w in record.get("warnings", [])],
    }
