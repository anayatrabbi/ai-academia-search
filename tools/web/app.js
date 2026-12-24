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

const t = (name, values = {}) => (words[name] || name).replace(/\{(\w+)\}/g, (_, k) =>
  (typeof values[k] === "number" ? values[k].toLocaleString(words._locale) : values[k] ?? ""));

let spoken = "en";
async function useLanguage(language) {
  if (language === spoken && words._locale) return;
  words = await (await fetch(`/${language === "bn" ? "bn" : "en"}.json`)).json();
  spoken = language;
  document.documentElement.lang = language === "bn" ? "bn" : "en";
}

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
  return wordButton(found, label, "term " + name);
}

function wordButton(found, label, focus) {
  return el("button", { type: "button", class: "word", "data-focus": focus, "aria-label": t("word.explain", { word: label }), onclick: () => {
    $("word-title").textContent = found.term;
    $("word").querySelector("p").textContent = found.meaning;
    $("word").querySelector("button").textContent = t("close");
    const place = placeOf(document.activeElement);
    $("word").onclose = () => { if (document.activeElement === document.body) goBack(place); };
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
  let saved = true;
  try {
    await api(path, body);
    say(t("tick.saved"));
  } catch {
    saved = false;
    say(t("error.save"));
  }
  await load();
  return saved;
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

const guideAddress = (key) => "#guide/" + encodeURIComponent(key);
const showGuide = (key, quiet) => el("a", { class: quiet ? "btn quiet" : "btn", href: guideAddress(key), "data-focus": "guide " + key },
  quiet ? t("options.open") : t("today.show"));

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
        step ? el("button", { type: "button", class: "btn quiet", "data-focus": "did", onclick: async () => {
          if (await setTick(step, true) && state.today.next) say(t("tick.next", { what: state.today.next.what }));
        } }, t("today.done_next")) : null),
      state.guides[next.key] ? showGuide(next.key) : copy(option ? option.command : "/guide", t(option && option.command === "/rank" ? "options.compare" : "options.start"))));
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

const pays = (funding) => t("funding." + (["full", "partial", "tuition_only", "none"].includes(funding) ? funding : "unknown"));

function optionRow(o) {
  const match = o.score === null ? t("options.unscored") : t("options.score", { score: o.score, verdict: o.verdict });
  const checked = o.checked ? t("options.checked", { date: nice(o.checked) }) : t("options.unconfirmed");
  return el("tr", {},
    el("td", {}, el("b", {}, o.title), el("br"), el("span", { class: "soft small" }, o.place)),
    cell(t("col.match"), match),
    cell(t("col.pays"), pays(o.funding), o.funding_note ? el("span", { class: "soft small" }, `. ${o.funding_note}`) : null),
    cell(t("col.date"), o.date ? el("b", {}, ended(o) ? nice(o.date) : dated(o.date)) : o.date_note || t("options.no_date"),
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
  return rows.length;
}

function optionsScreen() {
  if (state.first_start) return emptyScreen("first");
  if (!state.options.length) return emptyScreen("empty");
  const holder = el("div", {});
  const found = () => say(t("filter.count", { count: fillOptions(holder) }));
  const search = el("input", { type: "search", "data-focus": "filter", oninput: (ev) => { filter.text = ev.target.value; found(); } });
  search.value = filter.text;
  const select = el("select", { "data-focus": "show", onchange: (ev) => { filter.show = ev.target.value; found(); } },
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

// The Guide screen: one application from start to end.

const BUTTONS = ["preparing", "submitted", "interview", "admitted", "awarded", "accepted", "rejected", "withdrawn"];
const unconfirmed = (ok) => (ok ? null : el("span", { class: "warn" }, ` ${t("options.unconfirmed")}.`));
const section = (name, ...children) => el("details", { "data-focus": "part " + name }, el("summary", {}, t(name)), ...children);
const outside = (url, label) => (url ? el("a", { href: url, rel: "noopener noreferrer", target: "_blank" }, label) : null);
const list = (tag, values) => el(tag, {}, ...values.map((v) => el("li", {}, v)));

const SENT = ["submitted", "interview", "waitlisted", "admitted", "awarded"];
const statusOf = (key) => (state.options.find((o) => o.key === key) || {}).status || "not_started";

// Not sent, and every final date is behind: the same rule Today uses to stop offering steps.
function tooLate(key) {
  const dues = state.events.filter((e) => e.key === key && ["deadline", "saved_deadline"].includes(e.kind));
  return !SENT.includes(statusOf(key)) && dues.length > 0 && dues.every((e) => e.passed);
}

// "Done" only for what the student ticked. Sending an application does not do its steps.
function doneWord(e) {
  if (e.kind === "opens") return t("days.passed");
  const guide = state.guides[e.key];
  const ticked = e.kind === "step" ? guide && guide.steps.some((s) => s.step === e.step && s.done)
    : e.kind === "act_by" && state.early_done.some((d) => d.key === e.key && d.date === e.date);
  if (ticked || !SENT.includes(statusOf(e.key))) return t("guide.done");
  return t(e.kind === "step" ? "guide.not_ticked" : "guide.sent");
}

function chosenKey() {
  const part = location.hash.split("/")[1];
  if (!part) return null;
  try { return decodeURIComponent(part); } catch { return null; }
}

function guideList() {
  const keys = Object.keys(state.guides);
  if (!keys.length) return [el("h1", {}, t("guide.title")), card(el("p", {}, t("guide.none")), el("a", { class: "btn", href: "#options" }, t("today.see_options")))];
  return [el("h1", {}, t("guide.title")), el("p", { class: "soft" }, t("guide.pick")), ...keys.map((key) => {
    const option = state.options.find((o) => o.key === key);
    return card(el("div", { class: "row" }, el("div", {}, el("h2", { class: "tight" }, option ? option.title : state.guides[key].title),
      option ? el("p", { class: "soft small" }, `${option.place}. ${t("status." + option.status)}`) : null), showGuide(key, true)));
  })];
}

function dateLine(e) {
  const early = e.kind === "act_by";
  return el("p", {}, el("b", {}, dated(e.date)), ". ", early ? term("early date", t("options.early")) : eventText(e),
    early ? `: ${e.what}. ` : ". ", e.note, e.done ? ` ${doneWord(e)}.` : null, unconfirmed(e.confirmed));
}

// A countdown only for a step that is still to be done in time.
function stepWhen(key, step) {
  const status = statusOf(key);
  if (ended({ status })) return "";
  if (!step.done && SENT.includes(status) && !step.after_deadline) return t("guide.step_sent");
  if (!step.done && tooLate(key)) return t("guide.step_late");
  return step.date ? t("today.finish_by", { date: dated(step.date) }) : step.when;
}

function stepBlock(key, step, number, canTick) {
  const when = stepWhen(key, step);
  const took = step.takes ? ` ${t("guide.takes", { time: step.takes })}` : "";
  const box = el("input", { type: "checkbox", "data-focus": `tick ${key} ${step.step}`, disabled: !canTick,
    onchange: (ev) => setTick({ key, step: step.step }, ev.target.checked) });
  box.checked = step.done;
  const line = (name, value) => (value ? el("p", {}, el("b", {}, t(name) + " "), value) : null);
  return el("div", { class: "step" },
    el("label", { class: "tick" }, box, el("span", {}, el("b", {}, t("guide.step", { number, what: step.what })), el("br"),
      el("span", { class: "soft small" }, when + took))),
    el("details", { "data-focus": "how " + step.step }, el("summary", {}, t("guide.how")),
      step.why ? el("p", {}, step.why) : null, step.do.length ? list("ol", step.do) : null,
      line("guide.need", step.need), line("guide.cost", step.cost),
      step.link ? el("p", {}, el("b", {}, t("guide.where") + " "), outside(step.link, step.link)) : null,
      step.warning ? el("p", { class: "warn" }, `${t("guide.careful")} ${step.warning}`) : null,
      line("guide.done_when", step.done_when)));
}

async function setStatus(key, status) {
  const guide = state.guides[key];
  const left = status === "submitted" && !SENT.includes(statusOf(key)) && guide ? guide.steps.filter((s) => !s.done && !s.after_deadline) : [];
  if (left.length && !window.confirm(t("confirm.sent", { count: left.length, steps: left.map((s) => "- " + s.what).join("\n") }))) return;
  await save("/api/status", { key, status });
  $("main").querySelector('[data-focus="status now"]')?.focus(); // the pressed button is gone
}

function guideScreen() {
  if (state.first_start) return emptyScreen("first");
  const key = chosenKey(), guide = key === null ? null : state.guides[key];
  if (!guide) return guideList();
  const option = state.options.find((o) => o.key === key);
  const status = option ? option.status : "not_started";
  const dates = state.events.filter((e) => e.key === key && ["act_by", "deadline", "saved_deadline"].includes(e.kind));
  const final = dates.find((e) => e.kind === "deadline");
  const number = option && option.command.startsWith("/guide ") ? option.command.slice(6) : "";
  const fact = (label, value) => el("div", {}, el("p", { class: "soft small" }, label), el("p", {}, el("b", {}, value)));
  const over = ended({ status });
  const canTick = !over;
  const done = guide.steps.filter((s) => s.done).length;
  const match = { met: "good", fixable: "warn", unclear: "warn", not_met: "bad" };
  const out = [el("h1", {}, option ? option.title : guide.title),
    el("p", {}, `${option ? option.place + ". " : ""}${guide.verdict}`),
    guide.summary ? el("p", { class: "soft" }, guide.summary) : null];
  if (status === "cannot_apply") out.push(card(el("p", { class: "bad" }, `${t("status.cannot_apply")}: ${option.why_not || ""}`)));
  else if (over) out.push(card(el("p", { class: "warn" }, t("guide.status", { status: t("status." + status) }))));
  if (tooLate(key)) out.push(card(el("p", { class: "warn" }, t("today.missed_final"))));
  if (final && guide.deadline && final.date !== guide.deadline) {
    out.push(card(el("p", { class: "warn" }, t("guide.old", { date: nice(guide.prepared) })), copy(option ? option.command : "/guide", t("guide.rebuild"), true)));
  }
  out.push(card(el("h2", { class: "tight" }, t("guide.dates")),
    ...(dates.length ? dates.map(dateLine) : [el("p", {}, t(over ? "guide.no_dates" : "options.no_date"))]),
    el("div", { class: "row" }, fact(t("col.pays"), guide.pays || pays(option && option.funding)),
      guide.not_pays ? fact(t("guide.not_pays"), guide.not_pays) : null)));
  out.push(el("p", {}, copy(number ? "/apply " + number : "/apply", t("guide.write"))));
  out.push(el("h2", {}, t("guide.steps") + " ", el("span", { class: "soft small" }, t("guide.count", { done, total: guide.steps.length }))),
    card(...guide.steps.map((s, i) => stepBlock(key, s, i + 1, canTick))));
  out.push(el("h2", {}, t("guide.details")), card(
    section("guide.can", ...guide.eligibility.map((e) => el("p", {}, el("span", { class: match[e.status] || "warn" }, t("match." + (match[e.status] ? e.status : "unclear")) + " "),
      `${e.requirement}. ${e.you}`, e.action ? el("span", {}, el("br"), e.action) : null))),
    section("guide.papers", ...guide.documents.map((d) => el("p", {}, el("b", {}, d.name), `. ${d.how} `,
      el("span", { class: d.status === "ready" ? "good" : "soft" }, t("paper." + d.status))))),
    section("guide.money", ...guide.costs.map((c) => el("p", {}, el("b", {}, c.item), `: ${c.amount}. ${c.who_pays}`))),
    guide.watch_out.length ? section("guide.watch", list("ul", guide.watch_out)) : null,
    guide.ask_them.length ? section("guide.ask", list("ul", guide.ask_them)) : null,
    guide.glossary.length ? section("guide.words", ...guide.glossary.map((w) => el("p", {}, el("b", {}, w.term + ". "), w.meaning))) : null,
    section("guide.sources", el("ul", {}, ...guide.facts.map((f) => el("li", {}, el("b", {}, f.label + ": "), f.value + " ",
        f.status === "verified" ? el("span", { class: "good" }, f.checked ? t("options.checked", { date: nice(f.checked) }) : t("options.unconfirmed"))
          : el("span", { class: "warn" }, t("fact." + f.status)), " ", outside(f.url, t("guide.see"))))),
      el("h3", {}, t("guide.pages")), el("ul", {}, ...guide.sources.map((s) => el("li", {}, s.url ? outside(s.url, s.title) : s.title, " ",
        el("span", { class: s.checked ? "soft small" : "warn small" }, s.checked ? t("options.checked", { date: nice(s.checked) }) : t("guide.not_opened")))))))) ;
  if (status !== "cannot_apply" || (option && option.command)) {
    out.push(el("h2", {}, t("guide.news")), el("p", { tabindex: "-1", "data-focus": "status now" }, t("guide.status", { status: t("status." + status) })),
      el("div", { class: "buttons" }, ...BUTTONS.filter((s) => s !== status && (status !== "cannot_apply" || s === "withdrawn")).map((s) =>
        el("button", { type: "button", class: "btn quiet", "data-focus": "status " + s, onclick: () => setStatus(key, s) }, t("do." + s)))),
      el("p", {}, t("guide.other") + " ", copy("/outcome", t("today.quiet_copy"), true)));
  }
  if (guide.has_page) out.push(el("p", {}, el("button", { type: "button", class: "btn quiet", "data-focus": "page", onclick: async () => {
    try { await api("/api/open", { key }); } catch { say(t("error.guide")); }
  } }, t("guide.print"))));
  out.push(el("p", { class: "soft small" }, t("guide.promise", { date: guide.prepared ? nice(guide.prepared) : "" })));
  return out;
}

// The Timeline screen: a drawing, and the same dates as a list.

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

// Shapes, not only colours: diamond = early date, ringed circle = final, cross = passed, hollow tick = done.
function shape(kind) {
  if (kind === "final") return [svg("circle", { r: 9, class: "final" }), svg("circle", { r: 3, class: "dot" })];
  if (kind === "early") return [svg("path", { d: "M0 -9L9 0L0 9L-9 0Z", class: "early" })];
  if (kind === "done") return [svg("circle", { r: 7, class: "hollow" }), svg("path", { d: "M-4 0L-1 3L4 -3", class: "mark" })];
  if (kind === "passed") return [svg("path", { d: "M-6 -6L6 6M6 -6L-6 6", class: "cross" })];
  return [svg("circle", { r: 7, class: "todo" })];
}

const pinKind = (e) => (e.done ? "done" : e.passed ? "passed" : e.kind === "deadline" ? "final" : e.kind === "act_by" ? "early" : "todo");
const RANK = { deadline: 4, act_by: 3, saved_deadline: 2, step: 1, opens: 0 };

function track(events, at) {
  const days = new Map();
  events.forEach((e) => days.set(e.date, [...(days.get(e.date) || []), e]));
  const open = events.filter((e) => !e.passed);
  return svg("svg", { class: "track", "aria-hidden": "true", focusable: "false" },
    svg("line", { x1: "0", x2: "100%", y1: "50%", y2: "50%", class: "axis" }),
    ...(open.length ? [svg("rect", { x: at(state.date) + "%", width: at(open[open.length - 1].date) - at(state.date) + "%", y: "38%", height: "24%", rx: 4, class: "bar" })] : []),
    ...[...days].map(([date, same]) => {
      // One mark for a day: something still to do is shown before something done, then the more important kind.
      const top = [...same].sort((a, b) => a.done - b.done || RANK[b.kind] - RANK[a.kind])[0];
      return svg("svg", { x: at(date) + "%", y: "50%", overflow: "visible" }, ...shape(pinKind(top)),
        ...(same.length > 1 ? [svg("text", { y: -11, "text-anchor": "middle", class: "many" }, String(same.length))] : []));
    }));
}

function scale(first, last, at) {
  const months = [], day = new Date(first + "T00:00:00Z");
  day.setUTCDate(1);
  day.setUTCMonth(day.getUTCMonth() + 1);
  const end = Date.parse(last); // compared as numbers: a year after 9999 is written differently
  while (day.getTime() <= end && months.length < 1200) {
    months.push(day.toISOString().slice(0, 10));
    day.setUTCMonth(day.getUTCMonth() + 1);
  }
  const every = Math.max(1, Math.ceil(months.length / 6));
  const shown = months.filter((m, i) => i % every === 0 && at(m) < 92);
  // The year is written on the first label and wherever it changes.
  const label = (iso, i) => new Date(iso + "T00:00:00Z").toLocaleDateString(words._locale,
    { timeZone: "UTC", month: "short", year: !i || shown[i - 1].slice(0, 4) !== iso.slice(0, 4) ? "numeric" : undefined });
  return svg("svg", { class: "scale", "aria-hidden": "true", focusable: "false" },
    ...shown.map((m, i) => svg("text", { x: at(m) + "%", y: 14 }, label(m, i))));
}

function laneNote(events) {
  const early = events.find((e) => e.kind === "act_by"), final = events.find((e) => e.kind === "deadline");
  const after = (e) => (e.done ? ` (${doneWord(e)})` : e.passed ? ` (${t("days.passed")})` : "") + (e.confirmed ? "" : `. ${t("options.unconfirmed")}`);
  const parts = [];
  if (early) parts.push(`${t("options.early")}: ${nice(early.date)}${after(early)}`);
  if (final) parts.push(`${t("timeline.final")}: ${nice(final.date)}${after(final)}`);
  return parts.length ? parts.join(". ") : t("timeline.no_final");
}

async function saveCalendar() {
  try {
    const response = await fetch("/api/calendar", { headers: { "X-Token": token } });
    if (!response.ok) throw new Error(response.status);
    const address = URL.createObjectURL(await response.blob());
    const a = el("a", { href: address, download: "plan.ics" });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(address), 10000);
    say(t("timeline.saved"));
  } catch {
    say(t("timeline.not_saved"));
  }
}

function timelineScreen() {
  if (state.first_start) return emptyScreen("first");
  if (!state.options.length && !state.events.length) return emptyScreen("empty");
  const events = state.events;
  const out = [el("h1", {}, t("timeline.title")), el("p", { class: "soft" }, t("timeline.intro"))];
  const lanes = new Map();
  events.forEach((e) => lanes.set(e.key, [...(lanes.get(e.key) || []), e]));
  const open = state.options.filter((o) => !ended(o) && !lanes.has(o.key));
  if (events.length) {
    const first = [state.date, events[0].date].sort()[0], last = [state.date, events[events.length - 1].date].sort()[1];
    const span = Math.max(1, Date.parse(last) - Date.parse(first));
    const at = (iso) => Math.round((2 + 96 * (Date.parse(iso) - Date.parse(first)) / span) * 10) / 10; // room for the marks at both ends
    const byFinal = (list) => (list.find((e) => e.kind === "deadline") || list[list.length - 1]).date;
    out.push(card(el("div", { class: "lane head" }, el("span", { class: "soft small" }, `${nice(first)} - ${nice(last)}`), scale(first, last, at)),
      ...[...lanes].sort((a, b) => byFinal(a[1]).localeCompare(byFinal(b[1]))).map(([key, mine]) => el("div", { class: "lane" },
        el("div", {}, state.guides[key] ? el("a", { href: guideAddress(key) }, el("b", {}, mine[0].title)) : el("b", {}, mine[0].title), el("br"),
          el("span", { class: "soft small" }, laneNote(mine))), track(mine, at))),
      el("div", { class: "key" }, ...["todo", "done", "early", "final", "passed"].map((kind) => el("span", {},
        svg("svg", { width: 20, height: 20, viewBox: "-10 -10 20 20", "aria-hidden": "true" }, ...shape(kind)), t("key." + kind)))),
      el("p", { class: "soft small" }, t("timeline.number"))));
  }
  if (open.length) out.push(card(el("p", {}, el("b", {}, t("options.no_date"))), ...open.map((o) => el("p", {}, `${o.title}. ${o.date_note || ""}`))));
  if (events.length) {
    out.push(el("h2", {}, t("timeline.list")), el("table", {},
      el("thead", {}, el("tr", {}, ...["when", "what", "for"].map((c) => el("th", { scope: "col" }, t("col." + c))))),
      el("tbody", {}, ...events.map((e) => el("tr", {},
        el("td", {}, el("b", {}, nice(e.date)), el("br"), el("span", { class: "soft small" },
          e.done ? doneWord(e) : tooLate(e.key) && !e.passed ? t("guide.late") : daysLeft(e.days_left))),
        cell(t("col.what"), eventText(e), e.kind === "act_by" ? el("span", {}, " ", term("early date", t("options.early"))) : null,
          e.note ? el("span", { class: "small" }, `. ${e.note}`) : null, unconfirmed(e.confirmed)),
        cell(t("col.for"), e.title))))),
      el("p", {}, el("button", { type: "button", class: "btn", "data-focus": "calendar", onclick: saveCalendar }, t("timeline.calendar"))));
  }
  if (state.today.problems.length) out.push(card(el("p", { class: "warn" }, t("problems"))));
  return out;
}

// Papers and people

// Nothing is saved until the button is pressed: arrow keys change a list while it is only being read.
const picker = (label, value, choices, change, focus) => {
  const button = el("button", { type: "button", class: "btn quiet", "data-focus": "save " + focus, disabled: true,
    "aria-label": `${t("save")}: ${label}`, onclick: () => { delete draft.picks[focus]; change(select.value); } }, t("save"));
  const select = el("select", { "data-focus": focus, "aria-label": label, onchange: () => { draft.picks[focus] = select.value; button.disabled = select.value === value; } },
    ...choices.map(([v, text]) => el("option", { value: v }, text)));
  select.value = choices.some(([v]) => v === draft.picks[focus]) ? draft.picks[focus] : value;
  button.disabled = select.value === value;
  return el("span", { class: "pick" }, select, button);
};

function papersScreen() {
  if (state.first_start) return emptyScreen("first");
  const rows = state.papers.map((p) => el("tr", {},
    el("td", {}, el("b", {}, p.name), ...[...new Set(p.needed_by.map((n) => n.how).filter(Boolean))].map((how, i, all) =>
      el("span", { class: "soft small" }, el("br"), all.length > 1 ? `${p.needed_by.filter((n) => n.how === how).map((n) => n.title).join(", ")}: ${how}` : how))),
    cell(t("col.needed"), p.needed_by.map((n) => n.title + (n.optional ? ` (${t("paper.optional")})` : "")).join(", ") || t("papers.nobody")),
    cell(t("col.status"), picker(`${t("col.status")}: ${p.name}`, p.status, ["todo", "ready"].map((s) => [s, t("paper." + s)]),
      (status) => save("/api/paper", { id: p.id, status }), "paper " + p.id))));
  const applications = state.options.filter((o) => !ended(o) && !tooLate(o.key) && (o.status !== "not_started" || state.guides[o.key]));
  const statuses = ["to_ask", "asked", "agreed", "sent", "declined"].map((s) => [s, t("referee." + s)]);
  const person = (r) => {
    const free = applications.filter((o) => !r.applications.some((a) => a.key === o.key));
    const over = (key) => ended({ status: statusOf(key) }) || tooLate(key);
    return card(el("h3", {}, r.name), r.role ? el("p", { class: "soft small" }, r.role) : null,
      ...r.applications.map((a) => el("div", { class: "entry" },
        el("p", {}, el("b", {}, a.title), a.since ? el("span", { class: "soft small" }, `. ${t("papers.since", { date: nice(a.since) })}`) : null),
        picker(`${r.name}, ${a.title}`, a.status, statuses, (status) => save("/api/referee", { id: r.id, key: a.key, status }), `referee ${r.id} ${a.key}`),
        over(a.key) ? el("p", { class: "soft small" }, t("papers.finished"))
          : ["to_ask", "asked", "agreed"].includes(a.status)
          ? el("p", {}, copy(a.command, t(a.status === "to_ask" ? "papers.ask" : "papers.remind"), true)) : null)),
      free.length ? el("label", { class: "field" }, t("papers.link"), picker(`${t("papers.link")}: ${r.name}`, "", [["", t("papers.choose")], ...free.map((o) => [o.key, o.title])],
        (key) => save("/api/referee", { id: r.id, key, status: "to_ask" }), "link " + r.id)) : null);
  };
  const name = el("input", { type: "text", maxlength: 120, "aria-required": "true", "data-focus": "new name" });
  const role = el("input", { type: "text", maxlength: 120, "data-focus": "new role" });
  name.value = draft.name;
  role.value = draft.role;
  name.addEventListener("input", () => { draft.name = name.value; });
  role.addEventListener("input", () => { draft.role = role.value; });
  const form = el("form", { class: "filters", onsubmit: async (ev) => {
    ev.preventDefault();
    if (!draft.name.trim()) { say(t("papers.need_name")); name.focus(); return; }
    const plain = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
    if (state.referees.some((r) => plain(r.name) === plain(draft.name))) { say(t("papers.exists")); return; }
    const body = { name: draft.name, role: draft.role };
    draft.name = draft.role = "";
    if (!await save("/api/referee", body)) {
      Object.assign(draft, body); // keep what was typed
      render();
    }
  } }, el("label", {}, t("papers.name"), name), el("label", {}, t("papers.role"), role),
    el("button", { type: "submit", class: "btn", "data-focus": "add referee" }, t("papers.add")));
  return [el("h1", {}, t("papers.title")), el("p", { class: "soft" }, t("papers.intro")),
    rows.length ? el("table", {}, el("thead", {}, el("tr", {}, ...["paper", "needed", "status"].map((c) => el("th", { scope: "col" }, t("col." + c))))),
      el("tbody", {}, ...rows)) : card(el("p", {}, t("papers.none")), el("a", { class: "btn quiet", href: "#options" }, t("today.see_options"))),
    el("h2", {}, t("papers.referees")), ...state.referees.map(person),
    card(el("p", {}, t(state.referees.length ? "papers.more" : "papers.no_referee")), form)];
}

const draft = { name: "", role: "", find: "", picks: {} }; // what is being typed survives a reload of the data

// What can I do?

function helpScreen() {
  const holder = el("div", {});
  const fill = () => {
    const wanted = draft.find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const hit = (...texts) => wanted.every((w) => texts.join(" ").toLowerCase().includes(w));
    const aboutIt = (c) => words["about." + c.name] || c.about; // command files are English
    const commands = state.commands.filter((c) => hit("/" + c.name, c.about, aboutIt(c), words["find." + c.name] || ""));
    const found = state.words.filter((w) => hit(w.term, w.meaning));
    holder.replaceChildren(
      ...commands.map((c) => card(el("div", { class: "row" }, el("div", {}, el("p", {}, el("b", {}, aboutIt(c) || "/" + c.name))),
        copy("/" + c.name, t("help.copy", { command: "/" + c.name }), true)))),
      ...(found.length ? [el("h2", {}, t("guide.words")), card(...found.map((w) => el("p", {}, el("b", {}, w.term + ". "), w.meaning)))] : []),
      ...(commands.length || found.length ? [] : [el("p", {}, t("help.none"))]));
    return commands.length + found.length;
  };
  const search = el("input", { type: "search", "data-focus": "find", oninput: (ev) => { draft.find = ev.target.value; say(t("filter.count", { count: fill() })); } });
  search.value = draft.find;
  fill();
  return [el("h1", {}, t("menu.help")), el("p", { class: "soft" }, t("help.intro")),
    el("div", { class: "filters" }, el("label", {}, t("help.search"), search)), holder];
}

// About me

const FIX = { degree: "goal", subjects: "goal", countries: "countries", start: "goal", citizenship: "person", education: "education",
  grade: "education", lowest_grade: "education", tests: "tests", funding: "money", referees: "referees" };

function meScreen() {
  const about = state.about;
  if (!about) return emptyScreen("first");
  if (about.unreadable) return [el("h1", {}, t("menu.me")), card(el("p", { class: "warn" }, t("me.unreadable")), copy("/setup", t("first.button")))];
  const part = (name, content, command) => [el("h2", {}, t(name)),
    card(...(content.length ? content : [el("p", { class: "soft" }, t("me.nothing"))]), el("p", {}, copy(command, t("me.change", { command }), true)))];
  const pairs = (list) => list.map(([label, value]) => el("p", {}, el("b", {}, label + ". "), value));
  return [el("h1", {}, t("menu.me")), el("p", { class: "soft" }, t("me.intro")),
    el("h2", {}, t("me.missing")),
    card(...(about.missing.length ? about.missing.map((m) => el("p", {}, el("span", { class: "warn" }, t("missing." + m) + " "),
      copy("/setup " + FIX[m], t("me.add", { command: "/setup " + FIX[m] }), true))) : [el("p", {}, t("me.complete"))])),
    ...part("me.goal", pairs(about.goal), "/setup goal"),
    ...part("me.you", pairs(about.person), "/setup person"),
    ...part("me.studies", about.studies.flatMap((s) => [el("h3", {}, s.title), ...pairs(s.lines)]), "/setup education"),
    ...part("me.tests", about.tests.map(([name, score, taken, until]) => el("p", {}, el("b", {}, name + ". "),
      [score, taken && t("me.taken", { date: taken }), until && t("me.until", { date: until })].filter(Boolean).join(", "))), "/setup tests"),
    ...part("me.money", pairs(about.money), "/setup money"),
    el("p", { class: "soft small" }, t("me.private"))];
}

// A term anywhere opens its explanation: the first time it appears in each part of a screen.
function explain(main) {
  if (current() === "help") return; // every meaning is written out there
  const guide = current() === "guide" && state.guides[chosenKey()];
  const meanings = new Map([...state.words, ...(guide ? guide.glossary : [])].filter((w) => w.term).map((w) => [w.term.toLowerCase(), w]));
  if (!meanings.size) return;
  const escaped = [...meanings.keys()].sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join("|")})(s?)(?![\\p{L}\\p{N}])`, "iu");
  const walker = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  const used = new Map();
  const count = new Map(); // a lasting name for each marked word
  for (let node of texts) {
    // Not inside something that already does a thing when pressed, and not in a heading or a drawing.
    if (node.parentElement.closest("a, b, button, label, summary, select, option, h1, h2, h3, th, svg")) continue;
    const block = node.parentElement.closest(".card, tr, details") || main;
    if (!used.has(block)) used.set(block, new Set());
    while (node) {
      const found = pattern.exec(node.data);
      if (!found) break;
      const word = meanings.get(found[1].toLowerCase()), after = node.splitText(found.index + found[0].length);
      if (!used.get(block).has(word)) {
        used.get(block).add(word);
        const hit = node.splitText(found.index);
        count.set(word.term, (count.get(word.term) || 0) + 1);
        hit.replaceWith(wordButton(word, hit.data, `word ${word.term} ${count.get(word.term)}`));
      }
      node = after;
    }
  }
}

const SCREENS = { today: todayScreen, options: optionsScreen, guide: guideScreen, timeline: timelineScreen, papers: papersScreen,
  help: helpScreen, me: meScreen };
const current = () => {
  const name = location.hash.slice(1).split("/")[0];
  return SCREENS[name] ? name : "today";
};

// The same control after the screen is drawn again, so the keyboard does not lose its place.
const controls = () => [...document.querySelectorAll("#menu a, #main a, #main button, #main summary, #main input, #main select")];
const nameOf = (n) => n.dataset.focus || (n.tagName === "SUMMARY" ? "summary " + n.parentElement.dataset.focus
  : `${n.tagName} ${n.getAttribute("href") || ""} ${n.textContent}`);
function placeOf(n) {
  if (!n || !controls().includes(n)) return null;
  const name = nameOf(n);
  return { name, nth: controls().filter((c) => nameOf(c) === name).indexOf(n), at: controls().indexOf(n) };
}
function goBack(place) {
  if (!place) return;
  const all = controls();
  let target = all.filter((c) => nameOf(c) === place.name)[place.nth];
  if (target && target.disabled) target = target.previousElementSibling; // a Save button: back to its list
  (target || all[Math.min(place.at, all.length - 1)] || $("main")).focus();
}

function render() {
  const name = current(), main = $("main");
  const focused = placeOf(document.activeElement);
  const opened = new Set([...main.querySelectorAll("details[open]")].map((n) => n.dataset.focus));
  $("menu").replaceChildren(el("strong", {}, "AI Academic Search"), ...Object.keys(SCREENS).map((s) =>
    el("a", { href: "#" + s, "aria-current": s === name ? "page" : null }, t("menu." + s))));
  document.title = `${t("menu." + name)} - AI Academic Search`;
  main.replaceChildren(...(state.damaged ? damagedScreen() : SCREENS[name]()).filter(Boolean));
  if (!state.damaged) explain(main);
  main.querySelectorAll("details").forEach((n) => { n.open = opened.has(n.dataset.focus); });
  goBack(focused);
}

function offline() {
  state = null;
  if ($("main").querySelector("[role=alert]")) return; // said already
  $("main").replaceChildren(el("h1", {}, t("error.title")), el("p", { class: "warn", role: "alert" }, t("error.closed")));
  $("main").focus();
}

async function load() {
  try {
    state = await api("/api/state");
    await useLanguage(state.language);
    render();
  } catch {
    offline();
  }
}

async function watch() {
  try {
    const found = await api("/api/version");
    if (!state || found.version !== state.version) await load();
  } catch {
    offline();
  }
  timer = setTimeout(watch, 3000);
}

addEventListener("hashchange", () => {
  if (location.hash.startsWith("#key=")) { location.reload(); return; }
  if (!state) return;
  render();
  $("main").querySelectorAll("details").forEach((n) => { n.open = false; });
  $("main").focus({ preventScroll: true });
  scrollTo(0, 0);
});

(async () => {
  await useLanguage("en"); // until the saved data says otherwise
  if (code) await start().catch(() => {});
  await load();
  timer = setTimeout(watch, 3000);
})();
