"use strict";
const $ = (id) => document.getElementById(id);
const CFG = JSON.parse($("cfg").textContent);
const CSRF = document.querySelector('meta[name="csrf"]').content;
const H = { "X-CSRF-Token": CSRF };
const REPORT = CFG.report, N = CFG.months, INPUTS = CFG.inputs;
const FY = CFG.period === "fy", STEP = FY ? 12 : 1;      // yearly reports: rows are financial years, keyed by their April
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const ICON_UP = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V5"/><path d="M7 9l5-5 5 5"/><path d="M5 20h14"/></svg>';

let target = CFG.default_month;   // report month, "YYYY-MM"
const rowState = {};              // month -> { slots: { kind: {file, status, msg} } }  (files stay only in this page)

// Build DOM safely: text is always set as text, never as HTML (file names come from the user).
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else e.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) e.append(kid);
  return e;
}
const num = (n) => Number(n).toLocaleString("en-IN");
const size = (b) => (b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB");
const lab = (m) => (FY ? `FY ${m.slice(0, 4)}-${String((+m.slice(0, 4) + 1) % 100).padStart(2, "0")}` : `${MON[+m.slice(5) - 1]}-${m.slice(2, 4)}`);
const shift = (m, d) => { const i = +m.slice(0, 4) * 12 + (+m.slice(5) - 1) + d; return `${Math.floor(i / 12)}-${String(i % 12 + 1).padStart(2, "0")}`; };
const hint = (m, inp) => "e.g. " + inp.hint.replace("{MON}", MON[+m.slice(5) - 1].toUpperCase()).replace("{YY}", m.slice(2, 4))
  .replace("{FY}", m.slice(0, 4)).replace("{PFY}", String(+m.slice(0, 4) - 1));
const rs = (m) => (rowState[m] = rowState[m] || { slots: {} });
const monthsOfReport = () => Array.from({ length: N }, (_, i) => shift(target, (i - (N - 1)) * STEP));

// ------------------------------------------------------------------ report month picker
function fillTarget() {
  const sel = $("targetMonth");
  const opts = FY
    ? Array.from({ length: 6 }, (_, i) => shift(CFG.default_month, 12 * (1 - i)))             // next year, this one, 4 back
    : Array.from({ length: 49 }, (_, i) => shift(CFG.default_month, 12 - i));                 // 12 ahead, 36 back, newest first
  sel.replaceChildren(...opts.map((m) => el("option", { value: m, text: lab(m) })));
  if (!opts.includes(target)) target = CFG.default_month;
  sel.value = target;
  $("span").textContent = FY ? `Compares ${lab(target)} with ${lab(shift(target, -12))}` : N > 1 ? `The report shows ${lab(monthsOfReport()[0])} to ${lab(target)}` : "";
}
$("targetMonth").addEventListener("change", (e) => { target = e.target.value; fillTarget(); renderRows(); });

// ------------------------------------------------------------------ one row per month
function renderRows() {
  $("rows").replaceChildren(...monthsOfReport().map((m, i) => rowEl(m, i)));
  updateGo();
}

function rowEl(m, i) {
  const st = rs(m);
  const done = INPUTS.every((inp) => st.slots[inp.kind] && st.slots[inp.kind].status === "ok");
  const head = el("div", { class: "mhead" },
    el("div", { class: "mtitle" },
      el("span", { class: "mname", text: FY ? `${lab(m)} and ${lab(shift(m, -12)).slice(3)}` : lab(m) }),
      el("span", { class: "msub", text: FY ? (i === N - 1 ? "Newest year" : "Year before") : N > 1 ? `Month ${i + 1} of ${N}` : "Report month" })),
    done ? el("span", { class: "chip ok", text: "✓ Files ready" }) : el("span", { class: "chip todo", text: "Needs files" }));
  return el("div", { class: "mrow" + (done ? " done" : "") }, head,
    el("div", { class: "slots", style: `--n:${INPUTS.length}` }, INPUTS.map((inp) => slotEl(m, inp))));
}

function slotEl(m, inp) {
  const s = rs(m).slots[inp.kind];
  const cls = s ? (s.status === "ok" ? " good" : s.status === "bad" ? " bad" : "") : "";
  const input = el("input", { type: "file", accept: ".xls,.xlsx,.html,.htm", hidden: "" });
  const icon = el("span", { class: "dicon" });
  icon.innerHTML = ICON_UP;      // constant markup, no user data
  const drop = el("div", { class: "drop", tabindex: "0", role: "button", "aria-label": `Choose the ${inp.label} for ${lab(m)}` },
    icon,
    el("span", { class: "dtext" },
      el("strong", { text: s ? s.file.name : "Drop file or click" }),
      el("small", { text: s ? size(s.file.size) + " · click to change" : hint(m, inp) })));
  let status;
  if (s && s.status === "wait") status = el("div", { class: "status wait" }, el("i", { class: "spin" }), " Checking…");
  else if (s) status = el("div", { class: "status " + s.status, text: s.msg });
  else status = el("div", { class: "status" });

  drop.addEventListener("click", () => input.click());
  drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  input.addEventListener("change", () => { if (input.files[0]) check(m, inp.kind, input.files[0]); });
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => { if (e.dataTransfer.files[0]) check(m, inp.kind, e.dataTransfer.files[0]); });
  return el("div", { class: "slot" + cls, "data-month": m, "data-kind": inp.kind }, el("div", { class: "slabel" }, inp.label, el("span", { class: "slmonth", text: ` · ${lab(m)}` })), input, drop, status);
}

