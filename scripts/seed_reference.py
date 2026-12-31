"""One-time recovery of the hand-made tables from this repository's history.

Kept as a record of where data/reference came from. Rerunning it overwrites
later edits to payee_names.csv, non_vendors.csv and agencies.csv.
"""

import csv
import io
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from boe_spending.clean import EFT_NOTE, agency_key, payee_key, squish
from boe_spending.common import write_csv

REFERENCE = Path(__file__).parents[1] / "data/reference"
OPENREFINE = "e8d45e6:boe_final.csv"  # last file with the OpenRefine column
PUBLISHED = "5c3802a:boe_spending_cleaned.csv"  # last file with the exclude flag
CROSSWALK = "edfab64:data/reference/boe_fips_crosswalk.csv"

SLUGS = {
    "Baltimore City": "baltimore-city",
    "Baltimore County": "baltimore-county",
    "Prince George's": "prince-georges-county",
    "Queen Anne's": "queen-annes-county",
    "Saint Mary's": "st-marys-county",
}
NAMES = {
    "Baltimore City": "Baltimore City Public Schools",
    "Baltimore County": "Baltimore County Public Schools",
    "Saint Mary's": "St. Mary's County Public Schools",
}


def from_git(ref):
    text = subprocess.run(["git", "show", ref], capture_output=True, check=True).stdout
    return list(csv.DictReader(io.StringIO(text.decode("utf-8-sig"))))


def undo_damage(rows):
    """Return a function that repairs names the old R code damaged.

    It replaced the regex "INC." with "INC", which ate the letter after every
    INC (LINCOLN became LINCLN), and turned "(EFT ONLY)" into "( ONLY)". The
    OpenRefine file has the original beside the damaged name, so use that.
    """
    originals = defaultdict(set)
    for row in rows:
        original, damaged = payee_key(row["payee_name"]), payee_key(row["payee_name_clean"])
        originals[damaged].add(original)
    words = {"INCRPORATED": "INCORPORATED", "LINCLN": "LINCOLN", "VINCNT": "VINCENT"}

    def repair(name):
        name = squish(re.sub(r"\( ONLY\)", " ", EFT_NOTE.sub(" ", squish(name))))
        found = originals.get(payee_key(name), set())
        if len(found) == 1 and payee_key(name) not in found:
            return next(iter(found))
        name = re.sub(r"\bPRINC(?= GEORGE)", "PRINCE", name)
        return " ".join(words.get(word, word) for word in name.split(" "))

    return repair


def seed_payee_names(rows, repair):
    options = defaultdict(set)
    for row in rows:
        name = repair(row["payee_name_refined"])
        if name and name != "NA":  # "NA" is R's missing value, not a payee
            options[payee_key(row["payee_name"])].add(name)
    options.pop("NA", None)
    names, conflicts = {}, []
    for key, found in sorted(options.items()):
        if len(found) == 1:
            names[key] = found.pop()
        else:
            conflicts.append({"match_key": key, "choices": " | ".join(sorted(found))})

    def resolve(name):
        """Follow A -> B -> C so one payee doesn't end up under two names."""
        visited = set()
        while (key := payee_key(name)) in names and names[key] != name and key not in visited:
            visited.add(key)
            name = names[key]
        return name

    out = [
        {"match_key": k, "payee_name": resolve(v), "source": "openrefine-2023"}
        for k, v in names.items()
    ]
    write_csv(REFERENCE / "payee_names.csv", out, ["match_key", "payee_name", "source"])
    write_csv(REFERENCE / "payee_conflicts.csv", conflicts, ["match_key", "choices"])
    return {r["match_key"]: r["payee_name"] for r in out}, conflicts


def seed_non_vendors(names, repair):
    flagged = {r["payee_name"] for r in from_git(PUBLISHED) if r["exclude"] == "TRUE"}
    repaired = [repair(n) for n in flagged if n != "NA"]
    payees = {names.get(payee_key(n), payee_key(n)) for n in repaired}
    rows = [{"payee_name": n, "source": "exclude-2023"} for n in sorted(payees)]
    write_csv(REFERENCE / "non_vendors.csv", rows, ["payee_name", "source"])
    return rows


def seed_agencies():
    spellings, fips = defaultdict(set), {}
    for row in from_git(CROSSWALK):
        place = row["jurisdiction"].strip()
        fips[place] = row["fips_code"].strip()
        spellings[place].add(agency_key(row["board_name"]))
    rows = []
    for place in sorted(fips):
        name = NAMES.get(place, f"{place} County Public Schools")
        aliases = sorted(spellings[place] - {agency_key(name)})
        slug = SLUGS.get(place, place.lower().replace(" ", "-") + "-county")
        rows.append(
            {"slug": slug, "agency_name": name, "fips_code": fips[place], "aliases": "|".join(aliases)}
        )
    write_csv(REFERENCE / "agencies.csv", rows, ["slug", "agency_name", "fips_code", "aliases"])
    return rows


if __name__ == "__main__":
    history = from_git(OPENREFINE)
    repair = undo_damage(history)
    names, conflicts = seed_payee_names(history, repair)
    print(f"{len(names)} payee names, {sum(k != v for k, v in names.items())} renamed")
    print("conflicts left for review:", conflicts)
    print(f"{len(seed_non_vendors(names, repair))} non-vendors, {len(seed_agencies())} agencies")
    print("most-merged:", Counter(names.values()).most_common(3))
