// The page: the formula and its settings on the left, the drawing on the right.
import { $, el } from "./dom.js";
import { help, prepareHelp } from "./help.js";
import { onFailure, python } from "./python.js";
import { View3D, supported } from "./view3d.js";

const EXAMPLES = ["a ^ b", "(a & b) | (b & c) | (a & c)", "a <-> (b <-> c)", "((a -> b) -> a) & (c | ~d)"];
let env = {}, names = {}, pattern = null, folded = null, latest = 0;
let shows = "folded";           // the creases for the inputs; or "pattern", "steps" or "paper"
let paper = null;               // the folded paper, once asked for
let steps = null, whole = false;  // the folding steps, once asked for; are all of them wanted
let models = {}, chosen = {};   // what Python says of each model; the settings the user has touched
const FIRST = 24;               // steps shown at first
let in3d = false, view = null;  // is the 3D view wanted; the view, once opened

/** A function of web.py about the folding for the current inputs. */
const ask = (call, ...args) => python(call, JSON.stringify(env), ...args);

function fail(text) { $("status").className = "error"; $("status").textContent = text; $("drawing").classList.remove("busy"); }
function say(text) { $("status").className = ""; $("status").textContent = text; }

function draw() {
  $("drawing").innerHTML = shown().svg;
  const svg = $("drawing").firstElementChild;
  if (!svg.getAttribute("viewBox"))
    svg.setAttribute("viewBox", `0 0 ${parseFloat(svg.getAttribute("width"))} ${parseFloat(svg.getAttribute("height"))}`);
  const box = svg.viewBox.baseVal, least = shows === "folded" && folded ? .5 : .75;
  const sheet = shows === "steps" || (least === .75 && box.height > 1.5 * box.width);  // read from top to bottom
  $("drawing").classList.toggle("scroll", model().scroll);
  $("drawing").classList.toggle("sheet", model().scroll && sheet);
  svg.style.setProperty("--least-w", least * box.width + "px");
  svg.style.setProperty("--least-h", least * box.height + "px");
  $("drawing").classList.remove("busy");
  const open = space();
  $("drawing").hidden = open; $("space").hidden = !open;
  const chosen = svg.querySelector(".chosen")?.getBoundingClientRect(), frame = $("drawing").getBoundingClientRect();
  if (chosen && (chosen.left < frame.left || chosen.right > frame.right))
    $("drawing").scrollLeft += (chosen.left + chosen.right - frame.left - frame.right) / 2;
  $("in3d").textContent = open ? "Show the drawing" : "Show in 3D";
  $("flat").textContent = otherCreases() === "folded"
    ? model().paper ? "Show the creases for these inputs" : "Show the folded state"
    : model().paper ? "Show the creases for all inputs" : "Show the crease pattern";
  $("creases").setAttribute("aria-pressed", shows !== "paper"); $("paper").setAttribute("aria-pressed", shows === "paper");
  $("steps").textContent = shows === "steps" ? "Show the folded state" : "Show the folding steps";
  $("all").hidden = !(shows === "steps" && steps && !whole && steps.count > FIRST);
  if (!$("all").hidden) $("all").textContent = `Show more of the ${steps.count} steps`;
  for (const b of ["flat", "steps", "svg", "pdf", "fold", "simulate", "creases", "paper"]) $(b).disabled = !folded;
  $("in3d").disabled = !folded;
  $("notes").replaceChildren(...[...pattern.notes, ...(folded?.notes ?? [])].map(t =>
    el("li", { textContent: t })));
}

/** The creases shown first: "pattern", for all inputs, or "folded", for the current ones; and those the button leads to. */
/** The button to the page written about this kind of origami, if there is one. */
function linkPage() {
  const page = model().page;
  $("page").hidden = !page;
  if (page) [$("page").textContent, $("page").href] = page;
}
const creases = () => model().general ? "pattern" : "folded";
const otherCreases = () => (shows === "pattern" || shows === "folded" ? shows : creases()) === "pattern" ? "folded" : "pattern";
const model = () => models[$("model").value] ?? {};
const shown = () => !folded || shows === "pattern" ? pattern : shows === "steps" && steps ? steps : shows === "paper" && paper ? paper : folded;

