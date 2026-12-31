"""Check the snapshot. Errors stop the pipeline; warnings go in the report."""

from collections import Counter, defaultdict
from decimal import Decimal

from .common import money, read_csv

BIG_CHANGE = Decimal("0.5")


class ValidationError(Exception):
    pass


def check_errors(raw, cleaned, metadata):
    errors = []
    if len(raw) != metadata["row_count"]:
        errors.append(f"snapshot has {len(raw)} rows, metadata says {metadata['row_count']}")
    if len(cleaned) != len(raw):
        errors.append(f"{len(raw)} raw rows became {len(cleaned)} clean rows")
    for number, row in enumerate(raw, start=2):
        if not (row["fiscal_year"].isdigit() and 2005 <= int(row["fiscal_year"]) <= 2100):
            errors.append(f"line {number}: bad fiscal year {row['fiscal_year']!r}")
        if not row["payee_name"].strip():
            errors.append(f"line {number}: no payee name")
        try:
            money(row["amount"])
        except ValueError as error:
            errors.append(f"line {number}: {error}")
    if not errors and total(raw) != total(cleaned):
        errors.append(f"dollars changed in cleaning: {total(raw)} became {total(cleaned)}")
    return errors


def total(rows):
    return sum((money(r["amount"]) for r in rows), Decimal(0))


def find_warnings(cleaned):
    """Missing agency-years and totals that moved more than half in a year."""
    totals = defaultdict(Decimal)
    names = {}
    for row in cleaned:
        names[row["agency_slug"]] = row["agency_name"]
        totals[row["agency_slug"], int(row["fiscal_year"])] += money(row["amount"])
    last = max(year for _, year in totals)
    warnings = []
    for slug, name in sorted(names.items()):
        first = min(year for s, year in totals if s == slug)
        for year in range(first, last + 1):
            now, before = totals.get((slug, year)), totals.get((slug, year - 1))
            if now is None:
                kind, text = "missing_year", f"{name} has no FY{year} data"
            elif before and abs(now - before) / before > BIG_CHANGE:
                kind = "big_change"
                text = f"{name} went from ${before:,.0f} to ${now:,.0f} in FY{year}"
            else:
                continue
            warnings.append({"agency_slug": slug, "fiscal_year": year, "check": kind, "text": text})
    copies = Counter((r["agency_name"], r["agency_slug"], int(r["fiscal_year"]))
                     for r in cleaned if int(r["duplicate"]))
    for (name, slug, year), n in sorted(copies.items()):
        text = f"{name} has {n} exact repeat rows in FY{year}"
        warnings.append({"agency_slug": slug, "fiscal_year": year, "check": "duplicates", "text": text})
    return warnings


def load_known(path):
    return {(r["agency_slug"], int(r["fiscal_year"]), r["check"]): r["note"] for r in read_csv(path)}


def split_known(warnings, known):
    """Separate warnings someone has already explained in known_issues.csv."""
    new, explained = [], []
    for w in warnings:
        note = known.get((w["agency_slug"], w["fiscal_year"], w["check"]))
        (explained if note else new).append(w | {"note": note})
    return new, explained


def run(paths, metadata):
    raw, cleaned = read_csv(paths.raw), read_csv(paths.clean)
    if errors := check_errors(raw, cleaned, metadata):
        shown = "\n  ".join(errors[:20])
        raise ValidationError(f"{len(errors)} errors:\n  {shown}")
    return split_known(find_warnings(cleaned), load_known(paths.reference / "known_issues.csv"))
