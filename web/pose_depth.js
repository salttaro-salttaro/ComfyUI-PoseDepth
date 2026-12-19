import { changes, chooseLanguage, currentLanguage, text } from "./language.js";
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { installDepthPreview } from "./depth_preview.js";

const projectId = /^(demo|[0-9a-f]{32})$/;

function parseProject(value) {
    const state = value.trim() || "demo";
    // Shared links supply state only. Never navigate to the pasted host.
    const url = new URL(projectId.test(state) ? "#" + state : state, location.origin);
    if (!projectId.test(url.hash.slice(1))) throw Error(text("Check the project link or ID.", "请检查项目链接或项目编号"));
    return url;
}

async function snapshot(project, signal) {
    const response = await api.fetchApi("/pose_depth/snapshot", {
        method: "POST", signal,
        headers: { "Content-Type": "application/json", "X-Pose-Language": currentLanguage() },
        body: JSON.stringify({ project }),
    });
    const data = await response.json();
    if (!response.ok || !data.project) throw Error(data.error || text("Could not save the project.", "白模项目保存失败"));
    const requested = parseProject(project).searchParams;
    const saved = parseProject(data.project).searchParams;
    if (requested.get("mask") && requested.get("mask") !== saved.get("mask")) {
        throw Error(text("The server did not save the depth brush strokes. Restart ComfyUI and retry.", "服务器未保存深度笔迹，请重启 ComfyUI 后重试"));
    }
    for (const key of ["roll", "pan", "panY"]) {
        // Older backends accept but silently drop new camera parameters.
        const epsilon = key === "roll" ? 0.5 : 0.005;
        if (Math.abs(Number(requested.get(key)) - Number(saved.get(key))) > epsilon) {
            throw Error(text("The server did not save the camera framing. Restart ComfyUI and retry.", "白模服务未保存画面旋转或平移，请重启 ComfyUI 服务后重试"));
        }
    }
    return data.project;
}

function setProject(node, widget, value) {
    if (widget.value === value) return;
    node.graph.beforeChange(node);
    widget.value = value;
    widget.callback?.(value);
    node.graph.afterChange(node);
    node.graph.change();
}

function openEditor(node, widget) {
    const dialog = document.createElement("dialog");
    dialog.className = "pose-depth-editor";
    dialog.innerHTML = `
        <style>
        dialog.pose-depth-editor[open] {
            display:flex; flex-direction:column; width:98vw; height:97dvh;
            max-width:none; max-height:none; margin:auto; padding:0; overflow:hidden;
            border:1px solid #44494b; border-radius:14px; color:#eeeeec;
            background:#191c1d; box-shadow:0 18px 64px #0009; font:13px/1.45 system-ui,sans-serif;
        }
        .pose-depth-editor::backdrop {background:#0a0c0ec9}
        .pose-depth-editor iframe {border:0; width:100%; flex:1; min-height:0}
        .pose-depth-editor footer {
            display:flex; align-items:center; gap:10px; padding:10px 18px;
            border-top:1px solid #373a3c; background:#202325;
        }
        .pose-depth-editor strong {color:#ffc59c; white-space:nowrap}
        .pose-depth-editor span {flex:1; color:#b9c0c1; overflow-wrap:anywhere}
        .pose-depth-editor span.error {color:#ffb79e}
        .pose-depth-editor button {
            border:1px solid #454b4e; border-radius:7px; color:inherit; background:none;
            padding:8px 16px; white-space:nowrap; font:inherit; cursor:pointer;
        }
        .pose-depth-editor button:last-child {background:#ffb27e; color:#191c1d; font-weight:650}
        .pose-depth-editor button:hover {filter:brightness(1.1); border-color:#ffb27e}
        .pose-depth-editor button:disabled {opacity:.5; cursor:wait}
        @media (max-width:640px) {
            .pose-depth-editor footer {padding:8px; flex-wrap:wrap}
            .pose-depth-editor strong {display:none}
            .pose-depth-editor button {padding:7px 9px}
        }
        </style>
        <iframe referrerpolicy="no-referrer"></iframe>
        <footer>
            <strong></strong>
            <span role="status"></span>
            <button type="button"></button>
            <button type="button" disabled></button>
        </footer>`;
    const frame = dialog.querySelector("iframe");
    const status = dialog.querySelector("span");
    const [cancel, apply] = dialog.querySelectorAll("button");

    const initial = widget.value;
    const connected = node.inputs.some(input => input.name === "image" && input.link != null);
    let source;
    function report(message, error = false) {
        status.textContent = message;
        status.classList.toggle("error", error);
    }

    function labels() {
        frame.title = text("Mannequin editor", "白模编辑器");
        dialog.setAttribute("aria-label", frame.title);
        dialog.querySelector("strong").textContent = "PoseDepth #" + node.id;
        cancel.textContent = text("Cancel", "取消");
        apply.textContent = text("Apply to node", "应用到节点");
        if (!apply.disabled) {
            report(connected
                ? text("Run once after connecting or changing the image. Disconnect image to upload here.", "首次接入或换图后请先运行一次。手动上传请先断开 image。")
                : text("Apply to preview this depth map on the node.", "应用后可在节点上预览当前机位的深度图。"));
        }
    }
    function onLanguage(event) {
        if (event.source !== frame.contentWindow || event.origin !== location.origin || event.data?.type !== "pose-depth-language") return;
        chooseLanguage(event.data.lang);
        labels();
    }
    labels();
    report(text("Opening project…", "正在打开白模项目…"));
    window.addEventListener("message", onLanguage);
    function close() {
        window.removeEventListener("message", onLanguage);
        dialog.close();
        dialog.remove();
    }
    cancel.onclick = close;
    dialog.oncancel = close;
    dialog.onkeydown = event => event.stopPropagation();
    document.body.append(dialog);
    dialog.showModal();

    async function load() {
        let url = parseProject(initial);
        if (url.searchParams.has("rig")) {
            url = parseProject(await snapshot(url.search + url.hash));
            url.searchParams.delete("rig");
        }
        if (!dialog.open) return;
        source = url.hash;
        frame.onload = () => {
            if (!frame.contentWindow.poseDepth) {
                report(text("Could not load the editor. Check the ComfyUI server.", "无法载入白模编辑器，请检查节点服务"), true);
                return;
            }
            frame.contentDocument.addEventListener("keydown", event => {
                if (event.key !== "Escape" || event.isComposing || frame.contentDocument.querySelector("dialog[open]")) return;
                event.preventDefault();
                close();
            });
            apply.disabled = false;
            labels();
        };
        url.searchParams.set("lang", currentLanguage());
        frame.src = api.apiURL("/pose_depth/editor/editor.html") + url.search + url.hash;
    }
    load().catch(error => report(error.message, true));

    apply.onclick = async () => {
        const state = frame.contentWindow.poseDepth.getState();
        if (!state) return report(text("The mannequin is not ready. Check the editor messages.", "白模尚未就绪，请检查编辑器提示"), true);
        if (connected && (source === "#demo" || parseProject(state).hash !== source)) {
            return report(text("Cancel and run once to load the connected image, or disconnect image to upload here.", "请取消后运行一次以载入上游图片。使用上传的图片请先断开 image。"), true);
        }
        apply.disabled = true;
        report(text("Saving pose…", "正在保存白模…"));
        try {
            const project = await snapshot(state);
            if (!dialog.open) return;
            if (widget.value !== initial) throw Error(text("The node has changed. Cancel and reopen the editor.", "节点项目已更新，请取消后重新打开编辑器"));
            setProject(node, widget, project);
            close();
        } catch (error) {
            apply.disabled = false;
            report(error.message, true);
        }
    };
}

