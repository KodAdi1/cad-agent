"use strict";
// cad-agent UI (English; a Turkish option comes later). Agent texts are inserted with textContent only (never as HTML).
// The agents answer in Turkish protocol values (verdict, importance, item result, variable source); L() maps them.
const TOKEN = document.querySelector('meta[name="cad-token"]').content;
let startChoiceTouched = false;   // per-run CAD / model chosen by the user (else they follow the settings)
const STEPS = ["girdi", "analiz", "onay", "kurma", "gorsel", "bitti"];
const CAD_NAME = { fusion: "Fusion", solidworks: "SolidWorks", genel: "any CAD" };
const TITLES = { analiz: "Analysing the images", kurma: "Building in the CAD and checking the measurements",
                 gorsel: "Visual check", onay: "Approval gate", girdi: "Inputs", bitti: "Result" };
const LABEL = { uyumlu: "matches", "farklı": "different", belirsiz: "undecided", "önemli": "major", "küçük": "minor",
                "görüldü": "seen", "görünmüyor": "not visible", VARSAYIM: "assumed", verildi: "given",
                gorselden: "from images", turetildi: "derived" };
const L = (v) => LABEL[v] || v;
const $ = (id) => document.getElementById(id);
const IMG = /\.(png|jpe?g)$/i;
let current = null, gateKey = null, resultKey = null, inputsKey = null;

function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v; else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n[k] = v; else n.setAttribute(k, v);
  }
  for (const c of children) if (c != null) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}
const show = (id, on) => $(id).classList.toggle("hidden", !on);

async function api(method, path, body, raw) {
  const opts = { method, headers: { "X-Cad-Token": TOKEN } };
  if (raw !== undefined) opts.body = raw;
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}
const act = (fn) => async (...a) => { try { await fn(...a); await poll(); } catch (e) { alert(e.message); } };
const fileUrl = (parca, abs) => {
  const p = String(abs).replace(/\\/g, "/"); const i = p.lastIndexOf(`/${parca}/`);
  return i < 0 ? null : `/files/${parca}/${p.slice(i + parca.length + 2)}?t=${encodeURIComponent(TOKEN)}`;
};
const inputUrl = (parca, name) => `/files/${parca}/girdi/${encodeURIComponent(name)}?t=${encodeURIComponent(TOKEN)}`;

