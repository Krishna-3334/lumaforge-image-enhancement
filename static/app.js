const PRESETS = [
  { id: "natural", name: "Natural", desc: "Light touch, preserves realism" },
  { id: "balanced", name: "Balanced", desc: "General-purpose default" },
  { id: "punchy", name: "Punchy", desc: "Contrast, color, and clarity" },
  { id: "low_light", name: "Low light", desc: "Lift shadows, controlled noise" },
  { id: "hdr_soft", name: "HDR soft", desc: "Local contrast without harsh HDR" },
];

const SLIDER_CONFIG = [
  { key: "denoise_strength", label: "Noise reduction", min: 0, max: 24, step: 1 },
  { key: "sharpen_amount", label: "Sharpen", min: 0, max: 2.5, step: 0.1 },
  { key: "clahe_clip", label: "Local contrast (CLAHE)", min: 1, max: 6, step: 0.1 },
  { key: "clahe_grid", label: "CLAHE tile size", min: 4, max: 16, step: 1 },
  { key: "vibrance", label: "Vibrance", min: 0, max: 1.2, step: 0.05 },
  { key: "gamma", label: "Gamma", min: 0.6, max: 1.6, step: 0.02 },
  { key: "dehaze_strength", label: "Dehaze", min: 0, max: 1, step: 0.05 },
  { key: "bilateral_sigma_color", label: "Edge smooth (color)", min: 20, max: 120, step: 5 },
  { key: "bilateral_sigma_space", label: "Edge smooth (space)", min: 20, max: 120, step: 5 },
  { key: "unsharp_radius", label: "Sharpen radius", min: 0.5, max: 3, step: 0.1 },
];

/** @type {Record<string, Record<string, number>>} */
let serverPresets = {};

const els = {
  fileInput: document.getElementById("file-input"),
  dropZone: document.getElementById("drop-zone"),
  main: document.getElementById("main-panel"),
  btnProcess: document.getElementById("btn-process"),
  compare: document.getElementById("compare"),
  layerBefore: document.getElementById("layer-before"),
  layerAfter: document.getElementById("layer-after"),
  handle: document.getElementById("compare-handle"),
  meta: document.getElementById("image-meta"),
  presets: document.getElementById("presets"),
  sliders: document.getElementById("sliders"),
  status: document.getElementById("status"),
  btnJpg: document.getElementById("btn-download-jpg"),
  btnPng: document.getElementById("btn-download-png"),
};

let currentFile = null;
let beforeObjectUrl = null;
let afterBlob = null;
let afterObjectUrl = null;
let presetId = "balanced";
let sliderValues = {};
let comparePct = 50;
let compareDragging = false;

function applyPresetToSliders(id) {
  const p = serverPresets[id];
  if (!p) return;
  for (const s of SLIDER_CONFIG) {
    if (p[s.key] == null) continue;
    sliderValues[s.key] = Number(p[s.key]);
    const input = els.sliders.querySelector(`input[data-key="${s.key}"]`);
    const valEl = document.getElementById(`val-${s.key}`);
    if (input) input.value = String(sliderValues[s.key]);
    if (valEl) valEl.textContent = formatVal(s.key, sliderValues[s.key]);
  }
}

function initPresets() {
  els.presets.innerHTML = "";
  for (const p of PRESETS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "preset-btn" + (p.id === presetId ? " active" : "");
    b.innerHTML = `<strong>${p.name}</strong><span>${p.desc}</span>`;
    b.addEventListener("click", () => {
      presetId = p.id;
      document.querySelectorAll(".preset-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      applyPresetToSliders(presetId);
      setStatus("Preset loaded — click Enhance to preview.");
    });
    els.presets.appendChild(b);
  }
}

function initSliders() {
  els.sliders.innerHTML = "";
  const defaults = serverPresets[presetId] || {};
  for (const s of SLIDER_CONFIG) {
    const row = document.createElement("div");
    row.className = "slider-row";
    const lab = document.createElement("label");
    const name = document.createElement("span");
    name.textContent = s.label;
    const val = document.createElement("span");
    val.id = `val-${s.key}`;
    lab.append(name, val);
    const input = document.createElement("input");
    input.type = "range";
    input.min = s.min;
    input.max = s.max;
    input.step = s.step;
    input.dataset.key = s.key;
    const initial = defaults[s.key] ?? (s.min + s.max) / 2;
    input.value = String(initial);
    input.addEventListener("input", () => {
      sliderValues[s.key] = parseFloat(input.value);
      val.textContent = formatVal(s.key, sliderValues[s.key]);
    });
    sliderValues[s.key] = parseFloat(input.value);
    val.textContent = formatVal(s.key, sliderValues[s.key]);
    row.append(lab, input);
    els.sliders.appendChild(row);
  }
}

function formatVal(key, v) {
  if (key === "clahe_grid") return String(Math.round(v));
  if (Number.isInteger(v)) return String(v);
  return v.toFixed(2).replace(/\.?0+$/, "");
}

function setStatus(msg, kind = "") {
  els.status.textContent = msg;
  els.status.className = "status" + (kind ? ` ${kind}` : "");
}

function revokeUrls() {
  if (beforeObjectUrl) URL.revokeObjectURL(beforeObjectUrl);
  if (afterObjectUrl) URL.revokeObjectURL(afterObjectUrl);
  beforeObjectUrl = null;
  afterObjectUrl = null;
  afterBlob = null;
}

function showMain() {
  els.dropZone.classList.add("hidden");
  els.main.classList.remove("hidden");
  els.btnProcess.disabled = false;
}

function loadFile(file) {
  if (!file?.type?.startsWith("image/")) {
    setStatus("Please choose an image file.", "error");
    return;
  }
  revokeUrls();
  currentFile = file;
  beforeObjectUrl = URL.createObjectURL(file);
  els.layerBefore.style.backgroundImage = `url("${beforeObjectUrl}")`;
  els.layerAfter.style.backgroundImage = "none";
  showMain();
  els.meta.textContent = `${file.name} · ${(file.size / 1024).toFixed(0)} KB`;
  setStatus("Click Enhance to process with current preset and sliders.");
  setCompare(50);
}

async function enhance(format = "jpeg") {
  if (!currentFile) return null;
  const fd = new FormData();
  fd.append("file", currentFile);
  fd.append("preset", presetId);
  fd.append("format", format);
  fd.append("jpeg_quality", "92");
  for (const [k, v] of Object.entries(sliderValues)) {
    fd.append(k, String(v));
  }
  const res = await fetch("/api/enhance", { method: "POST", body: fd });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(t || res.statusText);
  }
  return res.blob();
}

