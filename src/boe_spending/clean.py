"""Standardize agencies, ZIP codes and payee names. Every state row is kept."""

import re
from collections import Counter

from .common import RAW_COLUMNS, money, read_csv, write_csv

THRESHOLD = 25_000

CLEAN_COLUMNS = [
    "fiscal_year",
    "agency_name",
    "agency_slug",
    "payee_name",
    "payee_zip",
    "amount",
    "purpose",
    "mbe",
    "non_vendor",
    "name_reviewed",
    "duplicate",
    "under_threshold",
    "agency_name_raw",
    "payee_name_raw",
    "payee_zip_raw",
]

# "(EFT)", "(EFT ONLY)", "(EFTPS ONLY)", and the "()" the old R code left behind
EFT_NOTE = re.compile(r"\(\s*(?:EFT(?:PS)?(?:\s+ONLY)?)?\s*\)")


class CleanError(Exception):
    pass


def squish(text):
    return " ".join(text.replace("\u00a0", " ").split())


def payee_key(name):
    """The normalized form of a payee name, used to look up its standard name."""
    name = EFT_NOTE.sub(" ", squish(name).upper())
    return squish(re.sub(r"[.,]", "", name))


def agency_key(name):
    return squish(name).upper()


def clean_zip(value):
    """Return a five-digit ZIP, or "" when the value isn't clearly a U.S. ZIP."""
    first = squish(value.split(";")[0])
    if re.fullmatch(r"\d{4}|\d{8}", first):  # leading zero lost in a spreadsheet
        first = "0" + first
    elif re.fullmatch(r"\d{4}-(\d{4})?", first):
        first = "0" + first
    match = re.fullmatch(r"(\d{5})(?:\d{4}|[-. ]+\d*)?", first)
    if not match or match[1] == "00000":
        return ""
    return match[1]


def load_agencies(path):
    """Map every known spelling of an agency to its reference row."""
    lookup = {}
    for row in read_csv(path):
        for name in [row["agency_name"], *row["aliases"].split("|")]:
            if name:
                lookup[agency_key(name)] = row
    return lookup


def load_payee_names(path):
    names = {}
    for row in read_csv(path):
        key = row["match_key"]
        if key != payee_key(key):
            raise CleanError(f"{path.name}: match_key {key!r} should be {payee_key(key)!r}")
        if not row["payee_name"].strip():
            raise CleanError(f"{path.name}: {key!r} has no payee_name")
        if key in names:
            raise CleanError(f"{path.name}: {key!r} is listed twice")
        names[key] = row["payee_name"]
    return names


def load_non_vendors(path):
    return {payee_key(row["payee_name"]) for row in read_csv(path)}


def clean_rows(raw, agencies, payee_names, non_vendors):
    unknown = sorted({r["agency_name"] for r in raw if agency_key(r["agency_name"]) not in agencies})
    if unknown:
        raise CleanError(f"unknown agencies, add them to agencies.csv: {unknown}")
    seen = Counter()
    cleaned = []
    for row in raw:
        agency = agencies[agency_key(row["agency_name"])]
        key = payee_key(row["payee_name"])
        payee = payee_names.get(key, key)
        identity = tuple(row[c] for c in RAW_COLUMNS)
        seen[identity] += 1
        cleaned.append(
            {
                "fiscal_year": int(row["fiscal_year"]),
                "agency_name": agency["agency_name"],
                "agency_slug": agency["slug"],
                "payee_name": payee,
                "payee_zip": clean_zip(row["payee_zip"]),
                "amount": row["amount"],
                "purpose": squish(row["purpose_of_payment_baltimore"]),
                "mbe": squish(row["mbe"]),
                "non_vendor": int(payee_key(payee) in non_vendors),
                "name_reviewed": int(key in payee_names),
                "duplicate": int(seen[identity] > 1),
                "under_threshold": int(money(row["amount"]) < THRESHOLD),
                "agency_name_raw": row["agency_name"],
                "payee_name_raw": row["payee_name"],
                "payee_zip_raw": row["payee_zip"],
            }
        )
    return cleaned


def run(paths):
    ref = paths.reference
    cleaned = clean_rows(
        read_csv(paths.raw),
        load_agencies(ref / "agencies.csv"),
        load_payee_names(ref / "payee_names.csv"),
        load_non_vendors(ref / "non_vendors.csv"),
    )
    write_csv(paths.clean, cleaned, CLEAN_COLUMNS)
    return cleaned