// -- theme -----------------------------------------------------------------------------------------------
function setTheme(t) { document.documentElement.dataset.theme = t; localStorage.setItem("cad-theme", t); }
setTheme(localStorage.getItem("cad-theme") || "dark");
$("btn-theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

// -- status and settings ---------------------------------------------------------------------------------
async function check() {
  try {
    const c = await api("GET", "/api/check");
    const b = $("chip-bridge"), k = $("chip-claude");
    b.textContent = c.bridge.alive ? `Fusion bridge ${c.bridge.version}` : "Fusion bridge not running";
    b.className = "dot " + (c.bridge.alive ? "ok" : "bad");
    const s = $("chip-sw"), sw = c.solidworks || {};
    s.textContent = sw.running ? "SolidWorks open" : sw.installed ? "SolidWorks not open" : "SolidWorks not installed";
    s.className = "dot " + (sw.running ? "ok" : c.cad === "solidworks" ? "bad" : "");
    k.textContent = c.claude.installed ? "Claude Code ready" : "Claude Code missing (docs/kurulum.md)";
    k.className = "dot " + (c.claude.installed ? "ok" : "bad");
    $("btn-settings").textContent = `⚙ ${c.mode === "api_key" ? "API key" : "Subscription"} · ${c.model} · ${CAD_NAME[c.cad] || c.cad}`;
    if (!startChoiceTouched) {   // the per-run choice starts from the defaults until the user changes it
      $("run-cad").value = c.cad;
      $("run-model").value = c.model;
      $("run-lang").value = c.lang || "tr";
    }
    if ($("settings").classList.contains("hidden")) {
      $("model").value = c.model;
      $("cad").value = c.cad;
      $("lang").value = c.lang || "tr";
      for (const r of document.querySelectorAll('input[name="mode"]')) r.checked = r.value === c.mode;
      show("key-row", c.mode === "api_key");
    }
  } catch (e) { /* the next poll shows it */ }
}
$("btn-settings").onclick = () => $("settings").classList.toggle("hidden");
for (const r of document.querySelectorAll('input[name="mode"]')) r.onchange = () => show("key-row", r.value === "api_key" && r.checked);
$("btn-save-settings").onclick = act(async () => {
  const mode = document.querySelector('input[name="mode"]:checked')?.value || "subscription";
  await api("POST", "/api/settings", { mode, model: $("model").value, cad: $("cad").value, lang: $("lang").value,
                                        api_key: mode === "api_key" ? $("api-key").value : "" });
  $("api-key").value = ""; $("settings").classList.add("hidden"); await check();
});

// -- inputs and output folder ----------------------------------------------------------------------------
$("btn-new").onclick = act(async () => {
  await api("POST", "/api/new", { parca: $("parca").value.trim() });
  gateKey = resultKey = inputsKey = null;
  const dir = localStorage.getItem("cad-model-dir");
  if (dir) { $("model-dir").value = dir; try { await api("POST", "/api/model-dir", { path: dir }); } catch (e) { /* folder gone */ } }
});
async function upload(files) {
  for (const f of files) {
    try { await api("PUT", `/api/upload?name=${encodeURIComponent(f.name)}`, undefined, f); }
    catch (e) { alert(`${f.name}: ${e.message}`); }
  }
  await poll();
}
$("files").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };
const drop = $("drop");
drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); upload([...e.dataTransfer.files]); };
async function saveText() {   // 11-30: the description of a part drawn from words only, or the extra dimensions
  const text = $("olculer").value.trim(); if (!text) return false;
  await api("PUT", "/api/upload?name=olculer.md", undefined, new Blob([text + "\n"], { type: "text/markdown" }));
  $("olculer").value = "";
  return true;
}
$("btn-olculer").onclick = act(async () => { if (!(await saveText())) throw new Error("the text is empty"); });
const setDir = async (path) => { await api("POST", "/api/model-dir", { path }); if (path) localStorage.setItem("cad-model-dir", path); else localStorage.removeItem("cad-model-dir"); };
$("btn-dir").onclick = act(() => setDir($("model-dir").value.trim()));
$("btn-pick").onclick = act(async () => {
  const r = await api("POST", "/api/pick-folder", { initial: $("model-dir").value.trim() });
  if (r.path) { $("model-dir").value = r.path; localStorage.setItem("cad-model-dir", r.path); }
});
for (const id of ["run-cad", "run-model", "run-lang"]) $(id).onchange = () => { startChoiceTouched = true; renderSkills(); };
$("btn-start").onclick = act(async () => {
  await saveText();   // text typed but not saved yet goes in with the run
  return api("POST", "/api/start", { cad: $("run-cad").value, model: $("run-model").value, lang: $("run-lang").value,
                                     effort: $("run-effort").value || null, skills: [...selectedSkills] });
});

