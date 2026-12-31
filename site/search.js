// Turns the search form into Datasette pages. Datasette runs in the visitor's
// browser and is loaded by the first search, because it is a large download.

const DATABASE = "/boe_spending";
const COLUMNS = ["fiscal_year", "agency_name", "payee_name", "amount", "payee_zip", "purpose"];
// This page's own form does the filtering, so results start higher up.
const RESULT_STYLES = "form.filters, .suggested-facets { display: none; }";
const lastYear = Number(document.querySelector("script[data-last-year]").dataset.lastYear);
const form = document.querySelector("#search");
const results = document.querySelector("#results");
let datasette;

const QUERIES = {
  top: `select payee_name as "Vendor", printf('$%,d', round(sum(amount))) as "Total",
  count(distinct agency_slug) as "School systems"
from payments
where fiscal_year = ${lastYear} and non_vendor = 0
group by payee_name
order by sum(amount) desc
limit 100`,
  districts: `select agency_name as "School system", fiscal_year as "Fiscal year",
  payments as "Payments", printf('$%,d', round(total)) as "All payees",
  printf('$%,d', round(vendor_total)) as "Without known non-vendors"
from agency_year_totals
order by agency_name, fiscal_year desc`,
  shared: `select payee_name as "Vendor", count(distinct agency_slug) as "School systems",
  printf('$%,d', round(sum(amount))) as "Total since fiscal 2019"
from payments
where fiscal_year >= 2019 and non_vendor = 0
group by payee_name
order by count(distinct agency_slug) desc, sum(amount) desc
limit 100`,
};

function searchPath(data) {
  const params = new URLSearchParams();
  for (const column of COLUMNS) params.append("_col", column);
  const payee = data.get("payee").trim();
  if (payee) params.set("_search", payee);
  if (data.get("district")) params.set("agency_slug", data.get("district"));
  if (data.get("year")) params.set("fiscal_year", data.get("year"));
  if (!data.get("everyone")) params.set("non_vendor", "0");
  params.set("_sort_desc", "amount");
  return `${DATABASE}/payments?${params}`;
}

function queryPath(name) {
  return `${DATABASE}/-/query?${new URLSearchParams({ sql: QUERIES[name], _hide_sql: 1 })}`;
}

function fail(error) {
  console.error(error);
  datasette?.remove();
  datasette = undefined;
  const message = document.createElement("p");
  message.textContent =
    "The search tool couldn't start in this browser. Reload to try again, or download the data below.";
  results.replaceChildren(message);
}

async function show(path) {
  results.hidden = false;
  if (datasette) {
    datasette.setAttribute("path", path);
    results.scrollIntoView();
    return;
  }
  datasette = document.createElement("datasette-lite");
  datasette.setAttribute("src", "boe_spending.db");
  datasette.setAttribute("path", path);
  datasette.setAttribute("hide", "footer");
  datasette.setAttribute("css", RESULT_STYLES);
  datasette.addEventListener("datasette-error", (event) => fail(event.detail));
  datasette.addEventListener("datasette-ready", () => {
    document.querySelector("#load-note").hidden = true;
  });
  results.replaceChildren(datasette);
  results.scrollIntoView();
  try {
    await import("./datasette-lite/datasette-lite.js");
  } catch (error) {
    fail(error);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  show(searchPath(new FormData(form)));
});
document.querySelector("#examples").addEventListener("click", (event) => {
  const name = event.target.dataset.query;
  if (name) show(queryPath(name));
});
