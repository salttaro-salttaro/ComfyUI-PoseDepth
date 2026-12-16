import { app } from "../../scripts/app.js";

function initialLanguage() {
    let saved;
    try { saved = localStorage.getItem("pose-depth-lang"); } catch {}
    if (saved === "zh" || saved === "en") return saved;
    const locale = app.ui?.settings?.getSettingValue?.("Comfy.Locale");
    return (locale && locale !== "auto" ? locale : navigator.language).toLowerCase().startsWith("zh") ? "zh" : "en";
}

export let language;
export const changes = new EventTarget();

export function chooseLanguage(value) {
    if (value !== "en" && value !== "zh" || language === value) return;
    language = value;
    changes.dispatchEvent(new Event("change"));
}

export function currentLanguage() {
    return language ??= initialLanguage();
}

export function text(en, zh) {
    return currentLanguage() === "zh" ? zh : en;
}
