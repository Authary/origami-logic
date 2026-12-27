// The help panel. It stays open from one kind of origami to another, when they have a text.
import { $, el } from "./dom.js";
import { python } from "./python.js";

let helping = false, current = null;  // the name of the kind of origami
let report, close;  // see prepareHelp
const texts = {}, pictures = {};  // what Python has already given
const bullets = (list, tag = "ul") => el(tag, {}, ...list.map(t => el("li", {}, t)));
const table = ({ head, rows }) => el("table", {},
  el("thead", {}, el("tr", {}, ...head.map(t => el("th", { scope: "col" }, t)))),
  el("tbody", {}, ...rows.map(r => el("tr", {}, ...r.map((t, i) => i ? el("td", {}, t) : el("th", { scope: "row" }, t))))));

const paragraphs = list => (list ?? []).map(t => t.head ? table(t) : el("p", {}, t));

/** Show what goes with the kind of origami now chosen. `model` is what Python says of it. */
export async function help(model, focus = false) {
  const name = current = model.name, open = helping && !!model.tagline;
  $("about").hidden = !model.tagline;
  $("tagline").textContent = model.tagline ?? "";
  $("explain").setAttribute("aria-expanded", open);
  if (!open) { $("help").hidden = true; document.body.classList.remove("helping"); return; }
  const r = texts[name] ??= await python("explain", name);
  if (r.error) { delete texts[name]; return report(r.error); }
  if (name !== current || !helping) return;  // changed in the meantime
  const { common, model: m } = r, x = m.example;
  const drawings = x.figures.map(f => el("div", { className: "wait" }));
  $("help").replaceChildren(
    el("header", {}, el("h2", { id: "helpTitle", tabIndex: -1 }, m.name), el("button", { onclick: close }, "Close")),
    el("p", { className: "tagline" }, m.tagline),
    el("p", {}, m.summary),
    el("h3", {}, "What you see"), bullets(m.see),
    el("h3", {}, "How to read it"), bullets(m.read),
    el("h3", {}, "Example"), el("h4", {}, x.title), ...paragraphs(x.text),
    ...(x.table ? [table(x.table)] : []), ...paragraphs(x.after),
    ...x.figures.map((f, i) => el("figure", {}, drawings[i], el("figcaption", {}, f.caption))),
    el("h3", {}, "Why it works"), ...paragraphs(m.why),
    el("h3", {}, "Try it"), bullets(m.tryit),
    el("h3", {}, "Good to know"), bullets(m.notes),
    ...(m.sources ? [el("h3", {}, "To go further"), el("ul", {}, ...m.sources.map(s =>
      el("li", {}, el("a", { href: s.url, target: "_blank", rel: "noopener" }, s.text))))] : []),
    el("details", {}, el("summary", {}, common.title), ...paragraphs(common.intro)),
    el("details", {}, el("summary", {}, common.compare.title), table(common.compare)),
    el("details", {}, el("summary", {}, "A few origami words"),
      el("dl", {}, ...common.glossary.flatMap(([word, text]) => [el("dt", {}, word), el("dd", {}, text)]))));
  $("help").hidden = false; $("help").scrollTop = 0;
  document.body.classList.add("helping");
  if (focus) $("helpTitle").focus();
  for (const [i, place] of drawings.entries()) {
    const key = name + i;
    const p = pictures[key] ??= await python("picture", name, i);
    if (p.error) { delete pictures[key]; place.className = ""; place.textContent = p.error; continue; }
    // as images, so that the drawings cannot disturb one another
    place.replaceWith(el("img", { alt: x.figures[i].caption, src: "data:image/svg+xml," + encodeURIComponent(p.svg) }));
    if (name !== current) return;  // the others will be drawn if one comes back
  }
}

/** To call once. `chosen` gives the kind of origami, `failed` shows an error. */
export function prepareHelp(chosen, failed) {
  report = failed;
  const toggle = open => { helping = open; help(chosen(), open); if (!open) $("explain").focus(); };
  close = () => toggle(false);
  $("explain").onclick = () => toggle(!helping);
  $("help").onkeydown = e => { if (e.key === "Escape") close(); };
}