async function runEnhance() {
  if (!currentFile) return;
  setStatus("Enhancing…", "working");
  els.btnProcess.disabled = true;
  try {
    const blob = await enhance("jpeg");
    afterBlob = blob;
    if (afterObjectUrl) URL.revokeObjectURL(afterObjectUrl);
    afterObjectUrl = URL.createObjectURL(blob);
    els.layerAfter.style.backgroundImage = `url("${afterObjectUrl}")`;
    setStatus("Done. Drag the splitter to compare, or download.");
  } catch (e) {
    setStatus(e.message || "Request failed", "error");
  } finally {
    els.btnProcess.disabled = false;
  }
}

function setCompare(pct) {
  comparePct = Math.max(0, Math.min(100, pct));
  els.layerAfter.style.clipPath = `inset(0 0 0 ${comparePct}%)`;
  els.handle.style.left = `${comparePct}%`;
  els.handle.setAttribute("aria-valuenow", String(Math.round(comparePct)));
}

function comparePointer(ev) {
  const r = els.compare.getBoundingClientRect();
  const x = ev.clientX - r.left;
  setCompare((x / r.width) * 100);
}

els.dropZone.addEventListener("click", () => els.fileInput.click());
els.fileInput.addEventListener("change", () => {
  const f = els.fileInput.files?.[0];
  if (f) loadFile(f);
});

["dragenter", "dragover"].forEach((ev) => {
  els.dropZone.addEventListener(ev, (e) => {
    e.preventDefault();
    els.dropZone.style.borderColor = "rgba(110, 231, 183, 0.5)";
  });
});
els.dropZone.addEventListener("dragleave", () => {
  els.dropZone.style.borderColor = "";
});
els.dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  els.dropZone.style.borderColor = "";
  const f = e.dataTransfer?.files?.[0];
  if (f) loadFile(f);
});

els.btnProcess.addEventListener("click", runEnhance);

els.compare.addEventListener("mousedown", (e) => {
  compareDragging = true;
  comparePointer(e);
});
window.addEventListener("mousemove", (e) => {
  if (compareDragging) comparePointer(e);
});
window.addEventListener("mouseup", () => {
  compareDragging = false;
});

els.compare.addEventListener("touchstart", (e) => {
  comparePointer(e.touches[0]);
}, { passive: true });
els.compare.addEventListener("touchmove", (e) => {
  comparePointer(e.touches[0]);
  e.preventDefault();
}, { passive: false });

els.handle.addEventListener("keydown", (e) => {
  if (e.key === "ArrowLeft") setCompare(comparePct - 3);
  if (e.key === "ArrowRight") setCompare(comparePct + 3);
});

function downloadBlob(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

els.btnJpg.addEventListener("click", async () => {
  if (!currentFile) return;
  setStatus("Rendering JPEG…", "working");
  try {
    const blob = afterBlob && comparePct > 0 ? afterBlob : await enhance("jpeg");
    downloadBlob(blob, baseName(currentFile.name) + "-enhanced.jpg");
    setStatus("Download started.");
  } catch (e) {
    setStatus(e.message, "error");
  }
});

els.btnPng.addEventListener("click", async () => {
  if (!currentFile) return;
  setStatus("Rendering PNG…", "working");
  try {
    const blob = await enhance("png");
    downloadBlob(blob, baseName(currentFile.name) + "-enhanced.png");
    setStatus("Download started.");
  } catch (e) {
    setStatus(e.message, "error");
  }
});

function baseName(name) {
  const i = name.lastIndexOf(".");
  return i > 0 ? name.slice(0, i) : name;
}

async function boot() {
  try {
    const res = await fetch("/api/presets");
    serverPresets = await res.json();
  } catch {
    serverPresets = {};
  }
  initPresets();
  initSliders();
}

boot();
