import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";

/* ------------------------------------------------------------------ bridge (pywebview or dev server) */
let DEV = false;
async function detectBridge() {
  try { const r = await fetch("/api/ping", { method: "POST", body: "[]" }); if (r.ok) { DEV = true; return; } } catch (e) {}
  const t0 = performance.now();
  while (!(window.pywebview && window.pywebview.api && typeof window.pywebview.api.catalog === "function")) {
    if (performance.now() - t0 > 30000) throw new Error("Cannot connect to the ScrewGen engine.");
    await new Promise(r => setTimeout(r, 80));
  }
}
async function call(m, ...a) {
  if (!DEV) return window.pywebview.api[m](...a);
  const r = await fetch("/api/" + m, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(a) });
  return r.json();
}

/* ------------------------------------------------------------------ state */
const LEN_KEYS = new Set(["d", "d3", "pitch", "crest", "L", "b", "shank_d", "dk", "k", "r", "e", "s", "t", "slot_n", "pin_d", "tip_len", "tip_d"]);
let CAT = null, P = null, INFO = null, built = false, advOpen = false, userL = false;
const sel = { system: "metric", ttype: "machine", size: "M3", series: "coarse", head: "rounded", preset: "pan", drive: "phillips",
  drive_size: null, tip: null, L: null, left: false, pn: "", threading: "full", custom_pitch: null, angle: null, nylok: false };
const DEF_SIZE = { metric: { machine: "M3", sheet_metal: "ST3.5", pt: "K30", delta_pt: "30" }, inch: { machine: "#6", sheet_metal: "#6" } };
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const inch = () => sel.system === "inch";
const unit = () => (inch() ? "in" : "mm");
function fmt(v, key) {
  if (v === null || v === undefined || v === "" || isNaN(v)) return "";
  if (key && !LEN_KEYS.has(key)) return String(+(+v).toFixed(2));
  const x = inch() ? v / CAT.inch : v, dp = inch() ? 4 : 3;
  let s = x.toFixed(dp).replace(/0+$/, "");
  if (s.endsWith(".")) s += "00"; else if (s.split(".")[1].length < 2) s += "0";
  return s;
}
const toMM = (key, v) => (LEN_KEYS.has(key) && inch() ? v * CAT.inch : v);
const errMap = () => Object.fromEntries((INFO?.errors || []).map(([f, m]) => [f, m]));

