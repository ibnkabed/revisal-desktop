"use strict";
// The window: pages on a stack, drawn from the server's state. No page scrolls; only a long passage or explanation does.
let S = null, stack = [{v: "qudurat"}], polling = 0;
const $ = q => document.querySelector(q);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const top_ = () => stack[stack.length - 1];
const num = n => n.toLocaleString("en");
const word = (n, one, two, few, many) => n === 1 ? one : n === 2 ? two : `${num(n)} ${n % 100 >= 3 && n % 100 <= 10 ? few : many}`;
const questions = n => word(n, "سؤال واحد", "سؤالان", "أسئلة", "سؤالًا"), pagesN = n => word(n, "صفحة واحدة", "صفحتان", "صفحات", "صفحة");
const unitsN = n => n ? word(n, "وحدة واحدة", "وحدتان", "وحدات", "وحدة") : "بلا وحدات", skillsN = n => word(n, "مهارة واحدة", "مهارتان", "مهارات", "مهارة");
const LETTERS = "أبجد", MB = 1048576;
const I = {book: "M4 5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2zM4 20a2 2 0 0 0 2 1h14v-3", tahsili: "M2 9l10-5 10 5-10 5zM6 11v5c3 3 9 3 12 0v-5M22 9v6",
  qudurat: "M12 4a3 3 0 0 0-6 1 3 3 0 0 0-2 5 3 3 0 0 0 1 6 3 3 0 0 0 7 2zM12 4a3 3 0 0 1 6 1 3 3 0 0 1 2 5 3 3 0 0 1-1 6 3 3 0 0 1-7 2z",
  skills: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", gear: "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4", back: "M9 5l7 7-7 7", go: "M15 5l-7 7 7 7",
  play: "M17 5L5 12l12 7z", plus: "M12 5v14M5 12h14", redo: "M20 11a8 8 0 1 0-2 6M20 5v6h-6", bulb: "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10c1 1 1 2 1 3h6c0-1 0-2 1-3a6 6 0 0 0-4-10z",
  x: "M6 6l12 12M18 6L6 18", pen: "M4 20l1-4L16 5l3 3L8 19z", trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13", spark: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z", save: "M12 4v11M8 11l4 4 4-4M5 20h14",
  undo: "M8 5L4 9l4 4M4 9h10a5 5 0 0 1 0 10h-3", chat: "M21 12a8 8 0 0 1-8 8H4l2-3.2A8 8 0 1 1 21 12zM9 10h8M9 14h5", info: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 8h.01", check: "M5 12l5 5 9-10", power: "M12 4v8M7 7a7 7 0 1 0 10 0", list: "M9 6h11M9 12h11M9 18h11M4 6h.01M4 12h.01M4 18h.01", link: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"};
const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${I[n]}"/></svg>`;

// ---------- talking to the app ----------
async function api(cmd, body = {}, quiet) {
  let r;
  try { r = await fetch("/api/" + cmd, {method: "POST", headers: {"x-rd": SECRET, "Content-Type": "application/json"}, body: JSON.stringify(body)}); }
  catch { if (!quiet) toast("البرنامج لا يجيب. أغلقه من أيقونته ثم افتحه.", true); throw new Error("offline"); }
  const d = await r.json();
  if (!r.ok) { if (!quiet) toast(d.error || r.status, true); throw new Error(d.error); }
  return d;
}
async function reload() { S = await api("state"); draw(); watch(); }
function toast(text, bad) { const e = $("#toast"); e.textContent = text; e.className = "on" + (bad ? " bad" : ""); clearTimeout(toast.t); toast.t = setTimeout(() => e.className = "", bad ? 7000 : 2500); }
function ask(title, sub, okText) {
  return new Promise(done => {
    const m = $("#modal"), end = v => { m.hidden = true; m.innerHTML = ""; done(v); };
    m.innerHTML = `<form><h2>${esc(title)}</h2>${sub ? `<p class="m">${esc(sub)}</p>` : ""}<div class="t2"><button type="button" class="b" data-no>إلغاء</button><button class="b d">${esc(okText)}</button></div></form>`;
    m.hidden = false; m.end = end;
    m.querySelector("[data-no]").focus();
    m.firstChild.onsubmit = e => { e.preventDefault(); end(true); };
    m.querySelector("[data-no]").onclick = () => end(false);
  });
}
const closeModal = () => { const m = $("#modal"); if (m.end) m.end(false); else { m.hidden = true; m.innerHTML = ""; } m.end = null; };

// one long piece of work at a time: its line is refreshed while it runs, and its result opens by itself
function watch() { if (S.job.running && !polling) polling = setTimeout(poll, 500); }
async function poll() {
  polling = 0;
  let j;
  try { j = await api("job", {}, true); } catch { polling = setTimeout(poll, 2000); return; }
  S.job = j;
  if (j.running) {
    for (const e of document.querySelectorAll("[data-line]")) e.textContent = j.line;
    for (const e of document.querySelectorAll("[data-percent]")) { e.parentNode.hidden = j.percent == null; e.style.width = (j.percent || 0) + "%"; }
    return watch();
  }
  await reload();
  if (j.error) return;                                        // shown on its page, with what to do
  if (j.kind === "copy" && j.result) { stack = [{v: "book", bookId: j.result}]; draw(); }
  else if (j.kind === "write" && j.result) { if (["run", "review"].includes(top_().v)) toast("أسئلتك جاهزة في المنهج"); else open_(j.result); }
  else if (j.result) toast(j.result);
}
const working = kind => S.job.running && (!kind || S.job.kind === kind) ? `<div class="c"><div class="r"><div class="spin"></div><b class="g" data-line>${esc(S.job.line)}</b><button class="link" data-a="stop">إيقاف</button></div>
  <div class="track" style="margin-top:12px" ${S.job.percent == null ? "hidden" : ""}><i data-percent style="width:${S.job.percent || 0}%"></i></div>${S.job.kind === "write" ? `<p class="m" style="margin-top:8px">أغلق النافذة إن شئت: الكتابة تستمر، وتفتح الأسئلة حين تجهز.</p>` : ""}</div>` : "";
const failed = kind => !S.job.running && S.job.error && S.job.kind === kind ? `<div class="panel bad" style="min-height:44px"><div class="r" style="align-items:flex-start"><span class="g">${esc(S.job.error)}</span><button data-a="dropError" aria-label="أغلق">${icon("x")}</button></div></div>` : "";