/** Go to a view, asking Python for the folding steps if they are wanted. */
async function show(view, me = latest) {
  shows = view;
  if (view === "steps" && !steps) {
    $("drawing").classList.add("busy");
    const r = await ask("steps", whole ? 0 : FIRST);
    if (me !== latest) return;
    if (r.error) return fail(r.error);
    steps = r;
  }
  if (view === "paper" && !paper) {
    $("drawing").classList.add("busy");
    const r = await ask("paper");
    if (me !== latest) return;
    if (r.error) return fail(r.error);
    paper = r;
  }
  draw();
  if (space()) load3d(me);
}

/** The controls of the model's own settings. */
function buildSettings() {
  chosen = {};
  $("more").replaceChildren(...(model().examples ?? []).map(e => example(...e)));
  $("more").hidden = !model().examples?.length;
  $("settings").replaceChildren(...(model().settings ?? []).map(s => {
    const row = el("label", { className: "setting" });
    const value = el("output");
    let input;
    if (s.choices.length) {
      input = el("select");
      input.append(...s.choices.map(([v, text]) => new Option(text, v)));
      input.onchange = () => { chosen[s.name] = input.value; if (s.paper) shows = "paper"; if (s.view) return adjust(); forgetAutomatic(); compile(); };
    } else {
      input = el("input", { type: "range", min: s.low, max: s.high });
      input.oninput = () => { value.textContent = input.value + s.unit; if (s.view) { chosen[s.name] = Number(input.value); adjust(); } };
      if (!s.view) input.onchange = () => { chosen[s.name] = Number(input.value); compile(); };
    }
    input.id = "set-" + s.name;
    if (s.default !== null) input.value = s.default;
    row.append(el("span", { textContent: s.label }), input);
    if (!s.choices.length) row.append(value);
    return row;
  }));
}
/** Redraw after a change of view, one drawing at a time: while the slider moves, some are skipped. */
let adjusting = false, again = false;
async function adjust() {
  if (adjusting) { again = true; return; }
  if (!folded) return;
  adjusting = true;
  do {
    again = false;
    const me = latest, r = await ask("adjust", JSON.stringify(chosen));
    if (!folded) break;
    if (me !== latest) { again = true; continue; }  // another folding came in between
    if (r.error) { fail(r.error); break; }
    folded.svg = r.svg; steps = paper = null;
    await show(shows);
  } while (again);
  adjusting = false;
}
/** Settings left to the model suit one formula: let it choose again for another. */
function forgetAutomatic() { for (const s of model().settings ?? []) if (s.default === null) delete chosen[s.name]; }

/** Is the 3D view open? The crease pattern is always a drawing, and flat folding has no 3D view. */
const space = () => in3d && shows === "folded" && !!folded && has3d();
const has3d = () => model().scene && supported();

/** Put the current folding in the 3D view, folding it from flat. */
async function load3d(me) {
  const scene = await ask("scene");
  if (me !== latest || !space()) return;
  if (scene.error) return fail(scene.error);
  view ??= new View3D($("view"));
  view.animation = null;
  view.fold = 0;
  view.show(scene);
  view.animate(Number($("folding").value), 600);
}