// v0.1 stored two more outputs between project and pose_prompt. Never route a
// removed output's connections to the new slot that now occupies its index.
function migrateOutputs(graph) {
    const updated = new Set();
    for (const node of graph.nodes || []) {
        if (node.type !== "PoseDepthEditor" || node.outputs?.length !== 7 ||
            node.outputs[6]?.name !== "pose_prompt") continue;
        node.outputs.splice(4, 2);
        node.outputs[4].slot_index = 4;
        updated.add(String(node.id));
    }
    if (!updated.size || !Array.isArray(graph.links)) return;
    const removed = new Set();
    graph.links = graph.links.filter(link => {
        const tuple = Array.isArray(link);
        if (!updated.has(String(tuple ? link[1] : link.origin_id))) return true;
        const slot = tuple ? 2 : "origin_slot";
        if (link[slot] === 4 || link[slot] === 5) {
            removed.add(tuple ? link[0] : link.id);
            return false;
        }
        if (link[slot] === 6) link[slot] = 4;
        return true;
    });
    for (const node of graph.nodes) {
        for (const input of node.inputs || []) {
            if (!removed.has(input.link)) continue;
            input.link = null;
            if (node.type === "PreviewImage") node.mode = 2;
        }
    }
}

app.registerExtension({
    name: "PoseDepth.Editor",
    beforeConfigureGraph(graph) {
        migrateOutputs(graph);
        for (const subgraph of graph.definitions?.subgraphs || []) migrateOutputs(subgraph);
    },
    nodeCreated(node) {
        if (node.comfyClass !== "PoseDepthEditor") return;
        const project = node.widgets.find(widget => widget.name === "project");
        const button = node.addWidget("button", text("Open pose editor", "打开白模编辑器"), null, () => openEditor(node, project), { serialize: false });
        installDepthPreview(node, project, async (value, signal) => parseProject(await snapshot(value, signal)));
        const update = () => {
            button.name = text("Open pose editor", "打开白模编辑器");
            node.setDirtyCanvas(true, true);
        };
        changes.addEventListener("change", update);
        const onRemoved = node.onRemoved;
        node.onRemoved = function () {
            changes.removeEventListener("change", update);
            onRemoved?.apply(this, arguments);
        };
        node.setSize([Math.max(330, node.size[0]), node.computeSize()[1]]);
        const executed = node.onExecuted;
        node.onExecuted = function (message) {
            executed?.apply(this, arguments);
            const value = message.pose_depth_project?.[0];
            // A queued run can finish after the user has already edited the camera.
            if (value && project.value === message.pose_depth_requested?.[0]) setProject(this, project, value);
        };
    },
});