// -- skills (Faz E): recipes the user attaches to a run; none is selected by default -------------------------
let skills = [];
const selectedSkills = new Set();
async function loadSkills() {
  try { skills = (await api("GET", "/api/skills")).skills; } catch (e) { skills = []; }
  for (const id of [...selectedSkills]) if (!skills.some((s) => s.id === id)) selectedSkills.delete(id);
  renderSkills();
}
function renderSkills() {
  const cad = $("run-cad").value, lang = $("run-lang").value;
  const tag = (s) => `${CAD_NAME[s.cad] || s.cad}, ${(s.lang || "tr").toUpperCase()}`;   // 11-30: the skill's language
  $("skill-list").replaceChildren(...(skills.length ? skills.map((s) => {
    const box = el("input", { type: "checkbox" }); box.checked = selectedSkills.has(s.id);
    box.onchange = () => { if (box.checked) selectedSkills.add(s.id); else selectedSkills.delete(s.id); renderSkills(); };
    return el("label", { class: "radio", title: s.description || s.id }, box, ` ${s.name} [${tag(s)}]`);
  }) : [el("span", { class: "hint", text: "no skills yet" })]));
  const off = skills.filter((s) => selectedSkills.has(s.id) && s.cad !== "genel" && s.cad !== cad);
  const otherLang = skills.filter((s) => selectedSkills.has(s.id) && (s.lang || "tr") !== lang);
  $("skill-warn").textContent = [off.length ? `Not for ${CAD_NAME[cad] || cad}: ${off.map((s) => s.name).join(", ")}` : "",
    otherLang.length ? `Written for the other agent language: ${otherLang.map((s) => `${s.name} [${(s.lang || "tr").toUpperCase()}]`).join(", ")}` : ""]
    .filter(Boolean).join(" · ");
  $("skill-manage").replaceChildren(...skills.map((s) => el("li", {}, `${s.name} [${tag(s)}, ${s.source === "yerel" ? "yours" : "project"}] — ${s.description || s.id} `,
    el("button", { class: "mini", type: "button", text: "View", onclick: act(async () => {
      const r = await fetch(`/api/skills/view?id=${encodeURIComponent(s.id)}`, { headers: { "X-Cad-Token": TOKEN } });
      $("skill-preview").textContent = await r.text(); show("skill-preview", true); }) }),
    s.source === "yerel" ? el("button", { class: "mini", type: "button", text: "Remove",
      onclick: act(async () => { if (confirm(`Move ${s.name} to skills_local/_kaldirilan/?`)) { await api("POST", "/api/skills/remove", { id: s.id }); await loadSkills(); } }) }) : null)));
}
$("skill-file").onchange = act(async (e) => {
  const f = e.target.files[0]; e.target.value = "";
  if (f) { await api("PUT", `/api/skills/upload?name=${encodeURIComponent(f.name)}`, undefined, f); await loadSkills(); }
});

function renderInputs(run) {
  const key = JSON.stringify([run.parca, run.inputs, run.removed, run.status]);
  if (key === inputsKey) return; inputsKey = key;
  const editable = run.status === "girdi";
  $("inputs").replaceChildren(...run.inputs.map((name) => el("div", { class: "tile" },
    el("div", { class: "thumb" }, IMG.test(name) ? el("img", { src: inputUrl(run.parca, name), alt: name, loading: "lazy" }) : "📄"),
    el("div", { class: "name", title: name, text: name }),
    editable ? el("button", { class: "mini", type: "button", title: "Remove (kept aside, not deleted)", text: "✕",
                              onclick: act(() => api("POST", "/api/input/remove", { name })) }) : null)));
  show("removed-box", run.removed.length > 0);
  $("removed").replaceChildren(...run.removed.map((name) => el("span", {}, name,
    editable ? el("button", { class: "mini", type: "button", text: "Restore", onclick: act(() => api("POST", "/api/input/restore", { name })) }) : null)));
}

