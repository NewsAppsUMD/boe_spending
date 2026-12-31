import pytest

from boe_spending.clean import CleanError, clean_rows, clean_zip, load_payee_names, payee_key


@pytest.mark.parametrize(
    "value, expected",
    [
        ("21502", "21502"),
        ("02284-2875", "02284"),
        ("99999; 99999-9999", "99999"),
        ("21117-1234; 21117", "21117"),
        ("1801", "01801"),
        ("1178-0577", "01178"),
        ("021790751", "02179"),
        ("38013959", "03801"),
        ("35213 0609", "35213"),
        ("21264  9101", "21264"),
        ("21264-", "21264"),
        ("21264.123", "21264"),
        ("206662", ""),
        ("0", ""),
        ("00000", ""),
        ("M9S 9Y9", ""),
        ("M9V 9M9 (CANADA)", ""),
        ("ERROR: #N/A", ""),
        ("ACH Payment", ""),
        ("", ""),
    ],
)
def test_clean_zip(value, expected):
    assert clean_zip(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("Zum Services, Inc.", "ZUM SERVICES INC"),
        ("A & R TRANSPORTATION(EFT)", "A & R TRANSPORTATION"),
        ("INTERNAL REVENUE (EFTPS ONLY)", "INTERNAL REVENUE"),
        ("ACME (EFT ONLY) CO", "ACME CO"),
        ("HCTA FEDERAL CREDIT UNION ()", "HCTA FEDERAL CREDIT UNION"),
        ("  Two\u00a0 spaces ", "TWO SPACES"),
        ("ACME (HOSPITAL)", "ACME (HOSPITAL)"),
        ("LEFT BANK", "LEFT BANK"),
    ],
)
def test_payee_key(value, expected):
    assert payee_key(value) == expected
    assert payee_key(expected) == expected


AGENCIES = {"KENT COUNTY": {"agency_name": "Kent County Public Schools", "slug": "kent-county"}}


def raw(**changes):
    row = {
        "fiscal_year": "2024",
        "agency_name": "Kent  County",
        "payee_name": "Acme, Inc.",
        "payee_zip": "1801",
        "amount": "30000.10",
        "purpose_of_payment_baltimore": "",
        "mbe": "",
    }
    return row | changes


def test_rows_are_flagged_not_dropped():
    rows = [raw(), raw(), raw(amount="24999.99"), raw(payee_name="Town of Kent")]
    out = clean_rows(rows, AGENCIES, {"ACME INC": "ACME"}, {"TOWN OF KENT"})
    assert [r["duplicate"] for r in out] == [0, 1, 0, 0]
    assert [r["under_threshold"] for r in out] == [0, 0, 1, 0]
    assert [r["non_vendor"] for r in out] == [0, 0, 0, 1]
    assert [r["payee_name"] for r in out] == ["ACME", "ACME", "ACME", "TOWN OF KENT"]
    assert [r["name_reviewed"] for r in out] == [1, 1, 1, 0]
    assert out[0]["payee_name_raw"] == "Acme, Inc."
    assert out[0]["payee_zip"] == "01801" and out[0]["payee_zip_raw"] == "1801"
    assert out[0]["agency_slug"] == "kent-county"


def test_unknown_agency_is_an_error():
    with pytest.raises(CleanError, match="Atlantis"):
        clean_rows([raw(agency_name="Atlantis")], AGENCIES, {}, set())


def test_mapping_file_rejects_keys_that_can_never_match(tmp_path):
    path = tmp_path / "payee_names.csv"
    path.write_text('match_key,payee_name,source\n"Acme, Inc.",ACME,test\n')
    with pytest.raises(CleanError, match="ACME INC"):
        load_payee_names(path)
