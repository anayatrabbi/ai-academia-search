"use strict";
// Every piece of text goes in with textContent, so nothing from a web page can run as code.
const $ = (id) => document.getElementById(id);
let words = {}, state = null, timer = 0;
const filter = { text: "", show: "all" };

// A code arrives after the # once. It is traded for the secret, which stays only in this tab.
let token = sessionStorage.getItem("key") || "";
const code = location.hash.startsWith("#key=") ? location.hash.slice(5) : "";
if (code) history.replaceState(null, "", "#today");

async function start() {
  const response = await fetch("/api/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
  if (!response.ok) return; // used already: this tab may still hold the secret
  token = (await response.json()).token;
  sessionStorage.setItem("key", token);
}

const t = (name, values = {}) => (words[name] || name).replace(/\{(\w+)\}/g, (_, k) => values[k] ?? "");

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attrs)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value !== null && value !== false) node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c !== null && c !== false && c !== undefined));
  return node;
}

const nice = (iso, year = true) => new Date(iso + "T00:00:00Z").toLocaleDateString(words._locale,
  { timeZone: "UTC", day: "numeric", month: "long", year: year ? "numeric" : undefined });
const daysUntil = (iso) => Math.round((Date.parse(iso) - Date.parse(state.date)) / 864e5);
function daysLeft(days) {
  if (days < 0) return t("days.passed");
  if (days === 0) return t("days.today");
  return days === 1 ? t("days.one") : t("days.left", { days });
}
const dated = (iso) => `${nice(iso)}, ${daysLeft(daysUntil(iso))}`;
const eventText = (e) => (["deadline", "saved_deadline", "opens"].includes(e.kind) ? t("kind." + e.kind) : e.what);

let saidTimer = 0;
function say(text) {
  $("said").textContent = text;
  clearTimeout(saidTimer);
  saidTimer = setTimeout(() => { $("said").textContent = ""; }, 5000);
}

function copy(command, label, quiet) {
  return el("button", { type: "button", class: quiet ? "btn quiet" : "btn", "data-focus": "copy " + command, onclick: () => {
    const written = navigator.clipboard ? navigator.clipboard.writeText(command) : Promise.reject();
    written.then(() => say(t("copy.done", { command })), () => say(t("copy.manual", { command })));
  } }, label);
}

function term(name, label) {
  const found = state.words.find((w) => w.term === name);
  if (!found) return label;
  return el("button", { type: "button", class: "word", onclick: () => {
    $("word-title").textContent = found.term;
    $("word").querySelector("p").textContent = found.meaning;
    $("word").querySelector("button").textContent = t("close");
    $("word").showModal();
  } }, label);
}