// -- approval gate ---------------------------------------------------------------------------------------
function renderGate(run) {
  const g = run.gate, a = run.analysis || {};
  const sum = $("gate-summary"); sum.replaceChildren();
  if (a.ozet) sum.append(el("p", { text: a.ozet }));
  if ((a.gorsel_bulgular || []).length) sum.append(el("ul", {}, ...a.gorsel_bulgular.map((x) => el("li", { text: x }))));
  const ch = $("gate-changes"); ch.replaceChildren();
  if (g.changes && g.changes.length) ch.append(el("div", { class: "changes" }, el("b", { text: `Correction round ${run.round}: changes` }),
    el("ul", {}, ...g.changes.map((x) => el("li", { text: x })))));
  const q = $("gate-questions"); q.replaceChildren();
  g.uncertainties.forEach((u, i) => q.append(el("div", { class: "question" }, el("span", { text: `Open question: ${u}` }),
    el("input", { "data-unc": String(i), placeholder: "your answer (leave empty if it is fine as it is)" }))));
  const tb = $("gate-vars").tBodies[0]; tb.replaceChildren();
  for (const v of g.variables) {
    let value;
    if (v.expr != null) value = el("span", {}, el("code", { text: v.expr }), el("span", { class: "derived", "data-derived": v.name }));
    else {
      value = el("input", { class: "val", "data-var": v.name, "data-orig": String(v.value), value: String(v.value), inputmode: "decimal" });
      value.oninput = () => { value.classList.toggle("changed", value.value.trim() !== value.dataset.orig); schedulePreview(); };
    }
    const srcClass = v.source === "VARSAYIM" ? "src assumed" : v.source === "verildi" ? "src given" : "src";
    const row = el("tr", { class: v.source === "VARSAYIM" ? "assumed" : "", "data-name": v.name }, el("td", { text: v.name }),
      el("td", {}, value), el("td", { text: v.unit }), el("td", {}, el("span", { class: srcClass, text: L(v.source) })),
      el("td", { text: v.note || "" }));
    row.onmouseenter = () => highlight(lit(v.name), true, v.name);
    row.onmouseleave = () => { highlight(lit(v.name), false, v.name); applyPin(); };
    row.onclick = (ev) => { if (!ev.target.closest("input")) pin(pinned === v.name ? null : v.name); };
    tb.append(row);
  }
  $("gate-features").replaceChildren(...g.features.map((f) => el("li", { text: `${f.id} (${f.type}) ${f.text} ${f.fields}` })));
  const plan = g.plan || [], mat = g.material;
  show("gate-plan-box", plan.length > 0 || !!mat);
  $("gate-plan").replaceChildren(...plan.map((x) => el("li", { text: x })));
  $("gate-material").textContent = mat ? `Material: ${mat.name} (assigned by name from the CAD library)`
    : "Material: not on the drawing, none assigned";
  $("gate-warnings").replaceChildren(...g.warnings.map((w) => el("li", { text: w })));
  $("gate-edit").textContent = g.edit_test?.variable ? `Edit test after the build: ${g.edit_test.variable} = ${g.edit_test.value}` : "";
  $("gate-note").value = "";
  if (pinned && !g.variables.some((v) => v.name === pinned)) pinned = null;
  refreshPreview();
}