// ---------- the stack ----------
const ROOTS = [["qudurat", "القدرات"], ["tahsili", "التحصيلي"], ["book", "المنهج"], ["skills", "مهاراتي"]];
function go(v, p = {}) { stack.push({v, ...p}); draw(); }
function back() { if (stack.length > 1) stack.pop(); if (top_().v === "run") stack = [stack[0]]; draw(); }
async function open_(id) {
  const set = await api("set", {id});
  stack = [stack[0]];
  const i = set.choices.indexOf(null);
  go(set.done ? "result" : "run", {id, set, i: i < 0 ? set.questions.length - 1 : i});
}
function draw() {
  const p = top_(), page = V[p.v](p), root = stack.length === 1;
  $("#head").innerHTML = (root ? `<img src="/static/logo.png" alt="">` : `<button class="ib" data-a="back" title="رجوع" aria-label="رجوع">${icon("back")}</button>`) +
    `<div class="t"><h1>${esc(page.title)}</h1><small>${esc(page.sub || "")}</small></div>` + (page.side || (root ? `<button class="ib" data-a="page" data-x="settings" title="الإعدادات" aria-label="الإعدادات">${icon("gear")}</button>` : ""));
  $("#nav").hidden = !root;
  $("#nav").innerHTML = ROOTS.map(([r, name]) => `<button data-a="tab" data-x="${r}" class="${p.v === r ? "on" : ""}">${icon(r)}${name}</button>`).join("");
  const m = $("#main");
  m.className = page.cls || "";
  m.innerHTML = (root && S.notice ? `<div class="panel bad"><div class="r" style="align-items:flex-start"><span class="g">${esc(S.notice)}</span><button data-a="notice" aria-label="أغلق">${icon("x")}</button></div></div>` : "") + page.html;
  // what does not fit is left out from the end: extra rows and hints, never a control
  for (const e of [...m.querySelectorAll("[data-drop]")].reverse()) { if (m.scrollHeight <= m.clientHeight) break; e.remove(); }
  for (const e of m.querySelectorAll(".list")) if (!e.querySelector(".row")) e.remove();
  if (page.after) page.after(m);
}
const seg = (key, now, items) => `<div class="seg" role="tablist">${items.map(([v, l]) => `<button role="tab" aria-selected="${v === now}" class="${v === now ? "on" : ""}" data-a="set" data-k="${key}" data-x="${esc(v)}">${esc(l)}</button>`).join("")}</div>`;
function pages(p, items, per) {
  const n = Math.max(1, Math.ceil(items.length / per)), at = Math.min(p.pg || 0, n - 1);
  return {items: items.slice(at * per, at * per + per), bar: n > 1 ? `<div class="pager"><button class="ib" data-a="turn" data-x="${at - 1}" ${at ? "" : "disabled"} aria-label="السابق">${icon("back")}</button><bdi dir="ltr">${at + 1} / ${n}</bdi><button class="ib" data-a="turn" data-x="${at + 1}" ${at < n - 1 ? "" : "disabled"} aria-label="التالي">${icon("go")}</button></div>` : ""};
}
const empty = (i, a, b, button = "") => `<div class="empty">${icon(i)}<b>${esc(a)}</b><span>${esc(b)}</span>${button}</div>`;
const field = (label, k, v, more = "") => `<label class="f"><span>${label}</span><input data-m="${k}" value="${esc(v)}" ${more}></label>`;
const level = v => v >= 80 ? "good" : v >= S.limits.pass ? "mid" : "low";
const waiting = `<div class="empty"><div class="spin"></div></div>`;
function when(iso) {
  const d = new Date(iso), day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()), ago = Math.round((day(new Date()) - day(d)) / 864e5);
  return isNaN(d) ? "" : ago <= 0 ? "اليوم" : ago === 1 ? "أمس" : ago < 7 ? d.toLocaleDateString("ar", {weekday: "long"}) : d.toLocaleDateString("ar-u-nu-latn-ca-gregory", {day: "numeric", month: "long"});
}
const setRow = s => { const pc = Math.round(100 * s.right / s.count); return `<button class="row" data-drop data-a="open" data-x="${s.id}"><span class="g"><b class="cut" style="display:block">${esc(s.title)}</b><span class="m">${when(s.createdAt)}، ${questions(s.count)}</span></span>${s.done ? `<b class="${level(pc)}"><bdi dir="ltr">${s.right}/${s.count}</bdi></b>` : `<b class="mid" style="font-size:13px">لم يكتمل</b>`}</button>`; };
const history = sets => sets.length ? `<div class="c list">${sets.slice(0, 5).map(setRow).join("")}</div>${sets.length > 1 ? `<button class="link" style="align-self:center" data-a="page" data-x="history">كل الاختبارات السابقة (${num(sets.length)})</button>` : ""}` : "";
const count = (n, max) => `<div class="r"><b class="g">عدد الأسئلة</b><span class="big good" id="n">${n}</span></div><input type="range" data-count min="1" max="${max}" value="${n}" style="--at:${(n - 1) / (max - 1) * 100}%" aria-label="عدد الأسئلة"><div class="r m"><span class="g">1</span><span>${max}</span></div>`;