async function compile() {
  const me = ++latest;
  say("Folding… (large formulas can take a minute)"); $("drawing").classList.add("busy");
  $("steps").hidden = !model().steps; $("all").hidden = true;
  if (shows === "steps" && !model().steps || shows === "paper" && !model().paper) shows = creases();
  $("views").hidden = !model().paper; $("creases").textContent = model().unfolded;
  whole = false;
  for (const b of ["flat", "steps", "svg", "pdf", "fold", "simulate", "in3d", "creases", "paper"]) $(b).disabled = true;
  $("in3d").hidden = !has3d();
  $("inputs").replaceChildren();
  const r = await python("compile", $("formula").value, $("model").value, JSON.stringify(chosen));
  if (me !== latest) return;
  if (r.error) { $("notes").replaceChildren(); return fail(r.error); }
  pattern = r; folded = null;
  for (const s of model().settings) {
    const input = $("set-" + s.name);
    input.value = r.settings[s.name];
    if (!s.choices.length) input.nextElementSibling.textContent = r.settings[s.name] + s.unit;
  }
  env = Object.fromEntries(r.variables.map(v => [v, env[v] ?? false]));
  $("inputs").replaceChildren(...r.variables.map(v => {
    const b = el("button", { textContent: names[v] ?? v });
    b.setAttribute("aria-pressed", env[v]);
    b.onclick = () => { env[v] = !env[v]; b.setAttribute("aria-pressed", env[v]); if (shows === "pattern") shows = creases(); refold(); };
    return b;
  }));
  refold();
}

async function refold() {
  const me = ++latest;
  $("drawing").classList.add("busy");
  if (space()) view?.animate(0, 300);  // unfold while the next folding is computed
  const r = await ask("fold");
  if (me !== latest) return;
  if (r.error) return fail(r.error);
  folded = r; steps = paper = null;
  if (r.ok) say(`The paper says ${r.output ? "true" : "false"}.`);
  else fail("The folding does not give the formula's value: please report this.");
  show(shows, me);
}

function save(text, type, name) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

$("go").onclick = () => { names = {}; forgetAutomatic(); compile(); };
$("formula").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("go").click(); } };
$("model").onchange = () => { if (shows === "pattern" || shows === "folded") shows = creases(); buildSettings(); linkPage(); compile(); help(model()); };
prepareHelp(model, fail);
onFailure(why => fail("The program could not start: " + why));
$("flat").onclick = () => show(otherCreases());
$("creases").onclick = () => show(creases());
$("paper").onclick = () => show("paper");
$("steps").onclick = () => show(shows === "steps" ? "folded" : "steps");
$("all").onclick = () => { whole = true; steps = null; show("steps"); };
$("in3d").onclick = () => { in3d = !space(); if (in3d) shows = "folded"; draw(); if (in3d) load3d(latest); };
$("folding").oninput = e => { if (view) { view.animation = null; view.setFold(Number(e.target.value)); } };
$("heights").oninput = e => { $("times").textContent = "×" + e.target.value; view?.setHeights(Number(e.target.value)); };
$("svg").onclick = () => save(shown().svg, "image/svg+xml", shows + ".svg");
const foldFile = () => ask("fold_file");
$("fold").onclick = async () => save(JSON.stringify(await foldFile()), "application/json", "folded.fold");
$("pdf").onclick = () => window.print();
$("simulate").onclick = () => {
  const site = "https://origamisimulator.org", file = foldFile();
  // no such demo: otherwise its default one loads after our folding and replaces it
  const tab = window.open(site + "/?model=none");
  const send = async e => {
    if (e.origin !== site || e.source !== tab || e.data?.status !== "ready") return;
    removeEventListener("message", send);
    tab.postMessage({ op: "importFold", fold: await file }, site);
  };
  addEventListener("message", send);
};
$("cxt").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  const r = await python("context", await file.text());
  if (r.error) return fail(r.error);
  $("formula").value = r.formula;
  names = r.names; env = {};
  forgetAutomatic();
  compile();
};
const example = (name, formula) => el("button",
  { textContent: name, title: formula, onclick: () => { $("formula").value = formula; $("go").click(); } });
$("examples").append(...EXAMPLES.map(t => example(t, t)));

const info = await python("info");
if (info.error) fail("The program could not start: " + info.error);
else {
  models = Object.fromEntries(info.models.map(m => [m.name, m]));
  $("model").append(...info.models.map(m => new Option(m.description, m.name)));
  $("model").value = "flat";
  shows = creases();
  buildSettings(); linkPage();
  help(model());
  env = { a: true, b: true, c: true };
  compile();
}
