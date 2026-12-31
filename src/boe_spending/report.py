"""Describe what changed between two snapshots, in Markdown."""

from collections import Counter, defaultdict
from decimal import Decimal

from .clean import agency_key, squish
from .common import RAW_COLUMNS, money, read_csv

# Headings the state uses in files downloaded by hand from its website
WEBSITE_COLUMNS = {
    "Fiscal Year": "fiscal_year",
    "Agency Name": "agency_name",
    "Payee Name": "payee_name",
    "Payee Zip": "payee_zip",
    "Amount": "amount",
    "Purpose of Payment (Baltimore County only)": "purpose_of_payment_baltimore",
    "MBE": "mbe",
}


def read_snapshot(path):
    rows = [{WEBSITE_COLUMNS.get(k, k): v or "" for k, v in r.items()} for r in read_csv(path)]
    if rows and set(rows[0]) != set(RAW_COLUMNS):
        raise ValueError(f"{path} is not a copy of the state's dataset")
    return rows


def compare(old, new, agencies):
    """Per agency and year: rows added and removed, and dollars before and after."""

    def group(rows):
        groups = defaultdict(Counter)
        for r in rows:
            agency = agencies.get(agency_key(r["agency_name"]))
            name = agency["agency_name"] if agency else squish(r["agency_name"])
            # Spelling of the agency and spacing aren't revisions worth reporting.
            row = (squish(r["payee_name"]), squish(r["payee_zip"]), money(r["amount"]),
                   squish(r["purpose_of_payment_baltimore"]), squish(r["mbe"]))
            groups[name, int(r["fiscal_year"])][row] += 1
        return groups

    def dollars(rows):
        return sum((row[2] * n for row, n in rows.items()), Decimal(0))

    before, after = group(old), group(new)
    changes = []
    for key in sorted(before.keys() | after.keys()):
        a, b = before.get(key, Counter()), after.get(key, Counter())
        if a != b:
            changes.append(
                {
                    "agency": key[0],
                    "year": key[1],
                    "status": "new" if not a else "removed" if not b else "revised",
                    "added": (b - a).total(),
                    "removed": (a - b).total(),
                    "before": dollars(a),
                    "after": dollars(b),
                }
            )
    return changes


def render(metadata, cleaned, warnings, explained, changes=None):
    unmapped = {r["payee_name"] for r in cleaned if not int(r["name_reviewed"])}
    payees = {r["payee_name"] for r in cleaned}
    lines = [
        "# Spending data report",
        "",
        f"State data last updated {metadata['rows_updated_at'][:10]}: {len(cleaned):,} rows. "
        f"{len(unmapped):,} of {len(payees):,} payee names have not been reviewed "
        "(`uv run boe names`).",
        "",
        "## Changes",
        "",
    ]
    if changes is None:
        lines.append("No earlier snapshot to compare with.")
    elif not changes:
        lines.append("No changes.")
    else:
        lines += [
            "| District | Year | Status | Rows added | Rows removed | Before | After |",
            "|---|---|---|--:|--:|--:|--:|",
        ]
        order = {"revised": 0, "removed": 1, "new": 2}
        for c in sorted(changes, key=lambda c: (order[c["status"]], -abs(c["after"] - c["before"]))):
            lines.append(
                f"| {c['agency']} | {c['year']} | {c['status']} | {c['added']:,} | {c['removed']:,} "
                f"| ${c['before']:,.0f} | ${c['after']:,.0f} |"
            )
    lines += ["", "## Warnings to check", ""]
    lines += [f"- {w['text']}" for w in warnings] or ["None."]
    if explained:
        lines += ["", "## Known issues", ""]
        lines += [f"- {w['text']}: {w['note']}" for w in explained]
    return "\n".join(lines) + "\n"