// ---------- the pages ----------
function bankPage(track, p) {
  const b = S.banks[track], saved = S.prefs[track] || {};
  p.section ??= b.sections.some(s => s.id === saved.section) ? saved.section : "";
  p.count ??= Math.min(saved.count || 10, S.limits.bank);
  return {title: b.name, sub: `${num(b.total)} سؤال، بلا إنترنت`.replace("سؤال،", b.total % 100 >= 3 && b.total % 100 <= 10 ? "أسئلة،" : "سؤال،"), html: seg("section", p.section, [["", "الكل"], ...b.sections.map(s => [s.id, s.name])]) +
    `<div class="c">${count(p.count, S.limits.bank)}<button class="b p" style="margin-top:12px" data-a="start">${icon("play")}ابدأ الاختبار</button></div>
    <div class="c"><b>تقدّمك في البنك</b><div class="bars ${b.sections.length > 2 ? "two" : ""}">${b.sections.map(s => `<div><div class="r"><span class="g">${esc(s.name)}</span><span class="m">${b.sections.length > 2 ? `<bdi dir="ltr">${num(s.seen)} / ${num(s.total)}</bdi>` : `${num(s.seen)} من ${num(s.total)}`}</span></div><div class="track"><i style="width:${s.seen / s.total * 100}%"></i></div></div>`).join("")}</div></div>` + history(S.sets.filter(s => s.track === track))};
}
const lang = t => /[\u0600-\u06ff]/.test(t) ? "rtl" : "ltr";
const line = (t, c = "") => `<div class="${c}${lang(t) === "ltr" && /[A-Za-z]{3}/.test(t) ? " en" : ""}" dir="${lang(t)}">${rich(t)}</div>`;
// A formula with Latin digits or letters is read from the left also inside an Arabic sentence (9 / 3 would show as 3 / 9, and
// a reaction A → B as B → A), and a power written with ^ is raised. A point, vector, set or matrix is one piece with its commas.
// The arrow ← stays outside: the banks write it between items read from the right.
const FORMULA = {piece: /[⁻⁺][²³¹⁰⁴-⁹]+|(?:[(\[⟨\{](?=[^()\[\]⟨⟩\{\}]*[,،;]|[\[(])(?:[^()\[\]⟨⟩\{\}\n\u0600-\u060b\u060d-\u06ff←]|[(\[⟨\{][^()\[\]⟨⟩\{\}\n\u0600-\u060b\u060d-\u06ff←]*[)\]⟩\}])*[)\]⟩\}]|\|[^|\n\u0600-\u06ff←]*;[^|\n\u0600-\u06ff←]*\||[A-Za-z0-9½⅓⅔¼¾⅕-⅞√∛∜∫∑Σπσα∠~ℓ(\[|]|[²³¹⁰⁴-⁹₀-₉]+(?=[A-Za-z√])|[\-−+](?=[A-Za-z0-9(√]))(?:[(\[⟨\{](?=[^()\[\]⟨⟩\{\}]*[,،;]|[\[(])(?:[^()\[\]⟨⟩\{\}\n\u0600-\u060b\u060d-\u06ff←]|[(\[⟨\{][^()\[\]⟨⟩\{\}\n\u0600-\u060b\u060d-\u06ff←]*[)\]⟩\}])*[)\]⟩\}]|\|[^|\n\u0600-\u06ff←]*;[^|\n\u0600-\u06ff←]*\||[A-Za-z0-9√∛∜∫∑Σ∞πθλµμσαΩΔ∠∘≅∥→⇌~ℓ′`_)\]−+\-*×÷·=<>≤≥≠^°%\/ ²³¹⁰⁴-⁹⁻⁺ⁿ₀-₉₋ₓᵢᵣᴬ½⅓⅔¼¾⅕-⅞\u200e]+|[(\[|]|(?<=[0-9])[.,:](?=[0-9]))*/g, signs: /[\-−+*×÷=<>≤≥≠^√∛∜∫∑Σ∠∘≅∥→⇌′`_\/|⁺⁻ⁿ½⅓⅔¼¾⅕-⅞⟨\{]|°[CFK]|[(\[].*[,،;]/, lead: /^(?:[ =<>≤≥≠+×÷*·^\/→⇌]|[\-−]\s)+/, trail: /[ =<>≤≥≠+\-−*×÷·^\/→⇌]+$/, relation: /[=<>≤≥≠]/, letter: /(?:^|[^\u0621-\u064a])[\u0621-\u064a][²³¹⁰⁴-⁹]*$/, word: /[A-Za-z0-9½⅓⅔¼¾⅕-⅞²³¹⁰⁴-⁹]/,
  signed: /([=<>≤≥≠×÷*·(] ?)([\-−+](?:[0-9]*√[0-9]+|[0-9]+[½⅓⅔¼¾⅕-⅞]|[0-9]+[⁻⁺][²³¹⁰⁴-⁹]+|[0-9]+(?:[.,][0-9]+)?))(?![0-9]*[\u0621-\u064a])|([0-9]*√[0-9]+|[0-9]+[½⅓⅔¼¾⅕-⅞]|[0-9]+[⁻⁺][²³¹⁰⁴-⁹]+)/g};
// A run of numbers in an equation with Arabic letters is read from the right with it: taken out of س + 5 = 6, 5 = 6 would read as
// س + 6 = 5. After an equals sign, س = 12 − 5, the run is a whole of its own.
function rightToLeft(f, before, after) {
  if (/[A-Za-z]/.test(f)) return false;
  const relation = FORMULA.relation.test(f);
  return [before.slice(-1), after.slice(0, 1)].some(e => e && ("+-−×÷*·/^".includes(e) || relation && FORMULA.relation.test(e))) || relation && FORMULA.letter.test(before) && "+-−".includes(f[0]);
}
// inside such an equation a number keeps its own sign, root, fraction and power
function numbers(f, before) {
  const edge = /[=<>≤≥≠×÷*·(]$/.test(before) ? before.slice(-1) : "";
  return (edge + f).replace(FORMULA.signed, "$1\u2066$2$3\u2069").slice(edge.length);
}
function wrapFormula(run, before, after) {
  const open = []; let cut = -1;
  for (let i = 0; i < run.length && cut < 0; i++) { if ("([".includes(run[i])) open.push(i); else if (")]".includes(run[i]) && open.pop() == null) cut = i; }
  if (cut < 0 || open.length && open[0] < cut) cut = open.length ? open[0] : cut;      // a bracket whose partner is outside stays outside
  if (cut >= 0) return wrapFormula(run.slice(0, cut), before, run.slice(cut) + after) + run[cut] + wrapFormula(run.slice(cut + 1), before + run.slice(0, cut + 1), after);
  const f = run.replace(FORMULA.trail, "").replace(FORMULA.lead, ""), at = run.indexOf(f), end = at + f.length, left = (before + run.slice(0, at)).replace(/ +$/, "");
  if (!FORMULA.word.test(f) || !FORMULA.signs.test(f)) return run;
  return run.slice(0, at) + (rightToLeft(f, left, (run.slice(end) + after).replace(/^ +/, "")) ? numbers(f, left) : "\u2066" + f + "\u2069") + run.slice(end);
}
const isolate = t => t.replace(FORMULA.piece, (run, at) => {
  const before = t.slice(0, at), after = t.slice(at + run.length);
  // 10 + 2م stays as written: its last number belongs to the Arabic letter
  if (!/[A-Za-z]/.test(run) && /[0-9]$/.test(run) && /^[\u0621-\u064a]/.test(after)) return numbers(run, before.replace(/ +$/, ""));
  return "⁻⁺".includes(run[0]) ? "\u2066" + run + "\u2069" : wrapFormula(run, before, after);      // the power of an Arabic letter, س⁻¹
});
function rich(t) {
  return esc(isolate(t)).replace(/\^(?:\(([^()]*)\)|([\d٠-٩]+[A-Za-zء-ي]?|[A-Za-zء-ي]))/g, (_, group, one) => group != null ? `<sup><bdi dir="${lang(group)}">${group}</bdi></sup>` : `<sup>${one}</sup>`)
    .replaceAll("\u2066", `<bdi dir="ltr">`).replaceAll("\u2069", "</bdi>");
}
// how a question is drawn, read from its text: a passage, a comparison of two values, or plain
function stem(q) {
  const t = q.text, cut = t.indexOf("\n\n"), a = t.indexOf("القيمة الأولى:"), b = t.indexOf("القيمة الثانية:");
  if (cut > 120) return line(t.slice(0, cut), "passage") + line(t.slice(cut + 2), "q");
  if (t.length > 250) {                                       // the banks write the passage and its question in one line
    const end = [...t.matchAll(/[.؟!»:]["»)]* (?=\S)/g)].map(m => m.index + m[0].length).filter(i => i > 120 && t.length - i > 8).pop();
    if (end && t.length - end < 200) return line(t.slice(0, end).trim(), "passage") + line(t.slice(end), "q");
    return line(t, "passage");
  }
  if (a >= 0 && b > a) {
    const trim = s => s.replace(/^[\s،,:]+|[\s،,:]+$/g, ""), intro = trim(t.slice(0, a).replace("قارن بين:", ""));
    return line(intro || "قارن بين القيمتين:", "q") + `<div class="pair"><div><small>القيمة الأولى</small>${line(trim(t.slice(a + 14, b)))}</div><div><small>القيمة الثانية</small>${line(trim(t.slice(b + 15)))}</div></div>`;
  }
  return t.trim() ? line(q.skill === "المفردة الشاذة" ? "ما المفردة الشاذة؟\n" + t : t, "q") : "";
}
function questionCard(p, q) {
  const section = p.set.track === "book" ? "" : (S.banks[p.set.track].sections.find(s => s.id === q.section) || {}).name;
  return `<div class="qc ${q.text.length > 250 ? "long" : ""}"><div class="r" style="margin-bottom:8px">${section ? `<span class="tag f">${esc(section)}</span>` : ""}${q.skill ? `<span class="tag">${esc(q.skill)}</span>` : ""}</div>
    ${q.image ? `<button class="pic" data-a="zoom" data-x="${esc(q.image)}" title="كبّر الشكل"><img src="/bank/${esc(q.image)}" alt="شكل السؤال"></button>` : ""}${stem(q)}</div>`;
}
const optionList = (q, chosen, reveal) => `<div class="opts">${q.options.map((o, k) => {
  const c = chosen == null && !reveal ? "" : !reveal ? (k === chosen ? "on" : "dim") : k === q.answer ? "ok" : k === chosen ? "no" : "dim";
  return `<button class="o ${c}" data-a="choose" data-x="${k}" ${c ? "disabled" : ""}><b>${LETTERS[k]}</b><bdi class="g" dir="${lang(o)}">${rich(o)}</bdi>${c ? (c === "ok" ? icon("check") : c === "no" ? icon("x") : "") : `<kbd>${k + 1}</kbd>`}</button>`; }).join("")}</div>`;
const explainBox = p => {
  const text = p.set.explanations[p.i];
  if (text) return `<div class="c exp" tabindex="0"><h2>${icon("bulb")}الشرح</h2>${rich(text)}</div>`;
  if (p.asking === p.i) return `<div class="c r"><div class="spin s"></div><span class="m">أطلب الشرح…</span></div>`;
  return (p.problem && p.problem.i === p.i ? `<div class="panel bad" style="min-height:44px">${esc(p.problem.text)}</div>` : "") + `<button class="b" data-a="explain">${icon("bulb")}اشرح لي</button>`;
};
// options side by side, then smaller letters, only when the question would otherwise need scrolling
function fitQuestion(m) {
  const long = () => m.scrollHeight > m.clientHeight + 1 || [...m.querySelectorAll(".qc,.exp")].some(e => !e.classList.contains("long") && e.scrollHeight > e.clientHeight + 1);
  // measured, not counted: an option goes beside another only while each keeps the lines it has alone, so no word is ever split
  const lines = () => [...m.querySelectorAll(".o bdi")].map(e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().height; });
  const alone = lines();
  const beside = c => { if (m.classList.contains(c)) return; m.classList.add(c); if (lines().some((h, i) => h > alone[i] + 6)) m.classList.remove(c); };
  beside("short");
  if (long() || m.querySelector(".long")) beside("two");
  if (long() || m.querySelector(".long")) m.classList.add("small");
  if (long()) beside("two");
  const cramped = () => long() || [...m.querySelectorAll(".passage")].some(e => e.scrollHeight > e.clientHeight + 1);
  if (cramped()) m.querySelectorAll("[data-drop]").forEach(e => e.remove());
  if (cramped()) m.classList.add("tight");
  if (cramped()) beside("two");
  for (const img of m.querySelectorAll(".pic img")) if (!img.complete) img.onload = () => { m.classList.remove("short", "two", "small", "tight"); fitQuestion(m); };
}
function answered(p) { return p.set.choices[p.i] != null; }

const V = {
  qudurat: p => bankPage("qudurat", p),
  tahsili: p => bankPage("tahsili", p),
  history(p) {
    const track = stack[0].v, sets = S.sets.filter(s => s.track === track), g = pages(p, sets, 8);
    return {title: "الاختبارات السابقة", sub: ROOTS.find(r => r[0] === track)[1], html: g.items.length ? `<div class="c list">${g.items.map(setRow).join("").replaceAll("data-drop ", "")}</div><div class="sp"></div>${g.bar}` : empty("list", "لا اختبارات بعد", "")};
  },
  run(p) {
    const q = p.set.questions[p.i], n = p.set.questions.length, chosen = p.set.choices[p.i], reveal = chosen != null && S.settings.explainEach;
    return {title: p.set.title, sub: `السؤال ${p.i + 1} من ${n}`, side: `<button class="ib" data-a="deleteSet" title="احذف الاختبار" aria-label="احذف الاختبار">${icon("trash")}</button>`,
      html: `<div class="track"><i style="width:${(p.i + (chosen != null)) / n * 100}%"></i></div>${!p.i && p.set.note && chosen == null ? `<div class="panel" style="max-height:84px;flex:none">${esc(p.set.note)}</div>` : ""}
        ${questionCard(p, q)}${optionList(q, chosen, reveal)}${reveal ? explainBox(p) : ""}<div class="sp"></div>
        ${chosen != null ? `<button class="b p" data-a="next">${p.i + 1 < n ? "التالي" : "النتيجة"}</button>` : `<div class="m" data-drop style="text-align:center">اختر بالفأرة، أو بالأرقام من 1 إلى 4 في لوحة المفاتيح</div>`}`, after: fitQuestion};
  },
  result(p) {
    const s = p.set, n = s.questions.length, right = s.choices.filter((c, i) => c === s.questions[i].answer).length, pc = Math.round(100 * right / n), skills = {};
    s.questions.forEach((q, i) => { if (q.skill) { const k = skills[q.skill] ??= [0, 0]; k[1]++; if (s.choices[i] === q.answer) k[0]++; } });
    const rows = Object.entries(skills).sort((a, b) => a[1][0] / a[1][1] - b[1][0] / b[1][1] || b[1][1] - a[1][1]);
    const verdict = pc === 100 ? "ممتاز، فهمك كامل" : pc >= 85 ? "ممتاز" : pc >= 60 ? "جيد، راجع ما أخطأت فيه" : "راجع هذا الجزء ثم أعد المحاولة";
    return {title: "النتيجة", sub: s.title, side: `<button class="ib" data-a="deleteSet" title="احذف الاختبار" aria-label="احذف الاختبار">${icon("trash")}</button>`,
      html: `<div class="c r" style="padding:16px 18px"><div class="g"><div class="big ${level(pc)}" style="font-size:42px">${right} من ${n}</div><div class="m" style="font-size:14px">${pc}%، ${verdict}</div></div><div class="m" style="text-align:left">${n - right ? word(n - right, "خطأ واحد", "خطآن", "أخطاء", "خطأ") : "بلا أخطاء"}${s.minutes ? `<br>${word(s.minutes, "دقيقة واحدة", "دقيقتان", "دقائق", "دقيقة")}` : ""}</div></div>
        ${s.note ? `<div class="panel" style="min-height:44px">${esc(s.note)}</div>` : ""}${failed("write")}${working("write")}
        ${rows.length > 1 ? `<div class="c list">${rows.map(([k, [a, b]]) => `<div class="row" data-drop><span class="g"><b class="cut" style="display:block">${esc(k)}</b><span class="m">${questions(b)}</span></span><b class="${level(100 * a / b)}"><bdi dir="ltr">${a}/${b}</bdi></b></div>`).join("")}</div>` : ""}
        <div class="sp"></div><div class="t2">${right < n ? `<button class="b" data-a="retry">${icon("redo")}أعد أخطائي (${n - right})</button>` : ""}<button class="b" ${right < n ? "" : `style="grid-column:1/-1"`} data-a="reviewAll">راجع الأسئلة</button></div><button class="b p" data-a="refresh" ${S.job.running ? "disabled" : ""}>أسئلة جديدة</button>`};
  },
  review(p) {
    const s = p.set, bad = s.questions.map((_, i) => i).filter(i => s.choices[i] !== s.questions[i].answer), list = p.only === "bad" ? bad : s.questions.map((_, i) => i);
    if (!list.includes(p.i)) p.i = list[0];
    const at = list.indexOf(p.i), q = s.questions[p.i];
    p.list = list;
    return {title: "راجع الأسئلة", sub: `السؤال ${p.i + 1} من ${s.questions.length}` + (s.choices[p.i] == null ? "، لم تُجب عنه" : ""), html: `${bad.length && bad.length < s.questions.length ? seg("only", p.only || "all", [["all", `الكل (${s.questions.length})`], ["bad", `الأخطاء (${bad.length})`]]) : ""}
      ${questionCard(p, q)}${optionList(q, s.choices[p.i], true)}${explainBox(p)}<div class="sp"></div>
      <div class="t2"><button class="b" data-a="step" data-x="-1" ${at ? "" : "disabled"}>السابق</button><button class="b p" data-a="step" data-x="1" ${at < list.length - 1 ? "" : "disabled"}>التالي</button></div>`, after: fitQuestion};
  },
  book(p) {
    const saved = S.prefs.book || {}, add = `<button class="b" data-a="addBook" ${S.job.running ? "disabled" : ""}>${icon("plus")}أضف كتابًا أو ملخصًا (PDF)</button>`, title = "المنهج والملخصات", sub = "أسئلة من كتابك أنت";
    if (!S.books.length) return {title, sub, html: failed("copy") + (S.job.running ? working() + `<div class="sp"></div>` : empty("book", "أضف كتابك أو ملخصك", "ملف PDF بأي حجم. تحدد صفحات الوحدة، فيكتب لك الذكاء الاصطناعي أسئلة منها وحدها.") + add)};
    const b = S.books.find(x => x.id === (p.bookId ?? saved.bookId)) || S.books[0];
    p.bookId = b.id;
    if (!b.units.some(u => u.id === p.unitId)) p.unitId = b.units.some(u => u.id === saved.unitId) ? saved.unitId : p.unitId === "" && b.units.length > 1 ? "" : (b.units[0] || {}).id;
    p.count ??= Math.min(saved.count || 10, S.limits.book);
    const u = b.units.find(x => x.id === p.unitId), linked = S.ai.some(a => a.linked), g = pages(p, S.books.filter(x => x !== b), 2);
    const chooser = b.units.length > 3 || b.units.map(x => x.name).join("").length > 34 ? `<select data-unit aria-label="الوحدة"><option value="">وحدة عشوائية كل مرة</option>${b.units.map(x => `<option value="${x.id}" ${x.id === p.unitId ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>` : b.units.length > 1 ? seg("unitId", p.unitId, b.units.map(x => [x.id, x.name])) : "";
    return {title, sub, html: failed("copy") + failed("write") + `<div class="c"><div class="r"><div class="g"><b class="cut" style="font-size:16px;display:block">${esc(b.name)}</b><div class="m">${pagesN(b.pages)}، ${b.size >= MB ? num(Math.round(b.size / MB)) + " ميجابايت" : num(Math.ceil(b.size / 1024)) + " كيلوبايت"}، محفوظ كاملًا</div></div><button class="ib" style="background:var(--fill)" data-a="page" data-x="bookEdit" title="بيانات الكتاب ووحداته" aria-label="بيانات الكتاب ووحداته">${icon("pen")}</button></div>
        ${chooser ? `<div style="margin-top:10px">${chooser}</div>` : ""}<div class="r m" style="margin-top:8px"><span class="g">${u ? `${chooser ? "" : esc(u.name) + "، "}${u.from === u.to ? `صفحة ${u.from}` : `الصفحات من ${u.from} إلى ${u.to}`}${u.skills.length ? "، " + skillsN(u.skills.length) : ""}` : b.units.length ? unitsN(b.units.length) : "حدد صفحات أول وحدة، فلا يُرسل إلى الذكاء الاصطناعي غيرها."}</span><button class="link" data-a="newUnit">أضف وحدة</button></div></div>` +
      (S.job.running ? working() : !b.units.length ? `<button class="b p" data-a="newUnit">${icon("plus")}أضف أول وحدة</button>` : `<div class="c">${count(p.count, S.limits.book)}${linked ? `<button class="b p" style="margin-top:12px" data-a="start">${icon("play")}${u ? "اختبرني في هذه الوحدة" : "اختبرني"}</button>` : `<button class="b p" style="margin-top:12px" data-a="page" data-x="ai">${icon("spark")}اربط الذكاء الاصطناعي أولًا</button>`}</div>`) +
      (g.items.length ? `<div class="c list">${g.items.map(x => `<button class="row" data-a="pickBook" data-x="${x.id}"><span class="g"><b class="cut" style="display:block">${esc(x.name)}</b><span class="m">${pagesN(x.pages)}، ${unitsN(x.units.length)}</span></span>${icon("go")}</button>`).join("")}</div>${g.bar}` : "") + history(S.sets.filter(s => s.track === "book")) + `<div class="sp"></div>${add}`};
  },
  bookEdit() {
    const p = top_(), b = S.books.find(x => x.id === (p.bookId ??= stack[0].bookId)), g = pages(p, b.units, 3);
    return {title: "بيانات الكتاب", sub: b.name, side: `<button class="ib" data-a="deleteBook" title="احذف الكتاب" aria-label="احذف الكتاب">${icon("trash")}</button>`, html: field("الاسم", "name", b.name, `maxlength="80"`) +
      `<div class="t2">${field("المادة", "subject", b.subject, `maxlength="60" placeholder="الأحياء"`)}${field("الصف", "grade", b.grade, `maxlength="40" placeholder="الثالث الثانوي"`)}</div><div class="m">المادة والصف يجعلان الأسئلة أنسب لك.</div>
      ${g.items.length ? `<div class="c list">${g.items.map(u => `<button class="row" data-a="editUnit" data-x="${u.id}"><span class="g"><b class="cut" style="display:block">${esc(u.name)}</b><span class="m">الصفحات ${u.from}–${u.to}${u.skills.length ? "، " + skillsN(u.skills.length) : ""}</span></span>${icon("go")}</button>`).join("")}</div>${g.bar}` : ""}<div class="sp"></div><button class="b" data-a="newUnit">${icon("plus")}أضف وحدة</button>`};
  },
  unit(p) {
    const b = S.books.find(x => x.id === p.bookId), u = b.units.find(x => x.id === p.id);
    if (!p.m) { const last = b.units.reduce((n, x) => Math.max(n, x.to), 0), from = Math.min(last + 1, b.pages); p.m = u ? {name: u.name, from: u.from, to: u.to} : {name: "", from, to: Math.min(from + 9, b.pages)}; }
    return {title: u ? "الوحدة" : "وحدة جديدة", sub: b.name, side: u ? `<button class="ib" data-a="deleteUnit" title="احذف الوحدة" aria-label="احذف الوحدة">${icon("trash")}</button>` : "", html: field("اسم الوحدة", "m.name", p.m.name, `maxlength="60" placeholder="الوحدة الأولى"`) +
      `<div class="t2">${field("من صفحة", "m.from", p.m.from, `inputmode="numeric" maxlength="5"`)}${field("إلى صفحة", "m.to", p.m.to, `inputmode="numeric" maxlength="5"`)}</div><div class="m">الأرقام كما في الملف نفسه، من 1 إلى ${num(b.pages)}، و${S.limits.unit} صفحة على الأكثر.</div>
      ${u && u.skills.length ? `<b>مهارات الوحدة، وما سُئلت في كل منها</b><div class="chips">${u.skills.map(s => `<span class="tag">${esc(s)} · ${u.asked[s] || 0}</span>`).join("")}</div><div class="m">تغيير الصفحات يجعل الذكاء الاصطناعي يستخرجها من جديد.</div>` : ""}<div class="sp"></div><button class="b p" data-a="saveUnit">احفظ</button>`};
  },
  skills(p) {
    p.track ??= (S.sets.find(s => s.done) || {}).track || "qudurat";
    if (p.track === "book") p.bookId = (S.books.find(b => b.id === p.bookId) || S.books[0] || {}).id || "";
    const key = `${p.track}|${p.track === "book" ? p.bookId : ""}`, head = {title: "مهاراتي", sub: "من اختباراتك المكتملة"}, tabs = seg("track", p.track, [["qudurat", "القدرات"], ["tahsili", "التحصيلي"], ["book", "المنهج"]]) +
      (p.track === "book" && S.books.length > 1 ? `<select data-book aria-label="الكتاب">${S.books.map(b => `<option value="${b.id}" ${b.id === p.bookId ? "selected" : ""}>${esc(b.name)}</option>`).join("")}</select>` : "");
    if (p.key !== key) { p.key = key; p.list = null; api("skills", {track: p.track, bookId: p.bookId}).then(d => { if (p.key === key) { p.list = d.skills; if (top_() === p) draw(); } }).catch(() => {}); }
    if (!p.list) return {...head, html: tabs + waiting};
    if (!p.list.length) return {...head, html: tabs + empty("skills", "أكمل اختبارًا واحدًا", "تظهر هنا قوتك وضعفك في كل مهارة، والأضعف أولًا.")};
    const g = pages(p, p.list, p.track === "book" && S.books.length > 1 ? 3 : 4), weak = p.list.find(s => p.track === "book" ? s.canReview : s.weak);
    return {...head, html: tabs + failed("write") + (working("write") || "") + g.items.map(s => `<div class="c" style="padding:8px 14px"><div class="r"><b class="g cut">${esc(s.skill)}</b><b class="${level(s.percent)}">${s.percent}%</b></div><div class="track" style="margin:5px 0 3px"><i style="width:${s.percent}%;background:${{good: "#1fae7f", mid: "#d99a2b", low: "#d8584e"}[level(s.percent)]}"></i></div><div class="m cut">${s.placeName ? esc(s.placeName) + " · " : ""}من ${questions(s.questions).replace("سؤالان", "سؤالين")}${s.early ? "، مؤشر أولي" : ""}${s.before != null ? `، تحسّنت من ${s.before}% إلى ${s.after}%` : ""}</div></div>`).join("") +
      `<div class="sp"></div>${g.bar}` + (weak ? p.track === "book" && !S.ai.some(a => a.linked) ? "" : `<button class="b p" data-a="weak" data-x="${esc(weak.place)}" ${p.track === "book" && S.job.running ? "disabled" : ""}>${icon("skills")}${p.track === "book" ? `<span class="cut">راجع الضعيف في «${esc(weak.placeName)}»</span>` : "راجع مهاراتي الضعيفة"}</button>` : `<div class="m" style="text-align:center">لا مهارة عندك دون ${S.limits.pass}%</div>`)};
  },
  settings() {
    const on = S.ai.filter(a => a.linked), row = (a, x, i, t, s, end) => `<button class="row" data-a="${a}" data-x="${x}" ${end[0] === "s" ? `role="switch" aria-checked="${end[1]}"` : ""}>${icon(i)}<span class="g"><b style="display:block">${t}</b><span class="m">${s}</span></span>${end[0] === "s" ? `<span class="sw"></span>` : end[0] === "go" ? icon("go") : ""}</button>`;
    return {title: "الإعدادات", html: working() + failed("backup") + failed("restore") + `<div class="c list">${row("page", "ai", "spark", "الذكاء الاصطناعي", on.length ? "مربوط: " + on.map(a => a.name).join("، ") : "يكتب أسئلة كتابك ويشرح لك، بمفتاحك المجاني", ["go"])}</div>
      <div class="c list">${row("toggle", "explainEach", "check", "التصحيح بعد كل إجابة", "وإن أطفأته ظهر كله في النتيجة", ["s", S.settings.explainEach])}${S.canAutostart ? row("toggle", "autostart", "power", "يبدأ مع Windows", "مخفيًا بجانب الساعة", ["s", S.settings.autostart]) : ""}</div>
      <div class="c list">${row("backup", "", "save", "انسخ بياناتك احتياطًا", "الكتب والوحدات والاختبارات في ملف واحد", [""])}${row("restore", "", "undo", "استعد نسخة احتياطية", "تحل محل بياناتك الحالية", [""])}</div>
      <div class="c list">${row("support", "", "chat", "الدعم الفني", "بلّغ عن مشكلة أو اسأل سؤالًا", ["go"])}${row("page", "about", "info", "عن البرنامج", `النسخة ${S.version}`, ["go"])}</div>`};
  },
  ai() {
    return {title: "الذكاء الاصطناعي", sub: "يكفي واحد، والثاني يراجع إجابات الأول", html: `<div class="c list">${S.ai.map(a => `<button class="row" data-a="provider" data-x="${a.id}"><span class="g"><b dir="ltr">${esc(a.name)}</b></span>${a.error ? `<span class="tag w">آخر خطأ</span>` : ""}${a.linked ? `<span class="tag f">مربوط</span>` : `<span class="tag ${a.free ? "" : "w"}">${a.free ? "مجاني" : "رخيص"}</span>`}${icon("go")}</button>`).join("")}</div><div class="m">القدرات والتحصيلي لا يحتاجان إليه. ومفاتيحك تبقى في مخزن المفاتيح بهذا الجهاز، ولا تُرسل إلا إلى مزوّدها.</div>`};
  },
  provider(p) {
    const a = S.ai.find(x => x.id === p.id);
    return {title: a.name, sub: a.free ? "مجاني" : "مدفوع ورخيص", html: `<div class="c">${esc(a.note)}</div>` + (a.linked ? `<div class="c"><div class="r good">${icon("check")}<b>مربوط</b></div><div class="m" style="margin-top:4px">النموذج: <bdi dir="ltr">${esc(a.model)}</bdi></div></div>${a.error ? `<div class="panel bad" style="flex:none">آخر خطأ: ${esc(a.error)}</div>` : ""}<div class="sp"></div><button class="b d" data-a="unlink">ألغِ الربط</button>`
      : `<button class="b" data-a="keyPage">${icon("link")}افتح صفحة المفتاح</button>${field("المفتاح", "key", p.key || "", `type="password" dir="ltr" autocomplete="off" spellcheck="false" placeholder="الصق المفتاح هنا"`)}${p.problem ? `<div class="panel bad" style="flex:none">${esc(p.problem)}</div>` : ""}<button class="b p" data-a="link" ${p.busy ? "disabled" : ""}>${p.busy ? `<div class="spin s"></div>أتحقق من المفتاح…` : "اربط"}</button>`)};
  },
  about() {
    return {title: "عن البرنامج", html: `<div class="empty"><img src="/static/logo.png" width="84" height="84" alt="" style="border-radius:20px"><b style="font-size:20px" dir="ltr">Revisal Desktop</b><span>النسخة ${S.version}</span><span>مجاني ومفتوح المصدر. يراجع معك القدرات والتحصيلي من بنكين كاملين بلا إنترنت، وأي منهج بأسئلة يكتبها الذكاء الاصطناعي من كتابك أو ملخصك.</span>
      <button class="b" data-a="repo">${icon("link")}<span dir="ltr">Revisal Desktop</span> على GitHub</button><span dir="ltr" class="m">Copyright (c) 2026 IbnKabed</span></div>`};
  },
};

// ---------- what a press does ----------
const start = async body => { const d = await api("start", body); if (d.id) { await reload(); open_(d.id); } else await reload(); };
const A = {
  back, tab: x => { stack = [{v: x}]; draw(); }, page: x => go(x), stop: async () => { await api("job_stop"); toast("يتوقف بعد هذه الخطوة"); },
  notice: async () => { await api("notice"); S.notice = ""; draw(); }, dropError: () => { S.job.error = ""; draw(); },
  set: (x, e) => { const p = top_(); p[e.dataset.k] = x; p.pg = 0; draw(); }, turn: x => { top_().pg = +x; draw(); },
  open: x => open_(x),
  start: () => { const p = top_(); return start(p.v === "book" ? {track: "book", bookId: p.bookId, unitId: p.unitId || "", count: p.count} : {track: p.v, section: p.section, count: p.count}); },
  weak: async place => { const p = top_(), saved = S.prefs[p.track] || {}; p.key = ""; await start({track: p.track, weak: true, count: saved.count || 10, section: "", bookId: p.bookId, unitId: place}); },
  async choose(x) {
    const p = top_();
    if (p.v !== "run" || answered(p) || p.sending) return;
    p.sending = true;
    try { await api("choose", {id: p.id, index: p.i, option: +x}); p.set.choices[p.i] = +x; } finally { p.sending = false; }
    // an explanation of this very choice may be kept from another time
    if (S.settings.explainEach) p.set.explanations = (await api("set", {id: p.id})).explanations;
    draw();
    if (!S.settings.explainEach) setTimeout(() => top_() === p && answered(p) && A.next(), 350);
  },
  async next() {
    const p = top_();
    if (!answered(p) || p.sending) return;
    if (p.i + 1 < p.set.questions.length) { p.i++; return draw(); }
    p.sending = true;
    try { await api("finish", {id: p.id}); S = await api("state"); await open_(p.id); } finally { p.sending = false; }
  },
  async explain() {
    const p = top_(), i = p.i;
    if (p.asking != null) return;
    p.asking = i; p.problem = null; draw();
    try { p.set.explanations[i] = (await api("explain", {id: p.id, index: i}, true)).text; } catch (e) { p.problem = {i, text: e.message === "offline" ? "البرنامج لا يجيب." : e.message}; }
    p.asking = null;
    if (top_() === p) draw();
  },
  zoom: x => { const m = $("#modal"); m.innerHTML = `<img src="/bank/${esc(x)}" alt="شكل السؤال">`; m.hidden = false; m.end = null; m.onclick = () => { m.onclick = null; closeModal(); }; },
  reviewAll: () => { const p = top_(); go("review", {id: p.id, set: p.set, i: 0, only: "all"}); },
  step: x => { const p = top_(), to = p.list[p.list.indexOf(p.i) + +x]; if (to != null) { p.i = to; draw(); } },
  retry: async () => { const d = await api("retry", {id: top_().id}); await reload(); open_(d.id); },
  refresh: async () => { const d = await api("refresh", {id: top_().id}); await reload(); if (d.id) open_(d.id); },
  async deleteSet() { const p = top_(); if (await ask("حذف هذا الاختبار؟", "تُحذف أسئلته وإجاباتك، وتخرج من «مهاراتي».", "احذفه")) { await api("delete_set", {id: p.id}); stack = [stack[0]]; stack[0].key = ""; await reload(); } },
  pickBook: x => { const p = top_(); p.bookId = x; p.unitId = undefined; p.pg = 0; draw(); },
  addBook: async () => { const d = await api("book_add"); if (d.job) await reload(); },
  async deleteBook() { const b = S.books.find(x => x.id === top_().bookId); if (await ask(`حذف «${b.name}»؟`, "يُحذف الملف ووحداته من البرنامج، وتبقى اختباراتك السابقة. وملفك الأصلي لا يُمس.", "احذفه")) { await api("book_delete", {id: b.id}); stack = [{v: "book"}]; await reload(); } },
  newUnit: () => go("unit", {bookId: top_().bookId}), editUnit: x => go("unit", {bookId: top_().bookId, id: x}),
  async saveUnit() { const p = top_(), d = await api("unit_save", {bookId: p.bookId, id: p.id || "", ...p.m, from: String(p.m.from), to: String(p.m.to)}); stack.pop(); stack[0].unitId = d.id; await reload(); toast("حُفظت الوحدة"); },
  async deleteUnit() { const p = top_(); if (await ask("حذف هذه الوحدة ومهاراتها؟", "يبقى الكتاب واختباراتك السابقة.", "احذفها")) { await api("unit_delete", {bookId: p.bookId, id: p.id}); stack.pop(); await reload(); } },
  toggle: async x => { await api("settings", {[x]: !S.settings[x]}); await reload(); },
  backup: async () => { if ((await api("backup")).job) await reload(); },
  async restore() { if (await ask("تحل النسخة الاحتياطية محل كل بياناتك الحالية؟", "احفظ نسخة من بياناتك الحالية أولًا إن كنت تحتاجها.", "اختر الملف") && (await api("restore")).job) await reload(); },
  provider: x => go("provider", {id: x}), keyPage: () => api("open", {provider: top_().id}), repo: () => api("open"), support: () => api("open", {what: "support"}),
  async link() {
    const p = top_();
    if (p.busy) return;
    p.busy = true; p.problem = ""; draw();
    try { await api("ai_link", {id: p.id, key: p.key || ""}, true); p.key = ""; toast("رُبط بنجاح"); } catch (e) { p.problem = e.message; }
    p.busy = false;
    await reload();
  },
  async unlink() { const a = S.ai.find(x => x.id === top_().id); if (await ask(`إلغاء ربط ${a.name}؟`, "يُحذف مفتاحه من هذا الجهاز.", "ألغِ الربط")) { await api("ai_unlink", {id: a.id}); await reload(); } },
};
document.addEventListener("click", e => {
  const b = e.target.closest("[data-a]");
  if (b && !b.disabled) Promise.resolve(A[b.dataset.a](b.dataset.x, b)).catch(() => {});       // api() has already said what went wrong
});
document.addEventListener("input", e => {
  const d = e.target.dataset, p = top_(), v = e.target.value;
  if (d.count != null) { p.count = +v; $("#n").textContent = v; e.target.style.setProperty("--at", (v - 1) / (e.target.max - 1) * 100 + "%"); }
  else if (d.m) { if (d.m.startsWith("m.")) p.m[d.m.slice(2)] = v; else if (p.v === "provider") p.key = v; }
});
document.addEventListener("change", async e => {
  const p = top_(), d = e.target.dataset;
  if (d.unit != null) { p.unitId = e.target.value; draw(); }
  else if (d.book != null) { p.bookId = e.target.value; p.pg = 0; draw(); }
  else if (p.v === "bookEdit" && d.m) {
    const b = S.books.find(x => x.id === p.bookId);
    b[d.m] = e.target.value;
    try { await api("book_save", {id: b.id, name: b.name, subject: b.subject, grade: b.grade}); S = await api("state"); } catch { /* said */ }
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { if (!$("#modal").hidden) closeModal(); else if (document.documentElement.dataset.os === "win") api("hide"); return; }
  const p = top_(), typing = /^(INPUT|SELECT)$/.test(e.target.tagName);
  if (!$("#modal").hidden || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === "Enter" && typing) { if (p.v === "provider") A.link(); if (p.v === "unit") A.saveUnit().catch(() => {}); return; }
  if (typing || e.repeat) return;
  const k = "1234".indexOf(e.key) >= 0 ? "1234".indexOf(e.key) : "١٢٣٤".indexOf(e.key);
  if (p.v === "run" && k >= 0 && k < 4) A.choose(k).catch(() => {});
  else if (p.v === "run" && e.key === "Enter" && answered(p)) { e.preventDefault(); A.next().catch(() => {}); }
  else if (p.v === "review" && (e.key === "ArrowLeft" || e.key === "ArrowRight")) A.step(e.key === "ArrowLeft" ? 1 : -1);
});
// another height, or a page drawn smaller: what was left out may fit now; never while something is being typed
let resized;
addEventListener("resize", () => { clearTimeout(resized); resized = setTimeout(() => { if (S && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) draw(); }, 80); });
document.addEventListener("contextmenu", e => { if (!/^(INPUT|TEXTAREA)$/.test(e.target.tagName)) e.preventDefault(); });
reload().catch(() => {});
