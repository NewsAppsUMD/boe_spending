"""Assemble the static website: one page, its script and styles, and the data."""

import hashlib
import html
import json
import shutil
from datetime import datetime

from .common import money, read_csv


class SiteError(Exception):
    pass


def export(rows):
    """Pack the payments for the browser.

    Names repeat a lot, so each is listed once and payments refer to it by
    position. Each payment field is its own list; position N in every list
    describes payment N. Amounts are in cents; a few in the state's data have
    fractions of a cent, which are rounded.
    """

    def lookup(values):
        names = sorted(set(values))
        return names, {name: i for i, name in enumerate(names)}

    districts, district_at = lookup((r["agency_name"], r["agency_slug"]) for r in rows)
    payees, payee_at = lookup(r["payee_name"] for r in rows)
    purposes, purpose_at = lookup(["", *(r["purpose"] for r in rows)])
    hidden = {payee_at[r["payee_name"]] for r in rows if int(r["non_vendor"])}
    return {
        "districts": [{"name": name, "slug": slug} for name, slug in districts],
        "payees": payees,
        "nonVendors": sorted(hidden),
        "purposes": purposes,
        "payments": {
            "year": [int(r["fiscal_year"]) for r in rows],
            "district": [district_at[r["agency_name"], r["agency_slug"]] for r in rows],
            "payee": [payee_at[r["payee_name"]] for r in rows],
            "cents": [round(money(r["amount"]) * 100) for r in rows],
            "zip": [r["payee_zip"] for r in rows],
            "purpose": [purpose_at[r["purpose"]] for r in rows],
        },
    }


def megabytes(path):
    return f"{path.stat().st_size / 1_000_000:.0f} MB"


def page_values(paths, metadata, rows, data):
    years = sorted({int(r["fiscal_year"]) for r in rows}, reverse=True)
    updated = datetime.fromisoformat(metadata["rows_updated_at"])

    def option(value, label):
        return f'<option value="{html.escape(str(value))}">{html.escape(str(label))}</option>'

    return {
        "UPDATED": f"{updated:%B} {updated.day}, {updated.year}",
        "ROWS": f"{len(rows):,}",
        "FIRST_YEAR": str(years[-1]),
        "LAST_YEAR": str(years[0]),
        "DISTRICT_OPTIONS": "\n".join(option(d["slug"], d["name"]) for d in data["districts"]),
        "YEAR_OPTIONS": "\n".join(option(y, y) for y in years),
        "CSV_SIZE": megabytes(paths.clean),
        "DB_SIZE": megabytes(paths.database),
    }


def run(paths):
    source, out = paths.root / "site", paths.build / "site"
    if not paths.database.exists():
        raise SiteError("the database is missing; run: uv run boe build")
    rows = read_csv(paths.clean)
    data = export(rows)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    packed = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    (out / "payments.json").write_text(packed, encoding="utf-8")
    values = page_values(paths, json.loads(paths.metadata.read_text()), rows, data)
    # A new address for changed data keeps browsers from showing a stale copy.
    values["DATA_VERSION"] = hashlib.sha256(packed.encode()).hexdigest()[:12]
    page = (source / "index.html").read_text(encoding="utf-8")
    for name, value in values.items():
        page = page.replace("{{" + name + "}}", value)
    if "{{" in page:
        raise SiteError("site/index.html has a placeholder nothing fills in")
    (out / "index.html").write_text(page, encoding="utf-8")
    for name in ("style.css", "app.js", "data.js"):
        shutil.copy(source / name, out)
    shutil.copy(paths.clean, out / "boe_spending.csv")
    shutil.copy(paths.database, out)
    return out
