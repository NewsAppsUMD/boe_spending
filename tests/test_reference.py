"""The committed tables and data agree with each other."""

import json
import re
from pathlib import Path

from boe_spending.clean import agency_key, load_agencies, load_non_vendors, load_payee_names, payee_key
from boe_spending.common import Paths, read_csv
from boe_spending.validate import check_errors, load_known

PATHS = Paths(Path(__file__).parents[1])


def test_reference_tables_load():
    agencies = load_agencies(PATHS.reference / "agencies.csv")
    assert len({a["slug"] for a in agencies.values()}) == 24
    assert load_non_vendors(PATHS.reference / "non_vendors.csv")
    load_known(PATHS.reference / "known_issues.csv")
    names = load_payee_names(PATHS.reference / "payee_names.csv")
    damaged = re.compile(r"INCRPORATED|LINCLN|VINCNT|PRINC GEORGE")
    assert not [n for n in names.values() if damaged.search(n)]
    # A standard name must not itself be renamed, or one payee would have two names.
    assert not [n for n in names.values() if names.get(payee_key(n), n) != n]


def test_committed_snapshot_is_valid():
    raw, cleaned = read_csv(PATHS.raw), read_csv(PATHS.clean)
    assert check_errors(raw, cleaned, json.loads(PATHS.metadata.read_text())) == []
    agencies = load_agencies(PATHS.reference / "agencies.csv")
    assert all(agency_key(r["agency_name"]) in agencies for r in raw)
