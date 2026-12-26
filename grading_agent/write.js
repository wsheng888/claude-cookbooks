"use strict";
// The Write part: courses, lectures, question bank and exams. It uses el, attempt and fmt from page.html.
let desk = null, deskDirty = false, paper = null;
const TYPES = { true_false: "True or False", multiple_choice: "Multiple Choice", short_answer: "Briefly Answered Questions", calculation: "Calculation", design: "Design", code: "Reading and Writing Code", figure: "Figure Analysis" };
// Number of each type, total points and minutes to start with.
const START = { "Quiz": [[4, 3, 2, 1, 0, 0, 0], 20, 20], "Homework": [[0, 0, 4, 3, 1, 1, 0], 50, 0], "Midterm Exam": [[8, 6, 5, 3, 1, 1, 1], 100, 75], "Final Exam": [[10, 8, 6, 4, 1, 2, 1], 100, 110] };
const worth = q => q.rubric.reduce((a, r) => a + (r.points || 0), 0);
const pts = n => `${fmt(n)} point${n === 1 ? "" : "s"}`;
const LETTERS = "ABCDEFGH";

async function call(method, path, body) {
  const r = await fetch("/api/" + path, { method, headers: { "X-Grading-Page": "1" }, body: body === undefined ? undefined : body instanceof Blob ? body : JSON.stringify(body) });
  if (r.ok && !r.headers.get("Content-Type").includes("json")) return r.blob();
  const data = await r.json().catch(() => ({ error: "The program did not answer. Is it still running?" }));
  if (!r.ok) throw new Error(data.error);
  return data;
}
const isDesk = id => id === "write" || id.startsWith("course/") || id.startsWith("exam/");
async function loadDesk(id) {
  const [kind, key] = id.split("/");
  if (kind === "write") desk = { page: "write", courses: await call("GET", "courses"), exams: await call("GET", "exams"), plan: desk?.plan };
  else {
    const data = await call("GET", `${kind}s/${key}`);
    if (deskDirty && desk?.id === key) { desk.running = data.running; desk.cost = data.cost; }
    else { deskDirty = false; desk = { page: kind, ...data }; }
    if (data.running.task) timer = setTimeout(poll, 2000);
  }
}
const act = (method, path, body) => attempt(async () => { await call(method, path, body); await load(); });