/* ------------------------------------------------------------------ icons */
const ICON = {
  flat: '<path d="M5,12 H35 L25,22 H15 Z"/><path d="M16,22 V34 M24,22 V34"/>',
  rounded: '<path d="M8,22 V14 Q8,8 14,8 H26 Q32,8 32,14 V22 Z"/><path d="M15,22 V34 M25,22 V34"/>',
  socket: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M20,12 L27,16 V24 L20,28 L13,24 V16 Z"/>',
  hex: '<path d="M20,4 L34,12 V28 L20,36 L6,28 V12 Z"/><circle cx="20" cy="20" r="10" stroke-dasharray="2 2"/>',
  none: '<circle cx="20" cy="20" r="15"/>',
  d_hex: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M20,11 L28,15.5 V24.5 L20,29 L12,24.5 V15.5 Z"/>',
  phillips: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M17,9 H23 V17 H31 V23 H23 V31 H17 V23 H9 V17 H17 Z"/>',
  jis: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M18,10 H22 V18 H30 V22 H22 V30 H18 V22 H10 V18 H18 Z"/><circle class="fill" cx="29" cy="11" r="1.6"/>',
  slot: '<circle cx="20" cy="20" r="15"/><rect class="fill" fill-opacity=".35" x="6" y="17.5" width="28" height="5"/>',
  torx: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M20.00,8.50 Q21.62,17.19 29.96,14.25 Q23.24,20.00 29.96,25.75 Q21.62,22.81 20.00,31.50 Q18.38,22.81 10.04,25.75 Q16.76,20.00 10.04,14.25 Q18.38,17.19 20.00,8.50 Z"/>',
  tamper_torx: '<circle cx="20" cy="20" r="15"/><path class="fill" fill-opacity=".35" d="M20.00,8.50 Q21.62,17.19 29.96,14.25 Q23.24,20.00 29.96,25.75 Q21.62,22.81 20.00,31.50 Q18.38,22.81 10.04,25.75 Q16.76,20.00 10.04,14.25 Q18.38,17.19 20.00,8.50 Z"/><circle cx="20" cy="20" r="2.6" fill="var(--panel)" stroke-width="1.4"/>',
  t_flat: '<path d="M12,4 V28 L16,34 H24 L28,28 V4"/>',
  t_blunt: '<path d="M12,4 V24 L17,34 H23 L28,24 V4"/>',
  t_pointed: '<path d="M12,4 V20 L20,37 L28,20 V4"/>',
};
const svgIcon = k => `<svg viewBox="0 0 40 40" fill="none" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
function lenFig(flat, on, cap, partial) {
  const head = flat ? '<path d="M18,14 H62 L48,28 H32 Z"/>' : '<path d="M22,28 V20 Q22,14 28,14 H52 Q58,14 58,20 V28 Z"/>';
  const top = flat ? 14 : 28, x0 = flat ? 62 : 48;
  const showB = on && partial, bTop = 62;
  let thr = "";   // thread hatching: whole shank, or only the lower part (partially threaded)
  for (let y = showB ? bTop + 3 : 32; y < 99; y += 5) thr += `M32,${y + 2.5} L48,${y}`;
  const bDim = showB ? `<g stroke="var(--accent)" stroke-width="1.4"><line x1="12" y1="${bTop}" x2="12" y2="104"/><line x1="8" y1="${bTop}" x2="32" y2="${bTop}" stroke-dasharray="3 2"/><line x1="8" y1="104" x2="32" y2="104" stroke-dasharray="3 2"/></g>
    <path d="M12,${bTop} l-3,6 h6 Z M12,104 l-3,-6 h6 Z" fill="var(--accent)" stroke="none"/>
    <text x="0" y="${(bTop + 104) / 2 + 4}" fill="var(--accText)" stroke="none" font-family="JetBrains Mono" font-size="11">b</text>` : "";
  return `<figure class="lenfig ${on ? "on" : ""}"><svg width="92" height="112" viewBox="0 0 96 116" role="img" aria-label="${esc(cap)}">
  <g fill="none" stroke-width="1.6" stroke-linejoin="round">${head}<path d="M32,28 V98 L35,104 H45 L48,98 V28"/></g>
  <path d="${thr}" fill="none" stroke-width="1" opacity=".7"/>
  <g stroke="var(--accent)" stroke-width="1.4"><line x1="74" y1="${top}" x2="74" y2="104"/><line x1="${x0}" y1="${top}" x2="80" y2="${top}" stroke-dasharray="3 2"/><line x1="48" y1="104" x2="80" y2="104" stroke-dasharray="3 2"/></g>
  <path d="M74,${top} l-3,6 h6 Z M74,104 l-3,-6 h6 Z" fill="var(--accent)" stroke="none"/>
  <text x="80" y="${(top + 104) / 2 + 4}" fill="var(--accText)" stroke="none" font-family="JetBrains Mono" font-size="11">L</text>${bDim}</svg>
  <figcaption>${esc(cap)}</figcaption></figure>`;
}

/* ------------------------------------------------------------------ UI pieces */
function field(key, label, opt = {}) {
  const em = errMap();
  const v = opt.value !== undefined ? opt.value : fmt(P[key], key);
  const u = opt.unit !== undefined ? opt.unit : (LEN_KEYS.has(key) ? unit() : "°");
  return `<div class="field ${em[key] ? "err" : ""} ${opt.cls || ""}"><label class="lbl" for="f_${key}">${esc(label)}</label>
    <div class="box"><input id="f_${key}" data-key="${key}" value="${esc(v)}" ${opt.ro ? "readonly" : ""} inputmode="decimal" autocomplete="off"/><span class="unit">${u}</span></div>
    ${em[key] ? `<div class="msg">${esc(em[key])}</div>` : ""}</div>`;
}
function selectBox(id, label, options, value, attr) {
  return `<div><label class="lbl" for="${id}">${esc(label)}</label><select class="sel" id="${id}" ${attr}>
    ${options.map(o => `<option value="${esc(o.v)}" ${o.v === value ? "selected" : ""} ${o.dis ? "disabled" : ""}>${esc(o.t)}</option>`).join("")}</select></div>`;
}
const chip = (selv, text, on, dis) => `<button type="button" class="chip" data-sel="${selv}" aria-pressed="${on}" ${dis ? "disabled" : ""}>${esc(text)}</button>`;
const tile = (selv, icon, text, on, dis) => `<button type="button" class="tile" data-sel="${selv}" aria-pressed="${on}" ${dis ? "disabled" : ""}>${svgIcon(icon)}${esc(text)}</button>`;
const sec = (n, t) => `<div class="sec"><span class="num">${n}</span><h2>${t}</h2></div>`;
const L = (g, k) => CAT.labels[g][k] || k;

function renderParams() {
  const em = errMap(), sys = sel.system, tt = P.ttype;
  const ttOpts = Object.keys(CAT.labels.ttype).map(k => ({ v: k, t: L("ttype", k), dis: !CAT.sizes[`${sys}|${k}`].length }));
  const sizeOpts = CAT.sizes[`${sys}|${tt}`].map(k => ({ v: k, t: k }));
  const pit = CAT.pitches[`${sys}|${tt}|${P.size}`];
  let pitchChips;
  if (tt === "machine") {
    pitchChips = ["coarse", "fine", "extra_fine"].map(k => chip(`series:${k}`, `${L("series", k)}${pit[k] ? " " + fmt(pit[k], "pitch") : ""}`, P.series === k, !pit[k])).join("")
      + chip("series:custom", "Custom", P.series === "custom", false);
  } else pitchChips = chip("series:coarse", `Fixed ${fmt(P.pitch, "pitch")}`, true, false);
  const headOuter = P.head === "hex" ? P.s : P.dk;
  const dsz = CAT.drive_sizes[`${sys}|${P.drive}`] || [];
  const tips = CAT.allowed_tips[tt];
  let headFields = "";
  if (P.head === "rounded") headFields = selectBox("s_preset", "Standard preset", Object.keys(CAT.labels.preset).map(k => ({ v: k, t: L("preset", k) })), P.preset, 'data-selkey="preset"') + field("dk", "Head dia. dk") + field("k", "Head height k") + field("r", "Top blend r");
  if (P.head === "socket") headFields = field("dk", "Head dia. dk") + field("k", "Head height k") + field("r", "Top blend r");
  if (P.head === "flat") headFields = field("dk", "Head dia. dk") + selectBox("s_angle", "Countersink angle", CAT.angles.map(a => ({ v: String(a), t: a + "°" })), String(P.angle), 'data-valkey="angle"') + field("e", "Top edge e") + field("k", "Head height k (auto)", { ro: true, value: fmt(INFO.head_k, "k") });
  if (P.head === "hex") headFields = field("s", "Across flats s") + field("k", "Head height k");
  let driveFields = "";
  if (P.drive !== "none" && P.drive !== "slot") driveFields += selectBox("s_dsize", "Drive size", dsz.map(([s, o]) => ({ v: s, t: s, dis: o > 0.8 * headOuter })), P.drive_size, 'data-selkey="drive_size"');
  if (P.drive === "slot") driveFields += field("slot_n", "Slot width n");
  if (P.drive !== "none") driveFields += field("t", "Recess depth t");
  if (P.drive === "tamper_torx") driveFields += field("pin_d", "Pin dia.");
  const advErr = ["d", "d3", "pitch", "flank", "crest"].some(k => em[k]);
  if (advErr) advOpen = true;
  $("#params").innerHTML = `
  <div class="panel">${sec("01", "SPEC")}
    <div class="grid2">${selectBox("s_ttype", "Thread type", ttOpts, tt, 'data-selkey="ttype"')}${selectBox("s_size", "Thread size", sizeOpts, P.size, 'data-selkey="size"')}</div>
    <div class="mt"><span class="lbl">Thread pitch</span><div class="chips">${pitchChips}</div></div>
    ${P.series === "custom" ? `<div class="mt">${field("pitch", "Custom pitch P")}</div>` : ""}
    <div class="mt"><span class="lbl">Thread direction</span><div class="chips">${chip("left:false", "Right hand", !P.left)}${chip("left:true", "Left hand", P.left)}</div></div>
    ${tt === "machine" ? `<label class="check mt"><input type="checkbox" id="nylok" ${P.nylok ? "checked" : ""}/><span>Nylok anti-loosening patch</span><small>Adds “Nylok” to the file name only — not modelled</small></label>` : ""}
  </div>
  <div class="panel">${sec("02", "LENGTH")}
    <div class="grid2">${field("L", "Length L")}${selectBox("s_thr", "Threading", [{ v: "full", t: "Fully threaded" }, { v: "partial", t: "Partially threaded" }], P.threading, 'data-selkey="threading"')}
    ${P.threading === "partial" ? field("b", "Thread length b") + field("shank_d", "Shank dia.") : ""}</div>
    ${P.threading === "partial" ? '<p class="hint">b = thread length, measured from the tip</p>' : ""}
    <div class="lenfigs">${lenFig(false, P.head !== "flat", "Rounded / Socket / Hex: from under head", P.threading === "partial")}${lenFig(true, P.head === "flat", "Flat: includes head", P.threading === "partial")}</div>
  </div>
  <div class="panel">${sec("03", "HEAD")}
    <div class="tiles" style="grid-template-columns:repeat(4,minmax(0,1fr))">${["flat", "rounded", "socket", "hex"].map(h => tile(`head:${h}`, h, L("head", h), P.head === h)).join("")}</div>
    <div class="grid2 mt">${headFields}</div>
  </div>
  <div class="panel">${sec("04", "DRIVE")}
    <div class="tiles" style="grid-template-columns:repeat(4,minmax(0,1fr))">${Object.keys(CAT.labels.drive).map(d => tile(`drive:${d}`, d === "hex" ? "d_hex" : d, L("drive", d), P.drive === d)).join("")}</div>
    ${driveFields ? `<div class="grid2 mt">${driveFields}</div>` : ""}
  </div>
  <div class="panel">${sec("05", "TIP")}
    <div class="tiles" style="grid-template-columns:repeat(3,minmax(0,1fr))">${["flat", "blunt", "pointed"].map(t => tile(`tip:${t}`, "t_" + t, L("tip", t), P.tip === t, !tips.includes(t))).join("")}</div>
    <div class="grid2 mt">${field("tip_len", "Tip length")}${field("tip_d", "Tip dia.")}</div>
    <p class="hint">${tt === "machine" ? "Machine threads: flat tip only" : "Tapping screws: pointed or blunt tip"}</p>
  </div>
  <button type="button" class="adv" id="advBtn" aria-expanded="${advOpen}"><span class="plus">${advOpen ? "−" : "+"}</span>Advanced thread (major / minor dia., flank angle, crest)</button>
  ${advOpen ? `<div class="panel"><div class="grid2">${field("d", "Major dia. d")}${field("d3", "Minor dia. d3")}
    ${field("pitch", "Pitch P", { ro: P.series !== "custom" })}${field("flank", "Flank angle")}${field("crest", "Crest flat")}</div>
    <p class="hint">Changing these leaves the standard. Keep crest ≥ 0.02 mm.</p></div>` : ""}`;
}

function sizeLabel() {
  const Lt = inch() ? `${+(P.L / CAT.inch).toFixed(4)}"` : `${+P.L.toFixed(3)}`;
  const tpi = Math.round(CAT.inch / P.pitch);
  if (P.ttype === "machine") return inch() ? `${P.size}-${tpi} × ${Lt}` : `${P.size} × ${+P.pitch.toFixed(3)} × ${Lt}`;
  if (P.ttype === "sheet_metal") return inch() ? `${P.size}-${tpi} AB × ${Lt}` : `${P.size} × ${Lt}`;
  if (P.ttype === "pt") return `PT ${P.size} × ${Lt}`;
  return `Delta PT ${P.size} × ${Lt}`;
}
function renderSide(keepResult) {
  const em = INFO.errors || [];
  const headTxt = P.head === "rounded" ? `Rounded ${L("preset", P.preset).split(" ")[0]}` : P.head === "flat" ? `Flat ${P.angle}°` : L("head", P.head);
  const drvTxt = P.drive === "none" ? "No drive" : `${L("drive", P.drive)}${P.drive_size ? " " + P.drive_size : ""}`;
  const desc = [L("ttype", P.ttype), headTxt, drvTxt, P.left ? "LH" : "RH", P.threading === "full" ? "Fully threaded" : "Partially threaded", L("tip", P.tip) + " tip"].concat(P.nylok ? ["Nylok"] : []).join(" · ");
  const full = Math.max(0, INFO.thread_len - P.tip_len);
  const prev = keepResult ? ($("#result")?.outerHTML || "") : "";
  $("#side").innerHTML = `
  ${em.length ? `<div class="errsum" role="alert"><b>Out of spec — model not built</b><ul>${em.map(([f, m]) => `<li>${esc(m)}</li>`).join("")}</ul></div>` : ""}
  <div class="panel partname"><p class="cap">Part name</p><p class="big">${esc(sizeLabel())}</p><p class="desc">${esc(desc)}</p></div>
  <div class="panel"><p class="cap">Thread engagement</p><p class="engage"><b>${INFO.threads.toFixed(1)}</b><span>threads</span></p>
    <p class="hint mono">Full thread ${fmt(full, "L")} ${unit()} ÷ P ${fmt(P.pitch, "pitch")}</p></div>
  <div class="panel export">
    <div class="field pn"><label class="lbl" for="f_pn">WNC P/N <span style="color:var(--muted)">(optional)</span></label>
      <div class="box"><input id="f_pn" value="${esc(P.pn || "")}" placeholder="Enter WNC part number" autocomplete="off"/></div>
      <p class="hint" style="margin-top:4px">If entered, the P/N goes at the front of the file name.</p></div>
    <div><span class="lbl">File name</span><div class="fname"><output id="fnameOut">${esc(INFO.name)}</output><span class="unit" style="color:var(--muted)">.step</span></div></div>
    <button type="button" class="btn-main" id="exportBtn" ${em.length || !built ? "disabled" : ""}>EXPORT STEP</button>
    <button type="button" class="btn-sec" id="resetBtn">Reset to standard</button>
    ${prev}
  </div>`;
}
function showResult(ok, text) {
  let el = $("#result");
  if (!el) { el = document.createElement("div"); el.id = "result"; $(".export").appendChild(el); }
  el.className = "result " + (ok ? "ok" : "bad"); el.textContent = text;
}

