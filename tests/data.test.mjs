// Run with: node --test tests/data.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { format, normalize, prepare, readState, search, toCsv, writeState } from "../site/data.js";

const data = prepare({
  districts: [{ name: "Cecil", slug: "cecil" }, { name: "Kent", slug: "kent" }],
  payees: ["ACME INC", "O'NEILL & SONS", "TOWN OF KENT"],
  nonVendors: [2],
  purposes: ["", "BUS PARTS"],
  payments: {
    year: [2024, 2025, 2025, 2025],
    district: [0, 1, 1, 1],
    payee: [0, 0, 1, 2],
    cents: [100010, 200020, 50000, 900000],
    zip: ["01801", "", "21620", "21620"],
    purpose: [0, 1, 0, 0],
  },
});
const run = (query) => search(data, readState(query));

test("non-vendors are hidden unless asked for or picked by name", () => {
  assert.equal(run("").payments, 3);
  assert.equal(run("all=1").payments, 4);
  assert.equal(run("payee=TOWN OF KENT").payments, 1);
});

test("search ignores case and punctuation and needs every word", () => {
  assert.equal(normalize("O'Neill & Sons, Inc."), "ONEILL & SONS INC");
  assert.equal(run("q=oneill+sons").payments, 1);
  assert.equal(run("q=acme+sons").payments, 0);
  assert.equal(run("q=%3F%3F").payments, 0);
});

test("filters combine, and unknown values match nothing", () => {
  assert.equal(run("q=acme&year=2025&district=kent").cents, 200020);
  assert.equal(run("district=atlantis").payments, 0);
});

test("payments sort by amount, and by name either way", () => {
  assert.deepEqual(run("").rows.map((r) => r.cents), [200020, 100010, 50000]);
  assert.deepEqual(run("sort=district").rows.map((r) => r.district), ["Cecil", "Kent", "Kent"]);
  assert.deepEqual(run("sort=-payee").rows[0].payee, "O'NEILL & SONS");
});

test("totals by payee and by school system", () => {
  assert.deepEqual(run("view=payees").rows[0], { payee: "ACME INC", payments: 2, cents: 300030, systems: 2 });
  assert.deepEqual(run("view=districts&all=1").rows, [
    { district: "Cecil", year: 2024, payments: 1, cents: 100010 },
    { district: "Kent", year: 2025, payments: 3, cents: 1150020 },
  ]);
});

test("addresses round-trip, and bad ones fall back", () => {
  const query = "?q=a+%26+b&district=kent&year=2025&all=1&view=payees&sort=-systems";
  assert.equal(writeState(readState(query)), query);
  assert.equal(writeState(readState("?view=constructor&sort=nope")), "");
  assert.equal(readState("?view=payees&sort=zip").sort, "-cents");
});

test("formats and CSV", () => {
  assert.equal(format(123456789, "money"), "$1,234,568");
  assert.equal(format(2025, "year"), "2025");
  const rows = [{ year: 2025, district: "Kent", payee: '=A "B", C', cents: 200020, zip: "01801", purpose: "" }];
  assert.equal(toCsv(rows, "payments"), 'Year,School system,Payee,Amount,ZIP,Purpose\r\n2025,Kent,"\'=A ""B"", C",2000.20,01801,\r\n');
});