async function api(path, body) {
  const response = await fetch(path, body ? { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" },
    body: JSON.stringify(body) } : { headers: { "X-Token": token } });
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

async function save(path, body) {
  try {
    await api(path, body);
    say(t("tick.saved"));
  } catch {
    say(t("error.save"));
  }
  await load();
}

const setTick = (step, done) => save("/api/tick", { key: step.key, step: step.step, done });
const setEarly = (e, done) => save("/api/early", { key: e.key, date: e.date, done });

function earlyRow(e, done) {
  const box = el("input", { type: "checkbox", "data-focus": `early ${e.key}`, onchange: (ev) => setEarly(e, ev.target.checked) });
  box.checked = done;
  return el("label", { class: "tick" }, box, el("span", {}, el("b", {}, e.what || t("options.early")), el("br"),
    el("span", { class: "soft small" }, `${e.title}. ${nice(e.date)}`)));
}

function tickRow(step) {
  const box = el("input", { type: "checkbox", "data-focus": `tick ${step.key} ${step.step}`, onchange: (ev) => setTick(step, ev.target.checked) });
  box.checked = step.done;
  const when = step.date ? t("today.finish_by", { date: dated(step.date) }) : step.when || "";
  return el("label", { class: "tick" }, box, el("span", {}, el("b", {}, step.what), el("br"),
    el("span", { class: "soft small" }, `${step.title}. ${when}`)));
}

function showGuide(key, quiet) {
  return el("button", { type: "button", class: quiet ? "btn quiet" : "btn", "data-focus": "guide " + key, onclick: async () => {
    try { await api("/api/open", { key }); } catch { say(t("error.guide")); }
  } }, quiet ? t("options.open") : t("today.show"));
}

const card = (...children) => el("div", { class: "card" }, ...children);
const emptyScreen = (name) => [el("h1", {}, t(name + ".title")), card(el("p", {}, t(name + ".text")),
  copy(name === "first" ? "/setup" : "/search", t(name + ".button")))];

function nextCard() {
  const now = state.today, next = now.next;
  if (next) {
    const option = state.options.find((o) => o.key === next.key);
    const step = now.steps.find((s) => s.key === next.key && s.step === next.step);
    return el("div", { class: "card next" }, el("div", { class: "row" },
      el("div", {}, el("p", { class: "soft small" }, t("today.next")), el("h2", {}, next.what),
        el("p", {}, `${next.title}. ${next.date ? t("today.finish_by", { date: dated(next.date) }) : next.when || ""}`),
        step ? el("button", { type: "button", class: "btn quiet", "data-focus": "did", onclick: () => setTick(step, true) }, t("today.done_next")) : null),
      option && option.has_guide ? showGuide(next.key) : copy(option ? option.command : "/guide", t(option && option.command === "/rank" ? "options.compare" : "options.start"))));
  }
  const coming = now.next_date;
  const pick = state.options.some((o) => o.status === "not_started") && !state.options.some((o) => o.status === "preparing");
  return el("div", { class: "card next" },
    el("p", {}, coming ? t(state.today.missed.length ? "today.coming" : "today.up_to_date", { date: dated(coming.date), what: `${eventText(coming)} (${coming.title})` }) : t("today.nothing")),
    pick ? el("p", {}, t("today.start_option")) : null,
    el("a", { class: "btn", href: "#options" }, t("today.see_options")));
}

function soonRow(e) {
  const option = state.options.find((o) => o.key === e.key);
  const note = e.kind === "deadline" && option && !option.early && option.date === e.date ? option.date_note : null;
  return el("p", {}, el("b", {}, nice(e.date)), `, ${daysLeft(e.days_left)}. ${e.title}: ${eventText(e)}. `,
    e.kind === "act_by" ? term("early date", t("options.early")) : note,
    e.kind === "act_by" ? el("button", { type: "button", class: "btn quiet", "data-focus": `early ${e.key}`, onclick: () => setEarly(e, true) },
      t("today.done_next")) : null,
    e.confirmed ? null : el("span", { class: "warn" }, ` ${t("options.unconfirmed")}.`));
}

// One warning for an option whose final date passed, not one for every step it had.
function missedRows() {
  const missed = state.today.missed;
  const lost = new Set(missed.filter((m) => m.kind === "deadline").map((m) => m.key));
  const rows = missed.filter((m) => !lost.has(m.key) || m.kind === "deadline").map((m) => el("div", {},
    el("p", { class: "warn" }, t("today.missed_item", { date: nice(m.date), what: eventText(m), title: m.title })),
    el("p", {}, t(lost.has(m.key) ? "today.missed_final" : "today.missed_still")),
    lost.has(m.key) ? el("p", {}, t("today.missed_sent") + " ", copy("/outcome", t("today.quiet_copy"), true)) : null,
    m.step && !lost.has(m.key) ? tickRow(state.today.steps.find((s) => s.key === m.key && s.step === m.step)) : null,
    m.kind === "act_by" && !lost.has(m.key) ? earlyRow(m, false) : null));
  const option = lost.size && state.options.find((o) => o.key === state.next_option);
  if (option) rows.push(el("p", {}, t("today.next_option", { title: option.title })));
  return rows;
}

function todayScreen() {
  if (state.first_start) return emptyScreen("first");
  if (!state.options.length) return emptyScreen("empty");
  const now = state.today, out = [el("h1", {}, t("today.title", { date: nice(state.date, false) }))];
  if (state.goal) {
    const g = state.goal;
    const goal = [g.degree, g.subjects, g.start ? t("today.goal_start", { start: g.start }) : ""].filter(Boolean).join(", ");
    out.push(el("p", { class: "soft" }, t("today.goal", { goal })));
  }
  if (state.rejected) {
    const option = state.options.find((o) => o.key === state.next_option);
    out.push(card(el("p", {}, t("today.rejected", { title: state.rejected })),
      option ? el("p", {}, t("today.next_option", { title: option.title })) : null));
  }
  if (now.missed.length) out.push(el("h2", {}, t("today.missed")), card(...missedRows()));
  out.push(nextCard());
  const late = new Set(now.missed.map((m) => `${m.key} ${m.step}`));
  const week = now.steps.filter((s) => s.date && !late.has(`${s.key} ${s.step}`) && daysUntil(s.date) >= 0 && daysUntil(s.date) <= 7);
  if (week.length) out.push(el("h2", {}, t("today.week")), card(...week.map(tickRow)));
  if (now.soon.length) out.push(el("h2", {}, t("today.soon")), card(...now.soon.map(soonRow)));
  if (now.quiet.length) out.push(el("h2", {}, t("today.quiet")), card(...now.quiet.map((q) => el("p", {},
    t("today.quiet_" + q.kind, { who: q.who, days: q.days }) + " ", copy("/outcome", t("today.quiet_copy"), true)))));
  const done = now.steps.filter((s) => s.done && !week.includes(s));
  const early = state.early_done;
  if (done.length || early.length) out.push(el("details", { "data-focus": "finished" },
    el("summary", {}, t("today.done", { count: done.length + early.length })), ...done.map(tickRow), ...early.map((e) => earlyRow(e, true))));
  if (now.problems.length) out.push(card(el("p", { class: "warn" }, t("problems"))));
  return out;
}

const link = (url) => (url ? el("a", { href: url, rel: "noopener noreferrer", target: "_blank" }, t("options.page")) : null);
const cell = (label, ...children) => el("td", { "data-label": label }, ...children);
const ended = (o) => ["closed", "cannot_apply", "rejected", "accepted", "declined", "withdrawn", "no_response"].includes(o.status);

function optionRow(o) {
  const match = o.score === null ? t("options.unscored") : t("options.score", { score: o.score, verdict: o.verdict });
  const checked = o.checked ? t("options.checked", { date: nice(o.checked) }) : t("options.unconfirmed");
  return el("tr", {},
    el("td", {}, el("b", {}, o.title), el("br"), el("span", { class: "soft small" }, o.place)),
    cell(t("col.match"), match),
    cell(t("col.pays"), t("funding." + o.funding), o.funding_note ? el("span", { class: "soft small" }, `. ${o.funding_note}`) : null),
    cell(t("col.date"), o.date ? el("b", {}, dated(o.date)) : o.date_note || t("options.no_date"),
      o.early ? el("span", {}, " ", term("early date", t("options.early")), `: ${o.date_note || ""}`)
        : o.date && o.date_note ? el("span", { class: "small" }, ` ${o.date_note}`) : null,
      el("br"), el("span", { class: "soft small" }, checked + ". "), link(o.url)),
    cell(t("col.status"), t("status." + o.status), o.why_not ? el("span", { class: "soft small" }, `: ${o.why_not}`) : null, el("br"),
      o.has_guide ? showGuide(o.key, true) : o.status === "not_started" ? copy(o.command, t(o.command === "/rank" ? "options.compare" : "options.start"), true) : null));
}

function fillOptions(holder) {
  const wanted = filter.text.trim().toLowerCase();
  const rows = state.options.filter((o) => `${o.title} ${o.place}`.toLowerCase().includes(wanted) && (filter.show === "all"
    || (filter.show === "ended" && ended(o)) || (filter.show === "not_started" && ["not_started", "unreachable"].includes(o.status))
    || (filter.show === "started" && !ended(o) && !["not_started", "unreachable"].includes(o.status))));
  holder.replaceChildren(rows.length ? el("table", {},
    el("thead", {}, el("tr", {}, ...["option", "match", "pays", "date", "status"].map((c) => el("th", { scope: "col" }, t("col." + c))))),
    el("tbody", {}, ...rows.map(optionRow))) : el("p", {}, t("options.none")));
}

function optionsScreen() {
  if (state.first_start) return emptyScreen("first");
  if (!state.options.length) return emptyScreen("empty");
  const holder = el("div", {});
  const search = el("input", { type: "search", "data-focus": "filter", oninput: (ev) => { filter.text = ev.target.value; fillOptions(holder); } });
  search.value = filter.text;
  const select = el("select", { "data-focus": "show", onchange: (ev) => { filter.show = ev.target.value; fillOptions(holder); } },
    ...["all", "not_started", "started", "ended"].map((v) => el("option", { value: v }, t("options." + v))));
  select.value = filter.show;
  fillOptions(holder);
  const failed = state.options.filter((o) => o.status === "unreachable");
  return [el("h1", {}, t("options.title")), el("p", { class: "soft" }, t("options.intro") + " ", term("match", t("options.match"))),
    el("div", { class: "filters" }, el("label", {}, t("options.filter"), search), el("label", {}, t("options.show"), select)), holder,
    failed.length ? el("h2", {}, t("options.failed")) : null,
    failed.length ? card(el("p", {}, t("options.failed_text")), ...failed.map((o) => el("p", {}, el("b", {}, o.title + " "), link(o.url))),
      copy("/rank", t("options.retry"), true)) : null,
    el("h2", {}, t("options.more")), copy("/search", t("options.search"))];
}

function damagedScreen() {
  const file = state.damaged ? `The file data/${state.damaged}` : "A file in my data folder";
  const request = `${file} is damaged. Copy it first, then repair it with me. Do not delete anything.`;
  return [el("h1", {}, t("damaged.title")), card(el("p", {}, t("damaged.safe")), el("p", {}, t(state.damaged ? "damaged.back" : "damaged.back_unknown", { file: state.damaged })),
    copy(request, t("damaged.copy")))];
}

const SCREENS = { today: todayScreen, options: optionsScreen };
const current = () => (SCREENS[location.hash.slice(1)] ? location.hash.slice(1) : "today");

function render() {
  const name = current(), main = $("main");
  const focused = document.activeElement && document.activeElement.dataset.focus;
  const open = main.querySelector("details")?.open;
  $("menu").replaceChildren(el("strong", {}, "AI Academic Search"), ...Object.keys(SCREENS).map((s) =>
    el("a", { href: "#" + s, "aria-current": s === name ? "page" : null }, t("menu." + s))));
  document.title = `${t("menu." + name)} - AI Academic Search`;
  main.replaceChildren(...(state.damaged ? damagedScreen() : SCREENS[name]()).filter(Boolean));
  if (open && main.querySelector("details")) main.querySelector("details").open = true;
  if (focused) [...main.querySelectorAll("[data-focus]")].find((n) => n.dataset.focus === focused)?.focus();
}

async function load() {
  try {
    state = await api("/api/state");
    render();
  } catch {
    state = null;
    $("main").replaceChildren(el("p", { class: "warn" }, t("error.closed")));
  }
}

async function watch() {
  try {
    const found = await api("/api/version");
    if (!state || found.version !== state.version) await load();
  } catch {
    state = null;
    $("main").replaceChildren(el("p", { class: "warn" }, t("error.closed")));
  }
  timer = setTimeout(watch, 3000);
}

addEventListener("hashchange", () => {
  if (location.hash.startsWith("#key=")) { location.reload(); return; }
  if (!state) return;
  render();
  $("main").focus({ preventScroll: true });
  scrollTo(0, 0);
});

(async () => {
  words = await (await fetch("/en.json")).json();
  if (code) await start().catch(() => {});
  await load();
  timer = setTimeout(watch, 3000);
})();