async function check(m, kind, file) {
  const st = rs(m);
  st.slots[kind] = { file, status: "wait", msg: "" };
  renderRows();
  const fd = new FormData();
  fd.append("file", file);
  fd.append("month", m);
  let res;
  try {
    const r = await fetch(`/api/inspect/${kind}`, { method: "POST", headers: H, body: fd });
    res = await r.json();
  } catch (e) {
    res = { ok: false, error: "Could not reach the app. Is it still running?" };
  }
  if (!st.slots[kind] || st.slots[kind].file !== file) return;     // user picked another file meanwhile
  st.slots[kind] = res.ok ? { file, status: "ok", msg: `${res.label ? res.label + " · " : ""}${num(res.rows)} rows` } : { file, status: "bad", msg: res.error };
  renderRows();
}

// ------------------------------------------------------------------ the button
function updateGo() {
  let failed = 0, pending = 0;
  const missing = [];
  for (const m of monthsOfReport()) {
    let monthOk = 0;
    for (const inp of INPUTS) {
      const s = rs(m).slots[inp.kind];
      if (!s) continue;
      if (s.status === "ok") monthOk++; else if (s.status === "bad") failed++; else pending++;
    }
    if (monthOk < INPUTS.length) missing.push(lab(m));
  }
  const why = $("why");
  let enable = false;
  if (failed) why.textContent = "Fix the file marked in red.";
  else if (pending) why.textContent = "Checking…";
  else if (missing.length) why.textContent = N > 1 ? `Still needed: files for ${missing.join(", ")}.` : "Add both files to continue.";
  else { why.textContent = "Ready."; enable = true; }
  $("go").disabled = !enable;
}

function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = false; }
function chips(list) { return list.map((n) => el("span", { class: "tag", text: n })); }

function download(name, bytes) {
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
  const a = el("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

$("go").addEventListener("click", async () => {
  $("error").hidden = true;
  $("result").hidden = true;
  $("go").disabled = true;
  $("busy").hidden = false;
  $("busytxt").textContent = `Making your report… ${N > 1 ? "about 30 seconds" : "about 15 seconds"}`;
  try {
    const fd = new FormData();
    fd.append("month", target);
    for (const m of monthsOfReport()) for (const inp of INPUTS) fd.append(`${m}__${inp.kind}`, rs(m).slots[inp.kind].file);
    const r = await fetch(`/api/report/${REPORT}/generate`, { method: "POST", headers: H, body: fd });
    let j;
    try { j = await r.json(); } catch (e) { j = { ok: false, error: "The report could not be made. Please try again." }; }
    if (!j.ok) { showError(j.error || "The report could not be made."); return; }
    const bin = Uint8Array.from(atob(j.xlsx), (c) => c.charCodeAt(0));
    download(j.report.filename, bin);
    renderResult(j.report, bin);
  } catch (e) {
    showError("Could not reach the app. Is it still running?");
  } finally {
    $("busy").hidden = true;
    updateGo();
  }
});

function renderResult(rep, bin) {
  const checks = [];
  rep.warnings.forEach((w) => checks.push(el("li", { class: "warn" }, el("b", { text: "Check: " }), w)));
  if (rep.new_branches.length) checks.push(el("li", {}, el("b", { text: "New branches since last month: " }), chips(rep.new_branches)));
  if (rep.missing_branches.length) checks.push(el("li", { class: "warn" }, el("b", { text: "Branches missing this month: " }), chips(rep.missing_branches)));
  rep.notes.forEach((n) => checks.push(el("li", { text: n })));
  const again = el("button", { class: "btn", type: "button", text: "⬇ Download again" });
  again.addEventListener("click", () => download(rep.filename, bin));
  const box = $("result");
  box.replaceChildren(el("div", { class: "result" },
    el("div", { class: "msg ok readybox" },
      el("span", { text: `Your ${rep.label} report is ready (${rep.branches} branches, ${rep.zones} zones). It was downloaded.` }), again),
    el("p", { class: "fname", text: rep.filename }),
    checks.length ? el("ul", { class: "checks" }, checks) : null));
  box.hidden = false;
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

fillTarget();
renderRows();
