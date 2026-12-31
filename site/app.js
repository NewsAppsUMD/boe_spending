// Connects the page to the data. The address bar holds the current search, so
// searches can be linked to and the back button works.

import { VIEWS, format, prepare, readState, search, toCsv, writeState } from "./data.js";

const PAGE = 50;
const $ = (id) => document.getElementById(id);
const form = $("search");
let data;
let state = readState(location.search);
let results;
let shown = PAGE;

function element(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function viewLink(changes, label) {
  const target = { ...state, ...changes };
  return element("a", { className: "view", href: writeState(target) || location.pathname }, label);
}

function fillForm() {
  for (const name of ["q", "district", "year", "view"]) form.elements[name].value = state[name];
  form.elements.all.checked = state.all;
}

function headerCell(column) {
  const sorted = state.sort.replace(/^-/, "") === column.key;
  const button = element("button", { type: "button" }, column.label);
  button.dataset.sort = column.key;
  const cell = element("th", { scope: "col", className: classes(column) }, button);
  if (sorted) cell.ariaSort = state.sort.startsWith("-") ? "descending" : "ascending";
  return cell;
}

function classes({ type, minor }) {
  return [type === "money" || type === "number" ? "number" : "", minor ? "minor" : ""].join(" ").trim();
}

function bodyCell(row, column) {
  const value = format(row[column.key], column.type);
  const content =
    column.key === "payee" && !state.payee
      ? viewLink({ payee: row.payee, q: "", view: "payments", sort: VIEWS.payments.sort }, value)
      : value;
  return element("td", { className: classes(column) }, content);
}

function render() {
  const { columns, noun } = VIEWS[state.view];
  const { rows, payments, cents } = results;
  const count = (n, [one, many]) => `${format(n, "number")} ${n === 1 ? one : many}`;
  const parts = [count(rows.length, noun)];
  if (state.view !== "payments") parts.push(count(payments, VIEWS.payments.noun));
  $("status").textContent = rows.length
    ? `${parts.join(", ")}, totaling ${format(cents, "money")}`
    : "No payments match. Try fewer words, or include non-vendors.";

  $("only").hidden = !state.payee;
  $("only").replaceChildren(
    `Only ${state.payee}. `,
    viewLink({ payee: "" }, "Show all payees"),
  );
  $("table").replaceChildren(
    ...(rows.length
      ? [
          element("thead", {}, element("tr", {}, ...columns.map(headerCell))),
          element(
            "tbody",
            {},
            ...rows.slice(0, shown).map((row) =>
              element("tr", {}, ...columns.map((column) => bodyCell(row, column))),
            ),
          ),
        ]
      : []),
  );
  $("more").hidden = rows.length <= shown;
  $("download").hidden = rows.length === 0;
}

function update(next, { history: how = "push" } = {}) {
  state = next;
  if (how !== "none") {
    const address = writeState(state) || location.pathname;
    history[how === "push" ? "pushState" : "replaceState"](null, "", address);
  }
  shown = PAGE;
  if (!data) return; // still loading; the search runs when the data arrives
  results = search(data, state);
  render();
}

function fromForm() {
  const values = Object.fromEntries(new FormData(form));
  const query = new URLSearchParams(values);
  // Keep the chosen column if the new view has it too.
  if (values.view === state.view) query.set("sort", state.sort);
  if (state.payee && !values.q.trim()) query.set("payee", state.payee);
  return readState(query);
}

let typing;
form.elements.q.addEventListener("input", () => {
  clearTimeout(typing);
  typing = setTimeout(() => update(fromForm(), { history: "replace" }), 200);
});
form.addEventListener("change", (event) => {
  if (event.target !== form.elements.q) update(fromForm());
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  clearTimeout(typing);
  update(fromForm(), { history: "replace" });
  $("results").scrollIntoView();
});

document.addEventListener("click", (event) => {
  const link = event.target.closest("a.view");
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  update(readState(new URL(link.href).search));
  fillForm();
  $("results").scrollIntoView();
});

$("table").addEventListener("click", (event) => {
  const key = event.target.closest("button")?.dataset.sort;
  if (!key) return;
  const { first } = VIEWS[state.view].columns.find((column) => column.key === key);
  const flipped = { [key]: `-${key}`, [`-${key}`]: key }[state.sort];
  update({ ...state, sort: flipped ?? first + key });
  $("table").querySelector(`[data-sort="${key}"]`).focus();
});

$("more").addEventListener("click", () => {
  const next = shown;
  shown += PAGE;
  render();
  // Move keyboard users to the first new row instead of losing their place.
  const row = $("table").tBodies[0].rows[next];
  row.tabIndex = -1;
  row.focus({ preventScroll: true });
});

$("download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob(["\ufeff", toCsv(results.rows, state.view)], { type: "text/csv" }));
  element("a", { href: url, download: "maryland-school-payments.csv" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
});

addEventListener("popstate", () => {
  update(readState(location.search), { history: "none" });
  fillForm();
});

fillForm();
try {
  const source = document.querySelector("script[data-source]").dataset.source;
  const response = await fetch(source);
  if (!response.ok) throw new Error(`${source} answered ${response.status}`);
  data = prepare(await response.json());
  update(state, { history: "none" });
} catch (error) {
  console.error(error);
  $("status").textContent = "The payments couldn't be loaded. Reload to try again, or download the data below.";
}
