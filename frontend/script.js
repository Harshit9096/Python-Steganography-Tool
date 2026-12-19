"use strict";

const $ = (id) => document.getElementById(id);
const MiB = 1024 * 1024;
const rules = {
  image: { title: "Image steganography", subtitle: "Hide information in the pixels of a lossless image.", format: "PNG · BMP", accept: ".png,.bmp", label: "image", tip: "Keep the resulting PNG unmodified. Resizing, JPEG conversion or editing can destroy hidden data." },
  audio: { title: "Audio steganography", subtitle: "Embed information in uncompressed audio samples.", format: "PCM WAV", accept: ".wav", label: "audio file", tip: "Keep the resulting PCM WAV unmodified. Compression, resampling or editing can destroy hidden data." },
  pdf: { title: "PDF steganography", subtitle: "Embed a data packet as an attachment in a PDF document.", format: "PDF", accept: ".pdf", label: "PDF document", tip: "PDF attachments are discoverable in PDF readers. Use encryption for privacy. Re-saving or printing may remove the attachment." }
};

const state = { media: "image", mode: "encode", kind: "text", carrier: null, secret: null, result: null, busy: false, ready: false, preview: null };

function readableSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < MiB) return (bytes / 1024).toFixed(1) + " KiB";
  return (bytes / MiB).toFixed(2) + " MiB";
}
const utf8Size = (str) => new TextEncoder().encode(str).length;