/* ------------------------------------------------------------------ apply results */
function apply(info, keepResult = false) {
  INFO = info; P = info.params;
  const active = document.activeElement?.id;
  renderParams(); renderSide(keepResult);
  if (active && $("#" + active) && active !== "f_pn") { /* re-focus selects/tiles after re-render */ }
  updateHud();
  scheduleBuild();
}
async function setSel(patch) {
  if ("head" in patch) {
    if (patch.head === "hex") sel.drive = "none";
    else if (patch.head === "socket" && sel.drive === "none") sel.drive = "hex";
    else if (sel.drive === "none" && P?.head === "hex") sel.drive = "phillips";
    sel.drive_size = null;
  }
  if ("drive" in patch) sel.drive_size = null;
  if ("ttype" in patch || "system" in patch) { sel.tip = null; sel.series = "coarse"; sel.custom_pitch = null; }
  if ("size" in patch || "ttype" in patch || "system" in patch) sel.drive_size = null;   // new size: its standard drive size
  if (("size" in patch || "ttype" in patch || "system" in patch) && !userL) sel.L = null;
  if ("system" in patch) { userL = false; sel.L = null; if (!CAT.sizes[`${patch.system}|${sel.ttype}`].length) sel.ttype = "machine"; }
  if ("system" in patch || "ttype" in patch) {
    const sys = patch.system || sel.system, tt = patch.ttype || sel.ttype;
    const want = (DEF_SIZE[sys] || {})[tt];
    sel.size = CAT.sizes[`${sys}|${tt}`].includes(want) ? want : null;
    if ("size" in patch) delete patch.size;
  }
  if ("series" in patch && patch.series === "custom" && !sel.custom_pitch) sel.custom_pitch = P.pitch;
  Object.assign(sel, patch);
  apply(await call("defaults", sel));
}
async function setVal(key, raw) {
  const v = parseFloat(String(raw).replace(",", "."));
  if (isNaN(v)) { apply(INFO); return; }
  const mm = toMM(key, v);
  if (key === "L") { sel.L = mm; userL = true; }
  if (key === "pitch" && P.series === "custom") { await setSel({ custom_pitch: mm }); return; }
  const p = { ...P, [key]: mm };
  apply(await call("evaluate", p));
}

