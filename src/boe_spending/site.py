"""Assemble the static website: one page, the data files and Datasette Lite."""

import html
import json
import shutil
from datetime import datetime

from .common import read_csv


class SiteError(Exception):
    pass


def megabytes(path):
    return f"{path.stat().st_size / 1_000_000:.0f} MB"


def page_values(paths, metadata):
    rows = read_csv(paths.clean)
    years = sorted({int(r["fiscal_year"]) for r in rows}, reverse=True)
    agencies = read_csv(paths.reference / "agencies.csv")
    updated = datetime.fromisoformat(metadata["rows_updated_at"])

    def option(value, label):
        return f'<option value="{html.escape(str(value))}">{html.escape(str(label))}</option>'

    return {
        "UPDATED": f"{updated:%B} {updated.day}, {updated.year}",
        "ROWS": f"{len(rows):,}",
        "FIRST_YEAR": str(years[-1]),
        "LAST_YEAR": str(years[0]),
        "DISTRICT_OPTIONS": "\n".join(option(a["slug"], a["agency_name"]) for a in agencies),
        "YEAR_OPTIONS": "\n".join(option(y, y) for y in years),
        "CSV_SIZE": megabytes(paths.clean),
        "DB_SIZE": megabytes(paths.database),
    }


def run(paths):
    source, out = paths.root / "site", paths.build / "site"
    component = source / "node_modules/datasette-lite/dist"
    if not component.is_dir():
        raise SiteError("Datasette Lite is missing; run: npm ci --prefix site --ignore-scripts")
    if not paths.database.exists():
        raise SiteError("the database is missing; run: uv run boe build")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    page = (source / "index.html").read_text()
    for name, value in page_values(paths, json.loads(paths.metadata.read_text())).items():
        page = page.replace("{{" + name + "}}", value)
    if "{{" in page:
        raise SiteError("site/index.html has a placeholder nothing fills in")
    (out / "index.html").write_text(page)
    for name in ("style.css", "search.js"):
        shutil.copy(source / name, out)
    shutil.copy(paths.clean, out / "boe_spending.csv")
    shutil.copy(paths.database, out)
    demo = shutil.ignore_patterns("demo", "demo.db", "index.html")
    shutil.copytree(component, out / "datasette-lite", ignore=demo)
    return out