function status(message = "", type = "") {
  $("status").textContent = message;
  $("status").className = "status" + (type ? " " + type : "");
}
function setPressed(selector, key, value) {
  document.querySelectorAll(selector).forEach((button) => {
    const active = button.dataset[key] === value;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
}
function resetResult() {
  state.result = null;
  $("result-panel").hidden = true;
  $("decoded-text").value = "";
}
function releasePreview() {
  $("preview").replaceChildren();
  if (state.preview) URL.revokeObjectURL(state.preview);
  state.preview = null;
}
function buildPreview(file) {
  releasePreview();
  if (state.media === "pdf") return;
  state.preview = URL.createObjectURL(file);
  const preview = document.createElement(state.media === "image" ? "img" : "audio");
  if (state.media === "image") {
    preview.alt = "Selected carrier preview";
  } else {
    preview.controls = true;
    preview.preload = "metadata";
  }
  preview.src = state.preview;
  $("preview").appendChild(preview);
}
function estimate() {
  // backend.packet: 13 header + 3 kind/name size + 32 digest OR 44 AES-GCM metadata.
  const size = state.kind === "text" ? utf8Size($("secret-text").value) : (state.secret?.size || 0);
  const filename = state.kind === "file" && state.secret ? utf8Size(state.secret.name) : 0;
  return { size, packet: size ? size + filename + 16 + ($("protect").checked ? 44 : 32) : 0 };
}
function render() {
  const rule = rules[state.media];
  const encoding = state.mode === "encode";
  const { size, packet } = estimate();
  $("workspace-label").textContent = state.media.toUpperCase() + " WORKSPACE";
  $("title").textContent = rule.title;
  $("subtitle").textContent = rule.subtitle;
  $("format").textContent = rule.format;
  $("carrier-title").textContent = encoding ? "Carrier file" : "Encoded carrier";
  $("carrier-description").textContent = "Choose " + (state.media === "image" || state.media === "audio" ? "an " : "a ") + rule.label + " (" + rule.format + ").";
  $("carrier-drop-label").textContent = "Drop " + (state.media === "image" || state.media === "audio" ? "an " : "a ") + rule.label + " here";
  $("carrier-input").accept = rule.accept;
  $("carrier-tip").textContent = rule.tip;
  $("carrier-drop").hidden = Boolean(state.carrier);
  $("carrier-info").hidden = !state.carrier;
  $("carrier-name").textContent = state.carrier?.name || "";
  $("carrier-detail").textContent = state.carrier ? readableSize(state.carrier.size) + " · " + state.carrier.detail : "";
  $("secret-title").textContent = encoding ? "Secret data" : "Extract secret data";
  $("secret-description").textContent = encoding ? "Choose what you want to hide." : "Retrieve the original text or file.";
  $("encode-options").hidden = !encoding;
  $("decode-info").hidden = encoding;
  $("text-options").hidden = state.kind !== "text";
  $("file-options").hidden = state.kind !== "file";
  $("secret-info").hidden = !state.secret;
  $("secret-drop").hidden = Boolean(state.secret);
  $("secret-name").textContent = state.secret?.name || "";
  $("secret-size").textContent = state.secret ? readableSize(state.secret.size) : "";
  $("text-size").textContent = readableSize(utf8Size($("secret-text").value));
  $("protect-label").hidden = !encoding;
  $("password-fields").hidden = encoding && !$("protect").checked;
  $("confirm-wrap").hidden = !encoding;
  $("password-hint").textContent = encoding ? "AES-256-GCM encryption · password cannot be recovered." : "Leave blank if the secret is not encrypted.";
  const protectedMode = encoding && $("protect").checked;
  const passwordNote = protectedMode && !$("password").value ? "Enter a password." :
    protectedMode && $("password").value !== $("confirm").value ? "Passwords must match." : "";
  $("password-validation").textContent = passwordNote;
  $("password-validation").hidden = !passwordNote;
  $("capacity-block").hidden = !encoding;
  $("capacity-value").textContent = state.carrier ? readableSize(state.carrier.capacity) : "—";
  const ratio = state.carrier?.capacity ? packet / state.carrier.capacity : 0;
  $("capacity-fill").style.width = Math.min(100, ratio * 100) + "%";
  $("capacity-fill").classList.toggle("over", ratio > 1);
  $("capacity-hint").textContent = packet ? readableSize(packet) + " packet" + (ratio > 1 ? " · exceeds capacity" : " · including metadata") : "Choose secret data to estimate space.";
  $("process").textContent = state.busy ? "Working…" : encoding ? "Encode file" : "Extract secret";
  $("process").disabled = !state.ready || state.busy || !state.carrier || (encoding && (!size || size > 4 * MiB || packet > state.carrier.capacity ||
    ($("protect").checked && (!$("password").value || $("password").value !== $("confirm").value))));
  setPressed("[data-media]", "media", state.media);
  setPressed("[data-mode]", "mode", state.mode);
  setPressed("[data-kind]", "kind", state.kind);
}
async function call(method, ...args) {
  if (!state.ready) throw new Error("Start the app with python main.py.");
  const answer = await window.pywebview.api[method](...args);
  if (!answer?.ok) throw new Error(answer?.error || "The Python operation failed.");
  return answer;
}
function busy(value) {
  state.busy = value;
  document.querySelectorAll("button,input,textarea").forEach((el) => {
    if (el.id !== "theme" && el.id !== "decoded-text") el.disabled = value;
  });
  render();
  if (!value && !state.ready) $("process").disabled = true;
}
async function run(task) {
  if (state.busy) return;
  busy(true);
  try { await task(); }
  catch (err) { status(err.message || "Unexpected error.", "error"); }
  finally { busy(false); }
}
function clearForm() {
  state.carrier = state.secret = null;
  $("carrier-input").value = $("secret-input").value = "";
  $("secret-text").value = $("password").value = $("confirm").value = "";
  $("protect").checked = false;
  $("password").type = "password";
  $("show-password").textContent = "Show";
  $("show-password").setAttribute("aria-label", "Show password");
  releasePreview();
  resetResult();
  status();
}
async function switchWorkspace(key, value) {
  if (state[key] === value || state.busy) return;
  await run(async () => {
    if (state.ready) await call("clear");
    clearForm();
    state[key] = value;
    render();
  });
}
function toBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("The selected file could not be read."));
    reader.readAsDataURL(file);
  });
}
async function loadFile(role, file) {
  if (!file || state.busy) return;
  await run(async () => {
    resetResult();
    state[role] = null;
    if (role === "carrier") releasePreview();
    await call("clear_file", role);
    const limit = role === "carrier" ? 20 * MiB : 4 * MiB;
    if (!file.size || file.size > limit) throw new Error("Choose a nonempty file no larger than " + readableSize(limit) + ".");
    status("Reading " + role + " file…");
    const base64 = await toBase64(file);
    state[role] = await call("load_file", role, state.media, file.name, base64);
    if (role === "carrier") buildPreview(file);
    status("File loaded.", "success");
  });
}
async function removeFile(role) {
  await run(async () => {
    await call("clear_file", role);
    state[role] = null;
    $(role + "-input").value = "";
    if (role === "carrier") releasePreview();
    resetResult();
    status();
  });
}
function bindDrop(role) {
  const zone = $(role + "-drop");
  const input = $(role + "-input");
  $("browse-" + role).addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    const file = input.files[0];
    input.value = ""; // selecting the same file again should trigger change
    loadFile(role, file);
  });
  zone.addEventListener("dragover", (event) => { event.preventDefault(); if (!state.busy) zone.classList.add("dragging"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragging"));
  zone.addEventListener("drop", (event) => {
    event.preventDefault();
    zone.classList.remove("dragging");
    if (event.dataTransfer.files.length !== 1) return status("Drop exactly one file.", "error");
    loadFile(role, event.dataTransfer.files[0]);
  });
}
function showResult(result) {
  state.result = result;
  $("result-panel").hidden = false;
  $("result-title").textContent = result.kind === "carrier" ? "Encoded file ready" : result.kind === "text" ? "Secret message extracted" : "Secret file extracted";
  $("result-detail").textContent = result.name + " · " + readableSize(result.size) + (result.encrypted ? " · encrypted payload" : " · no encryption");
  $("decoded-text").hidden = result.kind !== "text";
  $("decoded-text").value = result.text || "";
  $("copy-result").hidden = result.kind !== "text";
  $("save-result").textContent = result.kind === "text" ? "Save message" : "Save file";
  $("result-panel").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

document.querySelectorAll("[data-media]").forEach((b) => b.addEventListener("click", () => switchWorkspace("media", b.dataset.media)));
document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => switchWorkspace("mode", b.dataset.mode)));
document.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { state.kind = b.dataset.kind; resetResult(); status(); render(); }));
bindDrop("carrier");
bindDrop("secret");
$("remove-carrier").addEventListener("click", () => removeFile("carrier"));
$("remove-secret").addEventListener("click", () => removeFile("secret"));
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => e.preventDefault()); // never navigate to a dropped file
["secret-text", "password", "confirm"].forEach(id => $(id).addEventListener("input", () => { resetResult(); status(); render(); }));
$("protect").addEventListener("change", () => {
  if (!$("protect").checked) $("password").value = $("confirm").value = "";
  resetResult(); status(); render();
});
$("show-password").addEventListener("click", () => {
  const show = $("password").type === "password";
  $("password").type = show ? "text" : "password";
  $("show-password").textContent = show ? "Hide" : "Show";
  $("show-password").setAttribute("aria-label", show ? "Hide password" : "Show password");
});
$("process").addEventListener("click", () => run(async () => {
  resetResult();
  status("Processing locally. Please wait…");
  const password = state.mode === "decode" || $("protect").checked ? $("password").value : "";
  const result = await call("process", state.media, state.mode, state.kind, $("secret-text").value, password);
  showResult(result);
  status("Operation completed. Save your result below.", "success");
}));
$("save-result").addEventListener("click", () => run(async () => {
  const result = await call("save_result");
  status(result.cancelled ? "Save cancelled. Your result is still ready." : "Saved " + result.name + ".", result.cancelled ? "" : "success");
}));
$("copy-result").addEventListener("click", async () => {
  try {
    if (!navigator.clipboard) throw new Error();
    await navigator.clipboard.writeText($("decoded-text").value);
    status("Message copied.", "success");
  } catch {
    $("decoded-text").focus(); $("decoded-text").select();
    status("Message selected. Press Ctrl+C to copy.");
  }
});
$("theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  $("theme-label").textContent = theme === "dark" ? "Light mode" : "Dark mode";
  $("theme").setAttribute("aria-label", "Switch to " + (theme === "dark" ? "light" : "dark") + " theme");
});
function ready() {
  state.ready = true;
  $("bridge-warning").hidden = true;
  render();
}
window.addEventListener("pywebviewready", ready);
if (window.pywebview?.api) ready();
render();