function figure(q) {
  if (!q.figure_svg) return null;
  return el("img", { class: "fig", alt: q.figure_description, src: "data:image/svg+xml;charset=utf-8," + encodeURIComponent(q.figure_svg) });
}
function prose(text) {
  return text.split(/^```.*$\n?/m).map((part, i) => !part.trim() ? null : el(i % 2 ? "pre" : "div", { class: i % 2 ? "code" : "prose" }, part.replace(/^\n+|\n+$/g, "")));
}

// ----- Start page -----
function deskHome() {
  const { courses, exams } = desk, name = el("input", { placeholder: "For example: ECEN4213", "aria-label": "New course" });
  const add = e => { e.preventDefault(); attempt(async () => { const r = await call("POST", "courses", { name: name.value }); location.hash = "course/" + r.id; }); };
  const list = el("section", {}, el("h2", {}, "Courses"), el("p", { class: "soft" }, "Open a course to upload its lectures and old exams."),
    courses.length ? el("ul", {}, courses.map(c => el("li", {}, el("a", { href: "#course/" + c.id }, c.name), ` (${c.lectures.length} lectures, ${c.bank} questions in the bank)`))) : null,
    el("form", { class: "row", onsubmit: add }, el("div", { style: "flex:1;min-width:200px" }, name), el("button", { class: courses.length ? "" : "main" }, "Add course")));
  const ready = courses.filter(c => c.lectures.length);
  return [el("h1", {}, "Write an exam"), ready.length ? planForm(ready) : null, list,
    exams.length ? el("section", {}, el("h2", {}, "Exams"), el("ul", {}, exams.map(x => el("li", {}, el("a", { href: "#exam/" + x.id }, `${x.course} ${x.title}`), `, ${x.semester}${x.finished ? "" : " (not finished)"}`)))) : null];
}
function planForm(courses) {
  const fresh = kind => { const [n, total, minutes] = START[kind]; return { kind, title: kind, counts: Object.fromEntries(Object.keys(TYPES).map((t, i) => [t, n[i]])), total, minutes }; };
  const p = desk.plan ??= { course: courses[0].id, semester: desk.exams[0]?.semester || "", first: 1, last: courses[0].lectures.length, difficulty: "mixed", avoid: true, pictures: true, wish: "", ...fresh("Quiz") };
  const course = courses.find(c => c.id === p.course) || courses[0];
  const field = (label, input, width = 150) => el("label", { style: `flex:1;min-width:${width}px` }, label, input);
  const pick = (values, value, change) => { const s = el("select", { onchange: e => change(e.target.value) }, values.map(([v, t]) => el("option", { value: v }, t))); s.value = value; return s; };
  const text = (key, props) => el("input", { value: p[key], oninput: e => p[key] = e.target.value, ...props });
  const num = (o, key, props) => el("input", { type: "number", min: 0, value: o[key], oninput: e => { o[key] = Number(e.target.value); sum(); }, ...props });
  const lectures = course.lectures.map((n, i) => [i + 1, `${i + 1}. ${n.replace(/\.[^.]+$/, "")}`]);
  const line = el("p", { class: "soft" }), sum = () => line.textContent = `${Object.values(p.counts).reduce((a, b) => a + b, 0)} questions, ${fmt(p.total)} points`; sum();
  const send = e => { e.preventDefault(); attempt(async () => {
    const { course: id, ...plan } = p; const r = await call("POST", "exams", { course: id, plan: { ...plan, first: Number(p.first), last: Number(p.last) } }); desk.plan = null; location.hash = "exam/" + r.id; }); };
  return el("section", {}, el("h2", {}, "New exam"), el("form", { onsubmit: send },
    el("div", { class: "row" }, field("Course", pick(courses.map(c => [c.id, c.name]), course.id, v => { p.course = v; p.first = 1; p.last = courses.find(c => c.id === v).lectures.length; render(); })),
      field("Semester", text("semester", { placeholder: "For example: Spring 2027", required: "" })), field("Kind", pick(Object.keys(START).map(k => [k, k]), p.kind, v => { Object.assign(p, fresh(v)); render(); })), field("Title", text("title", { required: "" }))),
    el("div", { class: "row", style: "margin-top:10px" }, field("From lecture", pick(lectures, p.first, v => { p.first = Number(v); if (p.last < p.first) { p.last = p.first; render(); } }), 220), field("To lecture", pick(lectures, p.last, v => { p.last = Number(v); if (p.last < p.first) { p.first = p.last; render(); } }), 220)),
    el("h3", {}, "Number of questions"), el("div", { class: "counts" }, Object.entries(TYPES).map(([k, t]) => el("label", {}, t, num(p.counts, k, { max: 60, step: 1 })))),
    el("div", { class: "row", style: "margin-top:10px" }, field("Total points", num(p, "total", { min: 0.5, step: 0.5 })), field("Minutes (0 for no limit)", num(p, "minutes", { step: 1 })), field("Difficulty", pick(["easy", "medium", "hard", "mixed"].map(d => [d, d]), p.difficulty, v => p.difficulty = v))),
    el("label", { style: "display:block;margin:12px 0" }, el("input", { type: "checkbox", class: "box", checked: p.avoid, onchange: e => p.avoid = e.target.checked }), " Avoid questions that were used before"),
    el("label", { style: "display:block;margin:12px 0" }, el("input", { type: "checkbox", class: "box", checked: p.pictures, onchange: e => p.pictures = e.target.checked }), " Look at the pictures in the PDF lectures too (about $0.20 more for each lecture of 30 pages)"),
    el("label", {}, "Anything else? (optional)", el("textarea", { value: p.wish, oninput: e => p.wish = e.target.value, placeholder: "For example: one design question about interrupts, linked to Lab 3" })),
    line, el("button", { class: "main" }, "Write the exam")));
}

// ----- Course page -----
function coursePage() {
  const c = desk, off = !!c.running.task || !!uploading;
  const up = (kind, accept, label) => el("label", { class: "pick" + (off ? " off" : "") }, label, el("input", { type: "file", multiple: true, accept, disabled: off, onchange: e => { const files = [...e.target.files]; attempt(async () => {
    const bad = [];
    for (const [i, f] of files.entries()) { uploading = `Uploading ${i + 1} of ${files.length}`; render(); try { if (f.size > 60e6) throw new Error("over 60 MB"); await call("PUT", `courses/${c.id}/${kind}?name=${encodeURIComponent(f.name)}`, f); } catch (x) { bad.push(x.message.includes(f.name) ? x.message : `${f.name}: ${x.message}`); } }
    uploading = ""; await load(); if (bad.length) throw new Error(bad.join(" ")); }); } }));
  const files = (kind, numbered) => el("ol", { class: "files" + (numbered ? " num" : "") }, c.files[kind].map(n => el("li", {}, el("span", {}, n, numbered && !/\.pdf$/i.test(n) ? el("span", { class: "soft" }, " (text only, save it as PDF to include the pictures)") : null), el("button", { class: "x", "aria-label": "Remove " + n, disabled: off, onclick: () => act("DELETE", `courses/${c.id}/${kind}?name=${encodeURIComponent(n)}`) }, "✕"))));
  const title = el("input", { placeholder: "For example: Final Exam" }), semester = el("input", { placeholder: "For example: Fall 2026" });
  const importing = c.running.task === "import";
  return [el("p", {}, el("a", { href: "#write" }, "← Write an exam")), el("h1", {}, c.name), uploading ? el("p", { role: "status" }, uploading) : null,
    el("section", {}, el("h2", {}, "Course material"), el("div", { class: "cards" },
      el("div", { class: "card" }, el("b", {}, "Lectures"), el("p", {}, "PDF is best: Claude sees the text and the pictures. From PowerPoint and Word it reads only the text. The order below is the lecture number, so put the number in the file name."), up("lectures", ".pdf,.pptx,.docx", "Upload lectures"), files("lectures", true)),
      el("div", { class: "card" }, el("b", {}, "Labs (optional)"), el("p", {}, "Lab guides and code. Code and design questions use them."), up("labs", ".pdf,.pptx,.docx,.txt,.md,.c,.h,.cpp,.hpp,.ino,.py,.s,.asm,.launch,.yaml", "Upload labs"), files("labs")))),
    el("section", {}, el("h2", {}, "Add an old exam or homework"), el("p", { class: "soft" }, "One exam at a time, together with its answer key if you have it. Every question goes into the bank below. Use a version without student names."),
      importing ? [el("p", { role: "status" }, "Copying the questions. This can take a few minutes."), el("progress")] : [up("past", ".pdf,.docx,.png,.jpg,.jpeg,.webp", "Upload old exam"), files("past"),
        c.files.past.length ? el("form", { class: "row", style: "margin-top:12px", onsubmit: e => { e.preventDefault(); act("POST", `courses/${c.id}/import`, { title: title.value, semester: semester.value }); } }, el("label", { style: "flex:1;min-width:180px" }, "Which exam", title), el("label", { style: "flex:1;min-width:180px" }, "Semester", semester), el("button", { class: "main", disabled: off }, "Add to the bank")) : null]),
    el("section", {}, el("h2", {}, `Question bank (${c.bank.length})`), c.bank.length ? bankList(c.bank, q => el("button", { class: "small", disabled: off, onclick: () => confirm("Remove this question from the bank?") && act("DELETE", `courses/${c.id}/bank?uid=${q.uid}`) }, "Remove")) : el("p", { class: "soft" }, "Empty. Old exams and the exams you finish here go into it.")),
    c.cost ? el("p", { class: "soft" }, `Estimated cost for copying old exams: $${c.cost.toFixed(2)}`) : null];
}
function bankList(bank, button) {
  return Object.entries(TYPES).map(([k, t]) => { const qs = bank.filter(q => q.type === k); return qs.length ? el("details", {}, el("summary", {}, `${t} (${qs.length})`), qs.map(q => el("div", { class: "q" }, prose(q.question), figure(q), q.options.length ? el("ol", { type: "A" }, q.options.map(o => el("li", {}, o))) : null,
    q.figure_description && !q.figure_svg ? el("p", { class: "soft" }, "The original has a figure: " + q.figure_description) : null,
    el("div", { class: "row", style: "align-items:center" }, button(q), el("span", { class: "soft" }, `${q.topic}. Used in: ${q.used.map(u => `${u.title}, ${u.semester}`).join("; ")}`))))) : null; });
}

// ----- Exam page -----
function examPage() {
  const x = desk, r = x.running, off = !!r.task || !!uploading, qs = x.questions, total = qs.reduce((a, q) => a + worth(q), 0), minutes = qs.reduce((a, q) => a + (q.minutes || 0), 0);
  const head = [el("p", { class: "noprint" }, el("a", { href: "#write" }, "← Write an exam")), el("h1", { class: "noprint" }, `${x.course} ${x.title}`), el("p", { class: "soft noprint" }, `${x.semester}. Lectures: ${x.lectures.map(n => n.replace(/\.[^.]+$/, "")).join(", ")}`)];
  if (r.task === "write") return [...head, el("section", {}, el("p", { role: "status" }, `${r.now || "Starting"}. This can take several minutes.`), el("progress"), el("p", { class: "soft" }, "You can close this page. Keep the terminal window open."))];
  if (!qs.length) return [...head, el("section", {}, el("p", {}, "There are no questions yet."), el("button", { class: "main", onclick: () => act("POST", `exams/${x.id}/write`) }, "Write the exam"))];
  const save = async () => { await call("PUT", `exams/${x.id}/questions`, x.questions); deskDirty = false; await load(); };
  const change = () => { deskDirty = true; render(); };
  const first = fn => attempt(async () => { if (deskDirty) await save(); await fn(); });
  const checks = qs.filter(q => q.note).length;
  const word = solution => first(async () => {
    uploading = "Making the Word file"; render();
    try {
      const figures = {}; for (const q of desk.questions) if (q.figure_svg) figures[q.uid] = await toPng(q.figure_svg);
      const blob = await call("POST", `exams/${x.id}/word`, { solution, figures }), a = el("a", { href: URL.createObjectURL(blob), download: `${x.course} ${x.title} ${x.semester}${solution ? " Solution" : ""}.docx`.replace(/[\\/:*?"<>|]/g, "-") });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } finally { uploading = ""; }
  });
  const pdf = solution => first(async () => { paper = { solution }; render(); await Promise.all([...document.querySelectorAll(".paper img")].map(i => i.decode().catch(() => {}))); setTimeout(print, 50); });
  const top = el("section", { class: "noprint" }, el("div", { class: "tiles" }, [[qs.length, "questions"], [fmt(total), `points (you asked for ${fmt(x.plan.total)})`], [fmt(Math.round(minutes)), x.minutes ? `estimated minutes of ${fmt(x.minutes)}` : "estimated minutes"], [checks, "to check"]].map(([n, t]) => el("div", { class: "tile" }, el("b", {}, n), el("span", {}, t)))),
    el("p", { class: "soft" }, "Claude solved every question a second time and rewrote the ones with a problem. Read every question and answer yourself before students see it."),
    r.task ? [el("p", { role: "status" }, `${r.now || "Working"}. This can take a few minutes.`), el("progress")] : null, uploading ? el("p", { role: "status" }, uploading) : null,
    el("div", { class: "row" }, el("button", { disabled: off || !deskDirty, onclick: () => attempt(save) }, "Save changes"), el("button", { class: x.finished && !deskDirty ? "" : "main", disabled: off, onclick: () => first(() => call("POST", `exams/${x.id}/finish`).then(load)) }, x.finished && !deskDirty ? "✓ Finished" : "Finish the exam"),
      el("button", { disabled: off, onclick: () => word(false) }, "Exam in Word"), el("button", { disabled: off, onclick: () => word(true) }, "Solution in Word"), el("button", { disabled: off, onclick: () => pdf(false) }, "Exam as PDF"), el("button", { disabled: off, onclick: () => pdf(true) }, "Solution as PDF")),
    x.finished && !deskDirty ? el("div", { style: "margin-top:12px" }, el("p", {}, "The questions are in the bank, marked as used this semester. When you have the students' work, grade it with this exam: the questions, answers and points are taken over."), el("button", { class: "main", disabled: off, onclick: () => attempt(async () => { const g = await call("POST", `exams/${x.id}/grade`); location.hash = g.id; }) }, "Grade this exam"))
      : el("p", { class: "soft" }, "Finish puts the questions in the bank, marks them as used, and lets you grade the exam here."),
    x.cost ? el("p", { class: "soft" }, `Estimated cost so far: $${x.cost.toFixed(2)}`) : null);
  const card = (q, i) => {
    const near = d => qs[i + d]?.type === q.type, move = d => { [qs[i], qs[i + d]] = [qs[i + d], qs[i]]; change(); }, open = q.uid === desk.edit;
    const set = (o, k, number) => e => { o[k] = number ? parseFloat(e.target.value) : e.target.value; if (!deskDirty) { deskDirty = true; document.querySelectorAll(".savehint").forEach(h => h.hidden = false); } };
    const area = (label, o, k) => el("label", {}, label, el("textarea", { value: o[k], disabled: off, oninput: set(o, k) }));
    return el("section", { class: "noprint", id: "q" + q.uid }, i === 0 || qs[i - 1].type !== q.type ? el("h2", {}, TYPES[q.type]) : null,
      q.note ? el("div", { class: "note" }, el("b", {}, "Please check: "), q.note, " ", el("button", { class: "small", disabled: off, onclick: () => { q.note = ""; change(); } }, "Checked")) : null,
      open ? [area("Question", q, "question"), q.options.map((o, n) => el("label", {}, "Option " + LETTERS[n], el("input", { value: o, disabled: off, oninput: set(q.options, n) }))), figure(q), q.figure_svg || q.figure_description ? area("Figure in words (used for grading)", q, "figure_description") : null,
          area("Answer", q, "answer"), el("div", { class: "soft" }, "Points and what earns them"), q.rubric.map((it, n) => el("div", { class: "item two" }, el("input", { type: "number", min: 0.5, step: 0.5, value: it.points, disabled: off, "aria-label": "Points", oninput: set(it, "points", true) }), el("textarea", { value: it.criterion, disabled: off, "aria-label": "Criterion", oninput: set(it, "criterion") }), el("button", { class: "x", disabled: off, "aria-label": "Remove item", onclick: () => { q.rubric.splice(n, 1); change(); } }, "✕"))),
          el("button", { class: "small", disabled: off, onclick: () => { q.rubric.push({ points: 1, criterion: "" }); change(); } }, "Add item")]
        : [el("b", {}, `${i + 1}. (${pts(worth(q))})`), prose(q.question), figure(q), q.options.length ? el("ol", { type: "A" }, q.options.map(o => el("li", {}, o))) : null,
          el("details", {}, el("summary", {}, "Answer and points"), prose(q.answer), el("ul", {}, q.rubric.map(it => el("li", {}, `${fmt(it.points)}: ${it.criterion}`)))),
          el("p", { class: "soft" }, [q.topic, q.source, q.difficulty, q.minutes ? `${fmt(q.minutes)} min` : ""].filter(Boolean).join(" · "))],
      el("div", { class: "row", style: "margin-top:10px" }, el("button", { class: "small", disabled: off, onclick: () => { desk.edit = open ? null : q.uid; render(); } }, open ? "Close" : "Edit"),
        el("button", { class: "small", disabled: off, onclick: () => { const wish = prompt("What should the new question be like? You can leave this empty."); if (wish !== null) first(() => call("POST", `exams/${x.id}/replace`, { uid: q.uid, wish }).then(load)); } }, "Write another one"),
        near(-1) ? el("button", { class: "small", disabled: off, onclick: () => move(-1) }, "Up") : null, near(1) ? el("button", { class: "small", disabled: off, onclick: () => move(1) }, "Down") : null,
        el("button", { class: "small", disabled: off, onclick: () => { if (confirm("Remove this question from the exam?")) { qs.splice(i, 1); change(); } } }, "Remove"), el("span", { class: "savehint soft", hidden: "" }, "Not saved yet")));
  };
  const bank = x.bank.length ? el("section", { class: "noprint" }, el("h2", {}, "Add a question from the bank"), bankList(x.bank, q => el("button", { class: "small", disabled: off, onclick: () => first(() => call("POST", `exams/${x.id}/add`, { uid: q.uid }).then(load)) }, "Add to the exam"))) : null;
  return [...head, top, ...qs.map(card), bank, paper ? paperPage(x, paper.solution) : null,
    el("p", { class: "noprint" }, el("button", { class: "small", disabled: off, onclick: () => confirm("Delete this exam? Questions of a finished exam stay in the bank.") && attempt(async () => { await call("POST", `exams/${x.id}/remove`); deskDirty = false; location.hash = "write"; }) }, "Delete this exam"))];
}
function paperPage(x, solution) {
  const qs = x.questions, gap = { short_answer: 110, calculation: 240, design: 340, code: 200, figure: 180 };
  return el("div", { class: "paper" }, el("h1", {}, `${x.course} ${x.title}${solution ? " Solution" : ""}`), el("p", { style: "text-align:center" }, x.semester), solution ? null : el("p", {}, "Name: ______________________________ Student ID: ________________"),
    el("p", {}, `Total: ${fmt(qs.reduce((a, q) => a + worth(q), 0))} points${x.minutes ? `. Time: ${fmt(x.minutes)} minutes` : ""}`),
    qs.map((q, i) => [i === 0 || qs[i - 1].type !== q.type ? el("h2", {}, `${TYPES[q.type]} (${pts(qs.filter(o => o.type === q.type).reduce((a, o) => a + worth(o), 0))})`) : null,
      el("div", { class: "pq" }, el("b", {}, `${i + 1}. (${pts(worth(q))})`), prose(q.question), figure(q), !q.figure_svg && q.figure_description ? el("p", {}, `[Add the figure here: ${q.figure_description}]`) : null, q.options.length ? el("ol", { type: "A" }, q.options.map(o => el("li", {}, o))) : null,
        solution ? [el("b", {}, "Answer"), prose(q.answer), el("ul", {}, q.rubric.map(it => el("li", {}, `${fmt(it.points)}: ${it.criterion}`)))] : q.type === "true_false" ? el("p", {}, "True", el("span", { style: "margin-left:40px" }, "False")) : null),
      !solution && x.kind !== "Homework" && gap[q.type] ? el("div", { style: `height:${gap[q.type]}px` }) : null]));
}
async function toPng(svg) {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement, box = (doc.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
  const w = 1400, h = Math.min(Math.max(Math.round(w * (box[3] / box[2] || 0.6)), 100), 2800);
  doc.setAttribute("width", w); doc.setAttribute("height", h);
  const img = new Image(); img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(doc)); await img.decode();
  const c = el("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, w, h); g.drawImage(img, 0, 0, w, h);
  return c.toDataURL("image/png").split(",")[1];
}
const deskPage = () => desk.page === "write" ? deskHome() : desk.page === "course" ? coursePage() : examPage();