/* ------------------------------------------------------------------ events */
$("#params").addEventListener("click", e => {
  const b = e.target.closest("[data-sel]");
  if (b && !b.disabled) {
    const [k, v] = b.dataset.sel.split(":");
    setSel({ [k]: v === "true" ? true : v === "false" ? false : v });
  }
  if (e.target.closest("#advBtn")) { advOpen = !advOpen; renderParams(); }
});
$("#params").addEventListener("change", e => {
  const t = e.target;
  if (t.id === "nylok") { setSel({ nylok: t.checked }); return; }
  if (t.dataset.selkey) setSel({ [t.dataset.selkey]: t.value });
  else if (t.dataset.valkey) { const p = { ...P, [t.dataset.valkey]: parseFloat(t.value) }; sel.angle = parseFloat(t.value); call("evaluate", p).then(apply); }
  else if (t.dataset.key && !t.readOnly) setVal(t.dataset.key, t.value);
});
$("#params").addEventListener("keydown", e => { if (e.key === "Enter" && e.target.dataset.key) e.target.blur(); });
let pnTimer = null;
$("#side").addEventListener("input", e => {
  if (e.target.id !== "f_pn") return;
  sel.pn = e.target.value; P.pn = e.target.value;
  clearTimeout(pnTimer);
  pnTimer = setTimeout(async () => { const info = await call("evaluate", P); INFO = info; P = info.params; $("#fnameOut").textContent = info.name; }, 150);
});
$("#side").addEventListener("click", async e => {
  if (e.target.id === "resetBtn") { sel.drive_size = null; sel.angle = null; setSel({}); }   // standard drive size + head; keeps type, size, L
  if (e.target.id === "exportBtn") {
    const btn = e.target; btn.disabled = true; btn.textContent = "CHECKING…";
    try {
      const r = await call("export", P);
      if (r.cancelled) showResult(true, "Export cancelled.");
      else if (r.ok) showResult(true, `${r.message}\n${r.path}\nGap ≤ ${Math.max(r.report.gap_edge, r.report.gap_vertex).toExponential(1)} mm · single solid · re-import OK`);
      else showResult(false, r.message);
    } catch (err) { showResult(false, String(err)); }
    btn.disabled = false; btn.textContent = "EXPORT STEP";
  }
});
$("#sysMetric").onclick = () => { if (sel.system !== "metric") { setUnitBtns("metric"); setSel({ system: "metric" }); } };
$("#sysInch").onclick = () => { if (sel.system !== "inch") { setUnitBtns("inch"); setSel({ system: "inch" }); } };
function setUnitBtns(s) { $("#sysMetric").setAttribute("aria-pressed", s === "metric"); $("#sysInch").setAttribute("aria-pressed", s === "inch"); }

