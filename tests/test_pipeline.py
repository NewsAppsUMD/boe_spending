"""The later steps, and the whole command run against a small fake dataset."""

import sqlite3
from decimal import Decimal

import pytest

from boe_spending import cli, fetch, names, report, validate
from boe_spending.common import RAW_COLUMNS, read_csv
from test_fetch import FakeState

KENT, CECIL = "Kent County Public Schools", "Cecil County Public Schools"


def rec(year, agency, payee, amount):
    return dict(zip(RAW_COLUMNS, [str(year), agency, payee, "21620", str(amount), "", ""]))


def clean(year, slug, amount, duplicate=0):
    return {"fiscal_year": year, "agency_slug": slug, "agency_name": slug.title(),
            "amount": str(amount), "duplicate": duplicate}


def test_errors_name_the_bad_line():
    raw = [rec(2024, KENT, "ACME", "30000"), rec("20x4", KENT, "", "lots")]
    errors = validate.check_errors(raw, raw, {"row_count": 3})
    assert len(errors) == 4
    assert "metadata says 3" in errors[0]
    assert all("line 3" in e for e in errors[1:])


def test_changed_dollars_are_an_error():
    raw = [rec(2024, KENT, "ACME", "30000")]
    errors = validate.check_errors(raw, [raw[0] | {"amount": "3"}], {"row_count": 1})
    assert errors == ["dollars changed in cleaning: 30000 became 3"]


def test_warnings_and_known_issues():
    rows = [
        clean(2022, "kent", 100), clean(2023, "kent", 151), clean(2024, "kent", 160),
        clean(2022, "cecil", 100), clean(2024, "cecil", 100, duplicate=1),
        clean(2023, "talbot", 100), clean(2024, "talbot", 150),
    ]
    warnings = validate.find_warnings(rows)
    assert [(w["agency_slug"], w["fiscal_year"], w["check"]) for w in warnings] == [
        ("cecil", 2023, "missing_year"), ("kent", 2023, "big_change"), ("cecil", 2024, "duplicates"),
    ]
    new, explained = validate.split_known(warnings, {("kent", 2023, "big_change"): "New building"})
    assert len(new) == 2 and explained[0]["note"] == "New building"


def test_compare_reports_revisions_but_not_respellings():
    agencies = {"KENT CO.": {"agency_name": KENT}, KENT.upper(): {"agency_name": KENT}}
    old = [rec(2023, "Kent Co.", "ACME  INC", "30000"), rec(2024, KENT, "ACME", "50000")]
    new = [rec(2023, KENT, "ACME INC", "30000.00"), rec(2024, KENT, "ACME", "40000"),
           rec(2025, KENT, "ACME", "60000")]
    changes = report.compare(old, new, agencies)
    assert [(c["year"], c["status"], c["added"], c["removed"]) for c in changes] == [
        (2024, "revised", 1, 1), (2025, "new", 1, 0),
    ]
    assert changes[0]["before"] == Decimal(50000) and changes[0]["after"] == Decimal(40000)


def test_name_suggestions_and_decisions():
    known = {"ACME SCHOOL SUPPLY INC": "ACME SCHOOL SUPPLY"}
    rows = [
        {"payee_name_raw": "Acme School Supplly, Inc.", "amount": "5"},
        {"payee_name_raw": "ZEBRA", "amount": "90"},
        {"payee_name_raw": "ACME SCHOOL SUPPLY INC", "amount": "7"},
    ]
    review = names.suggest(rows, known)
    assert [r["match_key"] for r in review] == ["ZEBRA", "ACME SCHOOL SUPPLLY INC"]
    assert review[0]["suggested_name"] == "" and review[1]["suggested_name"] == "ACME SCHOOL SUPPLY"
    assert names.apply(review, known) == {}
    review[0]["decision"], review[1]["decision"] = "n", "Y"
    assert names.apply(review, known) == {
        "ZEBRA": "ZEBRA", "ACME SCHOOL SUPPLLY INC": "ACME SCHOOL SUPPLY",
    }
    review[0]["decision"] = "y"
    with pytest.raises(ValueError, match="needs a suggested_name"):
        names.apply(review, known)


@pytest.fixture
def project(tmp_path, monkeypatch):
    ref = tmp_path / "data/reference"
    ref.mkdir(parents=True)
    (ref / "agencies.csv").write_text(
        f"slug,agency_name,fips_code,aliases\nkent-county,{KENT},24029,KENT CO.\n"
    )
    (ref / "payee_names.csv").write_text("match_key,payee_name,source\nACME INC,ACME,test\n")
    (ref / "non_vendors.csv").write_text("payee_name,source\nTOWN OF KENT,test\n")
    (ref / "known_issues.csv").write_text("agency_slug,fiscal_year,check,note\n")
    state = FakeState([
        ("2024", KENT, "Acme Inc.", "21620", "30000.50", "BUS PARTS", ""),
        ("2024", "Kent Co.", "Town of Kent", "", "40000", "", ""),
    ])
    monkeypatch.setattr(fetch.run, "__defaults__", (False, state))
    return tmp_path, state


def test_whole_run(project):
    root, state = project
    cli.main(["--root", str(root), "all"])
    db = sqlite3.connect(root / "build/boe_spending.db")
    assert db.execute("select total, vendor_total from agency_year_totals").fetchall() == [(70000.5, 30000.5)]
    hits = db.execute(
        "select payee_name from payments where id in (select rowid from payments_fts where payments_fts match 'bus')"
    ).fetchall()
    assert hits == [("ACME",)]
    assert "No earlier snapshot" in (root / "build/report.md").read_text()

    outputs = [root / "data/raw/spending.csv", root / "data/processed/spending.csv"]
    before = [p.read_bytes() for p in outputs]
    cli.main(["--root", str(root), "all"])
    assert [p.read_bytes() for p in outputs] == before
    assert "No changes." in (root / "build/report.md").read_text()

    state.rows[0] = ("2024", KENT, "Acme Inc.", "21620", "10", "", "")
    state.updated += 1
    cli.main(["--root", str(root), "all"])
    assert "| Kent County Public Schools | 2024 | revised | 1 | 1 | $70,000 | $40,010 |" in (
        root / "build/report.md"
    ).read_text()


def test_names_round_trip(project):
    root, _ = project
    cli.main(["--root", str(root), "all"])
    cli.main(["--root", str(root), "names"])
    review = root / "build/names_review.csv"
    review.write_text(review.read_text().replace("\n,TOWN", "\nn,TOWN"))
    cli.main(["--root", str(root), "names", "--apply", str(review)])
    cli.main(["--root", str(root), "all"])
    assert {r["name_reviewed"] for r in read_csv(root / "data/processed/spending.csv")} == {"1"}


def test_problems_exit_with_a_message(project):
    root, state = project
    state.rows.append(("2024", "Atlantis", "X", "", "1", "", ""))
    state.count += 1
    with pytest.raises(SystemExit, match="unknown agencies.*Atlantis"):
        cli.main(["--root", str(root), "all"])
