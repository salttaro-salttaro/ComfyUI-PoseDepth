import { changes, text } from "./language.js";
import { api } from "../../scripts/api.js";

function depthPath(url) {
    const query = new URLSearchParams();
    for (const key of ["rev", "format", "yaw", "pitch", "roll", "pan", "panY", "span", "aim", "fov", "softness", "mask"]) {
        if (url.searchParams.has(key)) query.set(key, url.searchParams.get(key));
    }
    return `/pose_depth/editor/photo-data/${url.hash.slice(1)}/depth.png?${query}`;
}

function enlarge(image, size) {
    const dialog = document.createElement("dialog");
    dialog.className = "pose-depth-dialog";
    dialog.setAttribute("aria-label", text("Depth preview", "深度图预览"));
    dialog.innerHTML = `
        <style>
        .pose-depth-dialog[open] {
            margin:auto; padding:0; border:1px solid #424749; border-radius:12px;
            background:#0d1012; color:#e4eaeb; font:14px system-ui,sans-serif;
            max-width:96vw; max-height:96dvh; overflow:hidden;
        }
        .pose-depth-dialog::backdrop {background:#07090bd4}
        .pose-depth-dialog header {display:flex; align-items:center; gap:18px; padding:10px 16px}
        .pose-depth-dialog span {flex:1; color:#b9c3c8}
        .pose-depth-dialog a, .pose-depth-dialog button {color:inherit; font:inherit; cursor:pointer}
        .pose-depth-dialog button {border:0; background:none; font-size:22px; line-height:1}
        .pose-depth-dialog img {display:block; margin:auto; max-width:94vw; max-height:calc(94dvh - 46px); cursor:zoom-out}
        </style>
        <header>${text("Depth", "深度图")}<span></span><a download="depth.png">${text("Download PNG", "下载 PNG")}</a>
            <button type="button" aria-label="${text("Close", "关闭")}">×</button></header>`;
    dialog.querySelector("span").textContent = size;
    dialog.querySelector("a").href = image.src;
    const full = image.cloneNode();
    full.removeAttribute("style");
    dialog.append(full);
    dialog.onclick = event => {
        if (event.target.closest("img,button") || event.target === dialog) dialog.close();
    };
    dialog.onkeydown = event => event.stopPropagation();
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
}

export function installDepthPreview(node, project, resolve) {
    const box = document.createElement("button");
    box.type = "button";
    box.disabled = true;
    box.className = "pose-depth-preview";
    box.style.cssText = `
        display:flex; flex-direction:column; width:100%; height:100%; min-height:200px; box-sizing:border-box; overflow:hidden;
        background:#101518; color:#b8c6cc; padding:0; border:1px solid #43535b;
        border-radius:6px; font:12px/1.4 system-ui,sans-serif; cursor:zoom-in`;
    box.innerHTML = `
        <span style="display:flex;justify-content:space-between;padding:5px 10px;width:100%;box-sizing:border-box">
            <b></b> <span></span>
        </span>
        <span role="status" style="margin:auto;padding:8px"></span>
        <img hidden alt="" draggable="false" style="height:0;flex:1 1 0;width:100%;object-fit:contain">`;
    const size = box.querySelector("span span");
    const status = box.querySelector('[role="status"]');
    const image = box.querySelector("img");
    node.addDOMWidget("depth_preview", "pose_depth_preview", box, {
        serialize: false, getMinHeight: () => 220,
    });

    let timer, controller, dialog, path;
    function labels() {
        box.querySelector("b").textContent = text("Depth", "深度图");
        image.alt = text("Mannequin depth map", "白模深度图");
        box.title = image.hidden ? "" : text("Click to enlarge", "点击放大深度图");
    }
    labels();
    changes.addEventListener("change", labels);
    status.textContent = text("Loading…", "正在加载…");
    function clear(message) {
        dialog?.close();
        if (image.src) URL.revokeObjectURL(image.src);
        image.removeAttribute("src");
        image.hidden = true;
        path = null;
        size.textContent = "";
        status.hidden = false;
        status.textContent = message;
        box.title = "";
        box.disabled = true;
    }
    box.onclick = () => { dialog = enlarge(image, size.textContent); };

    async function refresh(signal) {
        try {
            const url = await resolve(project.value, signal);
            if (signal.aborted) return;
            if (node.inputs.some(i => i.name === "image" && i.link != null) && !url.searchParams.has("input")) {
                return clear(text("Run once to load the connected image.", "请先运行一次，载入上游图片"));
            }
            const next = depthPath(url);
            if (path === next) return;
            clear(text("Rendering depth…", "正在渲染深度图…"));
            const response = await api.fetchApi(next, { signal });
            if (!response.ok) throw Error(text("Check the project and framing.", "无法加载深度图，请检查白模项目与构图"));
            const blob = await response.blob();
            if (signal.aborted) return;
            image.src = URL.createObjectURL(blob);
            await image.decode();
            if (signal.aborted) return;
            size.textContent = image.naturalWidth + " × " + image.naturalHeight;
            status.hidden = true;
            image.hidden = false;
            box.disabled = false;
            labels();
            path = next;
        } catch (error) {
            if (!signal.aborted) clear(error.message);
        }
    }

    function cancel() {
        clearTimeout(timer);
        controller?.abort();
    }
    function schedule() {
        cancel();
        timer = setTimeout(() => {
            controller = new AbortController();
            refresh(controller.signal);
        }, 100);
    }
    const callback = project.callback;
    project.callback = function () {
        const result = callback?.apply(this, arguments);
        schedule();
        return result;
    };
    const added = node.onAdded;
    node.onAdded = function () {
        added?.apply(this, arguments);
        schedule();
    };
    const configured = node.onConfigure;
    node.onConfigure = function () {
        configured?.apply(this, arguments);
        const height = this.computeSize()[1];
        if (this.size[1] < height) this.setSize([this.size[0], height]);
        schedule();
    };
    const connections = node.onConnectionsChange;
    node.onConnectionsChange = function () {
        connections?.apply(this, arguments);
        if (arguments[4]?.name === "image") schedule();
    };
    const removed = node.onRemoved;
    node.onRemoved = function () {
        cancel();
        changes.removeEventListener("change", labels);
        clear("");
        removed?.apply(this, arguments);
    };
}
