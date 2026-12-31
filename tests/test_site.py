import json
import re
import shutil
from pathlib import Path

import pytest

from boe_spending import cli
from boe_spending.common import money, read_csv
from boe_spending.site import export
from test_pipeline import project  # noqa: F401

ROOT = Path(__file__).parents[1]


@pytest.fixture
def built(project):  # noqa: F811
    root, _ = project
    shutil.copytree(ROOT / "site", root / "site")
    cli.main(["--root", str(root), "all"])
    cli.main(["--root", str(root), "site"])
    return root / "build/site"


def test_page_is_filled_in_and_files_are_present(built):
    page = (built / "index.html").read_text()
    assert "{{" not in page
    assert "Search 2 payments" in page and 'value="kent-county"' in page
    links = re.findall(r'(?:href|src|data-source)="([^":?]+)[?"]', page)
    assert {"app.js", "style.css", "payments.json", "boe_spending.csv"} <= set(links)
    for link in links:
        assert (built / link).exists(), link


def test_data_address_changes_only_with_the_data(built):
    version = re.search(r"payments\.json\?v=(\w+)", (built / "index.html").read_text())[1]
    root = built.parents[1]
    cli.main(["--root", str(root), "site"])
    assert version in (built / "index.html").read_text()
    clean = root / "data/processed/spending.csv"
    clean.write_text(clean.read_text().replace("30000.50", "30000.51"))
    cli.main(["--root", str(root), "site"])
    assert version not in (built / "index.html").read_text()


def test_json_unpacks_to_the_cleaned_data():
    rows = read_csv(ROOT / "data/processed/spending.csv")
    data = json.loads(json.dumps(export(rows)))
    p, hidden = data["payments"], set(data["nonVendors"])
    assert {len(column) for column in p.values()} == {len(rows)}
    for i, row in enumerate(rows):
        district = data["districts"][p["district"][i]]
        assert (district["name"], district["slug"]) == (row["agency_name"], row["agency_slug"])
        assert data["payees"][p["payee"][i]] == row["payee_name"]
        assert (p["payee"][i] in hidden) == (row["non_vendor"] == "1")
        assert (p["year"][i], p["zip"][i]) == (int(row["fiscal_year"]), row["payee_zip"])
        assert data["purposes"][p["purpose"][i]] == row["purpose"]
        assert abs(p["cents"][i] - money(row["amount"]) * 100) <= 0.5


def test_missing_database_says_how_to_build_it(project):  # noqa: F811
    root, _ = project
    with pytest.raises(SystemExit, match="boe build"):
        cli.main(["--root", str(root), "site"])