/* theme */
const MOON = '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="var(--accent)" stroke-width="1.8" aria-hidden="true"><path d="M14.5,11.5 A6.5,6.5 0 1 1 6.5,3.5 A5,5 0 0 0 14.5,11.5 Z"/></svg>NIGHT';
const SUN = '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="var(--accText)" stroke-width="1.8" aria-hidden="true"><circle cx="9" cy="9" r="3.5"/><path d="M9,1 V3 M9,15 V17 M1,9 H3 M15,9 H17 M3.3,3.3 L4.7,4.7 M13.3,13.3 L14.7,14.7 M3.3,14.7 L4.7,13.3 M13.3,4.7 L14.7,3.3"/></svg>DAY';
function setTheme(t) {
  document.body.dataset.theme = t; $("#themeBtn").innerHTML = t === "night" ? MOON : SUN;
  try { localStorage.setItem("screwgen-theme", t); } catch (e) {}
  if (mesh) mesh.material.color.set(t === "night" ? 0xb8bcc4 : 0x9aa0a8);
}
$("#themeBtn").onclick = () => setTheme(document.body.dataset.theme === "night" ? "day" : "night");

/* ------------------------------------------------------------------ 3D preview */
const canvas = $("#canvas3d"), view = $(".col-view");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(window.devicePixelRatio);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 5000); camera.up.set(0, 0, 1);
const topCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.01, 1000); topCam.up.set(0, 1, 0); topCam.layers.enable(1);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
const hemi = new THREE.HemisphereLight(0xffffff, 0x60646c, 1.5); scene.add(hemi);
const key = new THREE.DirectionalLight(0xffffff, 1.6); scene.add(key);
const rim = new THREE.DirectionalLight(0xffffff, 0.6); rim.position.set(-30, 40, -10); scene.add(rim);
let mesh = null, edges = null, bbox = null, currentView = "iso";
function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(view);
function setView(v) {
  currentView = v === "fit" ? currentView : v;
  document.querySelectorAll(".vbtn").forEach(b => b.classList.toggle("on", b.dataset.view === currentView));
  if (!bbox) return;
  const c = bbox.getCenter(new THREE.Vector3()), r = bbox.getBoundingSphere(new THREE.Sphere()).radius;
  const dir = { iso: [1, -1.15, 0.75], front: [0, -1, 0.0001], top: [0.0001, -0.0001, 1] }[currentView];
  const dist = r / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 1.12;
  camera.up.set(0, currentView === "top" ? 1 : 0, currentView === "top" ? 0 : 1);
  camera.position.copy(c).add(new THREE.Vector3(...dir).normalize().multiplyScalar(dist));
  controls.target.copy(c); controls.update();
}
document.querySelectorAll(".vbtn").forEach(b => b.onclick = () => setView(b.dataset.view));
function b64(b) { const s = atob(b), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return u.buffer; }
function showMesh(res) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(b64(res.verts)), 3));
  g.setIndex(new THREE.BufferAttribute(new Uint32Array(b64(res.tris)), 1));
  g.computeVertexNormals(); g.computeBoundingBox();
  const first = !mesh;
  if (mesh) { scene.remove(mesh); mesh.geometry.dispose(); }
  if (edges) { scene.remove(edges); edges.geometry.dispose(); }
  // the model's real B-rep edges (from the CAD kernel), drawn as black solid lines like a CAD program
  const eg = new THREE.BufferGeometry();
  eg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(b64(res.edges || "")), 3));
  edges = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({ color: 0x000000 }));
  scene.add(edges);
  mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: document.body.dataset.theme === "night" ? 0xb8bcc4 : 0x9aa0a8, metalness: 0.45, roughness: 0.38,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }));   // keeps the lines on top of the surface
  scene.add(mesh); bbox = g.boundingBox;
  if (first) setView("iso");
}
function loop() {
  requestAnimationFrame(loop);
  controls.update();
  key.position.copy(camera.position).add(new THREE.Vector3(10, -10, 20));
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setScissorTest(false); renderer.setViewport(0, 0, w, h); renderer.render(scene, camera);
  if (mesh && bbox && !INFO?.errors?.length) {
    const s = 150, x = w - 14 - s, y = 14 + 22, ext = (P.head === "hex" ? P.s / Math.cos(Math.PI / 6) : P.dk) * 0.58;
    topCam.left = -ext; topCam.right = ext; topCam.top = ext; topCam.bottom = -ext; topCam.updateProjectionMatrix();
    topCam.position.set(0, 0, bbox.max.z + 50); topCam.lookAt(0, 0, 0);
    renderer.setScissorTest(true); renderer.setScissor(x, y, s, s); renderer.setViewport(x, y, s, s);
    key.position.set(ext * 3, -ext * 3, bbox.max.z + ext * 2.2); hemi.intensity = 0.55;   // raking light shows the recess
    renderer.render(scene, topCam); renderer.setScissorTest(false); hemi.intensity = 1.5;
  }
}
loop();

