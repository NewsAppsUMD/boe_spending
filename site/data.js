// Filtering, totals and sorting. No page code here, so Node can test it.

const text = (key, label, extra) => ({ key, label, type: "text", first: "", ...extra });
const number = (key, label, extra) => ({ key, label, type: "number", first: "-", ...extra });

// "first" is the direction a column sorts the first time: "-" is largest first.
export const VIEWS = {
  payments: {
    noun: ["payment", "payments"],
    sort: "-cents",
    columns: [
      number("year", "Year", { type: "year" }),
      text("district", "School system"),
      text("payee", "Payee"),
      number("cents", "Amount", { type: "money" }),
      text("zip", "ZIP", { minor: true }),
      text("purpose", "Purpose", { minor: true }),
    ],
  },
  payees: {
    noun: ["payee", "payees"],
    sort: "-cents",
    columns: [
      text("payee", "Payee"),
      number("systems", "School systems"),
      number("payments", "Payments"),
      number("cents", "Total", { type: "money" }),
    ],
  },
  districts: {
    noun: ["school system and year", "school systems and years"],
    sort: "district",
    columns: [
      text("district", "School system"),
      number("year", "Year", { type: "year" }),
      number("payments", "Payments"),
      number("cents", "Total", { type: "money" }),
    ],
  },
};

// Ignore case and punctuation, so "oneill" finds O'NEILL and "inc" finds INC.
export function normalize(value) {
  return value
    .toUpperCase()
    .replace(/[.,'’]/g, "")
    .replace(/[^A-Z0-9&]+/g, " ")
    .trim();
}

export function prepare(data) {
  return {
    ...data,
    searchable: data.payees.map(normalize),
    hidden: new Set(data.nonVendors),
  };
}

export function readState(query) {
  const params = new URLSearchParams(query);
  const view = Object.hasOwn(VIEWS, params.get("view") ?? "") ? params.get("view") : "payments";
  const sort = params.get("sort") ?? "";
  const known = VIEWS[view].columns.some((c) => c.key === sort.replace(/^-/, ""));
  return {
    q: params.get("q") ?? "",
    payee: params.get("payee") ?? "",
    district: params.get("district") ?? "",
    year: params.get("year") ?? "",
    all: params.get("all") === "1",
    view,
    sort: known ? sort : VIEWS[view].sort,
  };
}

export function writeState(state) {
  const params = new URLSearchParams();
  for (const key of ["q", "payee", "district", "year"]) {
    if (state[key].trim()) params.set(key, state[key].trim());
  }
  if (state.all) params.set("all", "1");
  if (state.view !== "payments") params.set("view", state.view);
  if (state.sort !== VIEWS[state.view].sort) params.set("sort", state.sort);
  const query = params.toString();
  return query ? `?${query}` : "";
}

// Positions of the payments that match. Picking one payee by name shows it
// even if it is a non-vendor.
function matching(data, state) {
  const words = normalize(state.q).split(" ").filter(Boolean);
  const unsearchable = state.q.trim() !== "" && words.length === 0;
  const wanted = data.payees.map((name, i) => {
    if (state.payee) return name === state.payee;
    if (unsearchable || (!state.all && data.hidden.has(i))) return false;
    return words.every((word) => data.searchable[i].includes(word));
  });
  const { payee, year, district } = data.payments;
  const chosenYear = state.year ? Number(state.year) : null;
  const chosenDistrict = state.district
    ? data.districts.findIndex((d) => d.slug === state.district)
    : null;
  const found = [];
  for (let i = 0; i < payee.length; i++) {
    if (!wanted[payee[i]]) continue;
    if (chosenYear !== null && year[i] !== chosenYear) continue;
    if (chosenDistrict !== null && district[i] !== chosenDistrict) continue;
    found.push(i);
  }
  return found;
}

function group(found, keyOf, start, add) {
  const groups = new Map();
  for (const i of found) {
    const key = keyOf(i);
    if (!groups.has(key)) groups.set(key, { payments: 0, cents: 0, ...start(i) });
    const row = groups.get(key);
    row.payments += 1;
    add(row, i);
  }
  return [...groups.values()];
}

const collator = new Intl.Collator("en", { numeric: true });

function compare(a, b, key) {
  return typeof a[key] === "number" ? a[key] - b[key] : collator.compare(a[key], b[key]);
}

function sortRows(rows, sort) {
  const key = sort.replace(/^-/, "");
  const direction = sort.startsWith("-") ? -1 : 1;
  return rows.sort(
    (a, b) =>
      direction * compare(a, b, key) ||
      // Break ties the same way every time: newest, then largest, then by name.
      (b.year ?? 0) - (a.year ?? 0) ||
      b.cents - a.cents ||
      collator.compare(a.payee ?? a.district, b.payee ?? b.district),
  );
}

export function search(data, state) {
  const found = matching(data, state);
  const p = data.payments;
  const districtName = (i) => data.districts[p.district[i]].name;
  let rows;
  if (state.view === "payees") {
    rows = group(
      found,
      (i) => p.payee[i],
      (i) => ({ payee: data.payees[p.payee[i]], seen: new Set() }),
      (row, i) => {
        row.cents += p.cents[i];
        row.seen.add(p.district[i]);
      },
    ).map(({ seen, ...row }) => ({ ...row, systems: seen.size }));
  } else if (state.view === "districts") {
    rows = group(
      found,
      (i) => p.district[i] * 10000 + p.year[i],
      (i) => ({ district: districtName(i), year: p.year[i] }),
      (row, i) => {
        row.cents += p.cents[i];
      },
    );
  } else {
    rows = found.map((i) => ({
      year: p.year[i],
      district: districtName(i),
      payee: data.payees[p.payee[i]],
      cents: p.cents[i],
      zip: p.zip[i],
      purpose: data.purposes[p.purpose[i]],
    }));
  }
  return {
    rows: sortRows(rows, state.sort),
    payments: found.length,
    cents: found.reduce((sum, i) => sum + p.cents[i], 0),
  };
}

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const whole = new Intl.NumberFormat("en-US");

export function format(value, type) {
  if (type === "money") return dollars.format(value / 100);
  return type === "number" ? whole.format(value) : String(value);
}

export function toCsv(rows, view) {
  const cell = (row, { key, type }) => {
    if (type === "money") return (row[key] / 100).toFixed(2);
    let value = String(row[key]);
    // A spreadsheet would run text that starts like this as a formula.
    if (type === "text" && /^[=+\-@\t\r]/.test(value)) value = `'${value}`;
    return /[",\r\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
  };
  const { columns } = VIEWS[view];
  const lines = [columns.map((c) => c.label), ...rows.map((r) => columns.map((c) => cell(r, c)))];
  return lines.map((line) => `${line.join(",")}\r\n`).join("");
}