// -- sketch preview at the gate (11-29, branch onizleme). Off: no request, the gate works as before. ----------------
const PREVIEW_KEY = "cad-sketch-preview";
const previewOn = () => localStorage.getItem(PREVIEW_KEY) !== "off";
let previewTimer = null, previewSeq = 0, previewLinks = {};
let pinned = null;   // 11-29 (user): a clicked value stays lit while the table is scrolled (click again or Esc: off)
const lit = (name) => previewLinks[name] || [name];
function pin(name) {
  if (pinned) highlight(lit(pinned), false, pinned);
  pinned = name;
  applyPin();
}
function applyPin() {
  for (const r of document.querySelectorAll("#gate-vars tr[data-name]")) r.classList.toggle("pinned", r.dataset.name === pinned);
  if (pinned) highlight(lit(pinned), true, pinned);
}
document.addEventListener("keydown", (ev) => { if (ev.key === "Escape" && pinned) pin(null); });
$("gate-preview-on").checked = previewOn();
$("gate-preview-on").onchange = () => { localStorage.setItem(PREVIEW_KEY, $("gate-preview-on").checked ? "on" : "off"); refreshPreview(); };
function schedulePreview() { clearTimeout(previewTimer); previewTimer = setTimeout(refreshPreview, 300); }
function tableValues() {
  const values = {};
  for (const i of document.querySelectorAll("#gate-vars input[data-var]")) if (i.value.trim() !== "") values[i.dataset.var] = i.value.trim();
  return values;
}
const num = (x) => String(Number(Number(x).toFixed(3)));
async function refreshPreview() {
  const on = previewOn(), box = $("gate-preview"), probs = $("gate-preview-problems");
  show("gate-preview", on); show("gate-preview-problems", on);
  if (!on || !current || !current.gate) {
    box.replaceChildren(); probs.replaceChildren();
    for (const d of document.querySelectorAll("#gate-vars [data-derived]")) d.textContent = "";
    return;
  }
  const seq = ++previewSeq;
  let data;
  try { data = await api("POST", "/api/gate/preview", { values: tableValues() }); }
  catch (e) { if (seq === previewSeq) probs.replaceChildren(el("li", { text: `Preview: ${e.message}` })); return; }
  if (seq !== previewSeq) return;   // a newer request is on its way
  previewLinks = data.links || {};
  const doc = new DOMParser().parseFromString(data.overview.svg, "image/svg+xml");
  box.replaceChildren(...(doc.querySelector("parsererror") ? []
    : [el("div", { class: "sheet" }, document.importNode(doc.documentElement, true))]));
  probs.replaceChildren(...data.problems.map((p) => el("li", { text: p })));
  for (const d of document.querySelectorAll("#gate-vars [data-derived]")) {
    const v = data.values[d.dataset.derived];
    d.textContent = v == null ? "" : ` = ${num(v)}`;
  }
  for (const gr of box.querySelectorAll("g[data-vars]")) {
    const names = gr.dataset.vars.split(" ");
    gr.onmouseenter = () => highlight(names, true);
    gr.onmouseleave = () => highlight(names, false);
    gr.onclick = () => {   // jump to the first value of the table this dimension follows
      const input = names.map((n) => document.querySelector(`#gate-vars input[data-var="${CSS.escape(n)}"]`)).find(Boolean);
      if (input) { input.focus(); input.select(); }
    };
  }
  applyPin();   // the new drawing keeps the pinned value lit
}
// names: what the drawing shows (the value itself, or the derived values that use it: server "links"); row: the
// hovered table row (else the rows of names)
function highlight(names, on, row) {
  for (const gr of document.querySelectorAll("#gate-preview g[data-vars]")) {
    const vs = gr.dataset.vars.split(" ");
    if (names.some((n) => vs.includes(n))) gr.classList.toggle("hl", on);
  }
  const rows = row ? [row] : names;
  for (const r of document.querySelectorAll("#gate-vars tr[data-name]")) if (rows.includes(r.dataset.name)) r.classList.toggle("hl", on);
}
function gateAnswers(action) {
  const values = {}, answers = [];
  const assumed = new Set(current.gate.questions.map((q) => q.name));
  for (const i of document.querySelectorAll("#gate-vars input[data-var]")) {
    if (assumed.has(i.dataset.var) || i.value.trim() !== i.dataset.orig) values[i.dataset.var] = i.value.trim();
  }
  const unc = current.gate.uncertainties;
  for (const i of document.querySelectorAll("#gate-questions input[data-unc]")) answers.push({ soru: unc[+i.dataset.unc], cevap: i.value.trim() });
  return { action, values, answers, note: $("gate-note").value.trim() };
}
$("btn-approve").onclick = act(() => api("POST", "/api/gate", gateAnswers("onayla")));
$("btn-fix").onclick = act(() => {
  const b = gateAnswers("duzelt");
  if (!b.note && !b.answers.some((x) => x.cevap)) throw new Error("what should be fixed? write a note or answer an open question (value edits only need 'Approve and build')");
  return api("POST", "/api/gate", b);
});
$("btn-cancel").onclick = act(() => confirm("Cancel this run?") ? api("POST", "/api/gate", { action: "iptal" }) : null);
$("btn-visual-fix").onclick = act(() => api("POST", "/api/gate", { action: "duzelt", note: $("visual-note").value.trim() }));
$("btn-visual-done").onclick = act(() => api("POST", "/api/gate", { action: "bitir" }));

