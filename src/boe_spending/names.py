"""Suggest standard names for unreviewed payees, and record decisions."""

from collections import defaultdict
from decimal import Decimal

from rapidfuzz import fuzz, process

from .clean import load_payee_names, payee_key
from .common import money, read_csv, write_csv

REVIEW_COLUMNS = ["decision", "match_key", "suggested_name", "score", "rows", "dollars"]


def suggest(cleaned, payee_names, cutoff=88):
    """Unreviewed payees, largest first, each with its closest reviewed name."""
    counts, dollars = defaultdict(int), defaultdict(Decimal)
    for row in cleaned:
        key = payee_key(row["payee_name_raw"])
        if key not in payee_names:
            counts[key] += 1
            dollars[key] += money(row["amount"])
    # Sorting each name's words once is token_sort_ratio without the repeated work.
    known = {" ".join(sorted(key.split())): key for key in sorted(payee_names)}
    choices = list(known)
    rows = []
    for key in sorted(counts, key=lambda k: (-dollars[k], k)):
        words = " ".join(sorted(key.split()))
        match = process.extractOne(words, choices, scorer=fuzz.ratio, score_cutoff=cutoff)
        rows.append(
            {
                "decision": "",
                "match_key": key,
                "suggested_name": payee_names[known[match[0]]] if match else "",
                "score": round(match[1]) if match else "",
                "rows": counts[key],
                "dollars": dollars[key],
            }
        )
    return rows


def apply(review, payee_names):
    """y accepts suggested_name (edit it freely); n keeps the payee's own name."""
    decided = {}
    for row in review:
        decision = row["decision"].strip().lower()
        if decision not in ("", "y", "n"):
            raise ValueError(f"{row['match_key']!r}: decision must be y, n or blank")
        if decision == "y" and not row["suggested_name"].strip():
            raise ValueError(f"{row['match_key']!r}: y needs a suggested_name")
        if decision and row["match_key"] not in payee_names:
            name = row["suggested_name"].strip() if decision == "y" else row["match_key"]
            decided[row["match_key"]] = name
    return decided


def write_review(paths):
    names = load_payee_names(paths.reference / "payee_names.csv")
    rows = suggest(read_csv(paths.clean), names)
    out = paths.build / "names_review.csv"
    write_csv(out, rows, REVIEW_COLUMNS)
    return out, rows


def apply_review(paths, review_path):
    path = paths.reference / "payee_names.csv"
    decided = apply(read_csv(review_path), load_payee_names(path))
    rows = read_csv(path)
    rows += [{"match_key": k, "payee_name": v, "source": "review"} for k, v in decided.items()]
    rows.sort(key=lambda r: r["match_key"])
    write_csv(path, rows, ["match_key", "payee_name", "source"])
    return len(decided)