/* ------------------------------------------------------------------ building */
let buildGen = 0, buildTimer = null, lastKey = "", busyT0 = 0, busyTick = null;
function paramKey(p) { const { pn, nylok, ...rest } = p; return JSON.stringify(rest); }   // P/N and Nylok only change the file name
function setBusy(on, text) {
  const el = $("#busy"); el.classList.toggle("on", on);
  clearInterval(busyTick);
  if (on) { busyT0 = performance.now(); const f = () => el.textContent = `${text} ${((performance.now() - busyT0) / 1000).toFixed(1)} s`; f(); busyTick = setInterval(f, 100); }
}
function updateHud() {
  const errs = INFO.errors || [];
  $("#oos").classList.toggle("on", errs.length > 0);
  $("#oosText").textContent = errs.length ? "Out of spec: " + errs.map(e => e[1]).join(" · ") : "";
  if (mesh) mesh.visible = !errs.length;
  if (edges) edges.visible = !errs.length;
  const headD = P.head === "hex" ? `s ${fmt(P.s, "s")}` : `dk ${fmt(P.dk, "dk")}`;
  $("#hud").innerHTML = `<span class="dim">${headD} · k ${fmt(INFO.head_k, "k")} · L ${fmt(P.L, "L")} ${unit()}</span>`;
}
function scheduleBuild() {
  if (INFO.errors?.length) { built = false; return; }
  const k = paramKey(P);
  if (k === lastKey) {   // the model on screen already matches (e.g. a value went out of spec and came back)
    clearTimeout(buildTimer); buildGen++; setBusy(false); built = true;
    const b = $("#exportBtn"); if (b) b.disabled = false; return;
  }
  clearTimeout(buildTimer);
  buildTimer = setTimeout(() => doBuild(k), 250);
}
async function doBuild(k) {
  const gen = ++buildGen; built = false;
  const b = $("#exportBtn"); if (b) b.disabled = true;
  setBusy(true, "Building…");
  const res = await call("build", P);
  if (gen !== buildGen) return;            // a newer build was requested meanwhile
  setBusy(false);
  if (!res.ok) {
    $("#oos").classList.add("on");
    $("#oosText").textContent = res.build_error ? "Could not build this combination:\n" + res.build_error.split("\n").slice(-3).join(" ") : "Out of spec";
    return;
  }
  showMesh(res); lastKey = k; built = true;
  document.body.dataset.builds = String((+document.body.dataset.builds || 0) + 1);
  const eb = $("#exportBtn"); if (eb) eb.disabled = !!(INFO.errors && INFO.errors.length);
}

/* ------------------------------------------------------------------ start */
(async function start() {
  let t = "night"; try { t = localStorage.getItem("screwgen-theme") || "night"; } catch (e) {}
  setTheme(t);
  try {
    await detectBridge();
    CAT = await call("catalog");
    apply(await call("defaults", sel));
    // show the default model first (bundled preview, no CAD kernel needed), then load the kernel
    if (!INFO.errors?.length) { clearTimeout(buildTimer); await doBuild(paramKey(P)); }
    $("#kstat").textContent = "Loading CAD kernel…";
    const k = await call("kernel_status");
    $("#kdot").className = "dot " + (k.ok ? "ok" : "bad");
    $("#kstat").textContent = k.ok ? `CAD kernel ready ${k.seconds.toFixed(1)} s` : "CAD kernel failed to load — see screwgen.log";
  } catch (err) {
    $("#kdot").className = "dot bad"; $("#kstat").textContent = String(err);
    $("#params").innerHTML = `<div class="errsum">${esc(err.stack || err)}</div>`;
  }
})();