// -- result ----------------------------------------------------------------------------------------------
function renderResult(run) {
  const titles = { bitti: "Done", durdu: "Stopped — round limit", hata: "Something went wrong", iptal: "Cancelled",
                   bekliyor: "Visual check — your decision" };
  $("result-title").textContent = titles[run.status] || "Result";
  $("result-msg").textContent = run.message || "";
  const badge = $("verdict"), v = run.visual;
  show("verdict", !!v);
  if (v) { badge.textContent = L(v.verdict); badge.className = "badge " + (v.verdict === "uyumlu" ? "ok" : "bad"); }
  const vis = $("visual"); vis.replaceChildren();
  if (v) {
    if (v.ozet) vis.append(el("p", { text: v.ozet }));
    if ((v.items || []).length) vis.append(el("div", { class: "table-wrap" }, el("table", {}, el("tbody", {}, ...v.items.map((i) =>
      el("tr", {}, el("td", { text: i.no }), el("td", {}, el("span", { class: "src " + (i.sonuc === "farklı" ? "assumed" : "given"), text: L(i.sonuc) })),
        el("td", { text: i.not || "" })))))));
    if ((v.ek_bulgular || []).length) vis.append(el("ul", { class: "small" }, ...v.ek_bulgular.map((b) => el("li", { text: `(${L(b.onem)}) ${b.not}` }))));
  }
  const files = run.build?.files || [];
  const pngs = files.filter((f) => IMG.test(f)).map((f) => ({ f, url: fileUrl(run.parca, f) })).filter((x) => x.url);
  show("preview", pngs.length > 0);
  const pick = (x, img) => {
    $("preview-img").src = x.url; $("preview-cap").textContent = x.f.split(/[\\/]/).slice(-2).join("/");
    for (const t of $("views").children) t.classList.toggle("sel", t === img);
  };
  $("views").replaceChildren(...pngs.map((x) => { const img = el("img", { src: x.url, alt: x.f.split(/[\\/]/).pop(), loading: "lazy" }); img.onclick = () => pick(x, img); return img; }));
  const iso = pngs.findIndex((x) => /iso\.png$/i.test(x.f));
  if (pngs.length) pick(pngs[iso >= 0 ? iso : 0], $("views").children[iso >= 0 ? iso : 0]);
  const list = $("result-files"); list.replaceChildren();
  for (const f of [run.build?.report, run.spec, ...files.filter((f) => !IMG.test(f))].filter(Boolean)) {
    const url = /\.(md|json)$/i.test(f) ? fileUrl(run.parca, f) : null;
    list.append(el("li", {}, url ? el("a", { href: url, target: "_blank", rel: "noopener", text: f }) : f));
  }
  show("undecided", run.status === "bekliyor" && run.step === "gorsel");
}

// -- main loop -------------------------------------------------------------------------------------------
function render(state) {
  const run = state.run; current = run;
  const status = run ? run.status : "yok", step = run ? run.step : "girdi";
  for (const li of $("steps").children) {
    const i = STEPS.indexOf(li.dataset.step), j = STEPS.indexOf(step);
    li.className = i < j || status === "bitti" ? "done" : i === j && run ? "now" : "";
  }
  show("upload-area", status === "girdi");
  show("start-row", status === "girdi");
  show("skills-area", status === "girdi" && !!run);
  show("out-area", !!run && !["bitti", "iptal"].includes(status));
  if (run) {
    renderInputs(run);
    $("model-dir-now").textContent = `${run.cad === "solidworks" ? "SLDPRT" : "f3d"}/STEP go to: ${run.model_dir || `outputs/${run.parca}/`}`;
    if (!$("model-dir").value && run.model_dir) $("model-dir").value = run.model_dir;
  }
  $("btn-new").disabled = status === "calisiyor";
  show("panel-progress", status === "calisiyor");
  if (status === "calisiyor") {
    $("progress-title").textContent = step === "kurma" ? `Building in ${CAD_NAME[run.cad] || "the CAD"} and checking the measurements`
                                                       : TITLES[step] || "Working";
    $("progress-msg").textContent = run.message || "";
  }
  const atGate = status === "bekliyor" && step === "onay";
  show("panel-gate", atGate);
  if (atGate) { const key = JSON.stringify([run.spec, run.gate]); if (key !== gateKey) { gateKey = key; renderGate(run); } }
  const ended = ["bitti", "durdu", "hata", "iptal"].includes(status) || (status === "bekliyor" && step === "gorsel");
  show("panel-result", ended);
  if (ended) { const key = JSON.stringify([run.status, run.visual, run.build, run.message]); if (key !== resultKey) { resultKey = key; renderResult(run); } }
  const log = $("log"), atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 5;
  log.textContent = (run ? run.log : []).map((l) => `[${l.t}] ${l.step}: ${l.text}`).join("\n");
  if (atBottom) log.scrollTop = log.scrollHeight;
  const u = run?.usage;
  $("usage").textContent = u && u.calls ? `${u.calls} agent calls · ${u.input_tokens.toLocaleString("en")} in / ${u.output_tokens.toLocaleString("en")} out tokens · $${u.cost_usd}` : "";
}
async function poll() { try { render(await api("GET", "/api/state")); } catch (e) { $("progress-msg").textContent = "Cannot reach the server: " + e.message; } }
poll(); check(); loadSkills();
setInterval(poll, 1500); setInterval(check, 10000);
