import json
import re
import shutil
import sqlite3
from pathlib import Path

import pytest

from boe_spending import cli
from test_pipeline import project  # noqa: F401

SITE = Path(__file__).parents[1] / "site"


@pytest.fixture
def built(project):  # noqa: F811
    root, _ = project
    shutil.copytree(SITE, root / "site", ignore=shutil.ignore_patterns("node_modules"))
    component = root / "site/node_modules/datasette-lite/dist"
    component.mkdir(parents=True)
    (component / "datasette-lite.js").write_text("")
    (component / "demo.db").write_text("")
    cli.main(["--root", str(root), "all"])
    cli.main(["--root", str(root), "site"])
    return root / "build/site"


def test_page_is_filled_in_and_files_are_present(built):
    page = (built / "index.html").read_text()
    assert "{{" not in page
    assert "Search 2 payments" in page and 'value="kent-county"' in page
    assert (built / "datasette-lite/datasette-lite.js").exists()
    assert not (built / "datasette-lite/demo.db").exists()
    for link in re.findall(r'(?:href|src)="([^":]+)"', page):
        assert (built / link).exists(), link


def test_example_queries_run_against_the_real_schema(built):
    script = (built / "search.js").read_text().replace("${lastYear}", "2024")
    queries = re.search(r"const QUERIES = \{(.*?)\n\};", script, re.S)[1]
    sql = re.findall(r"`(.*?)`", queries, re.S)
    assert len(sql) == 3
    db = sqlite3.connect(built / "boe_spending.db")
    for query in sql:
        assert db.execute(query).fetchall()
    columns = json.loads(re.search(r"const COLUMNS = (\[.*?\]);", script, re.S)[1])
    db.execute(f"select {', '.join(columns)} from payments")


def test_missing_component_says_how_to_install_it(project):  # noqa: F811
    root, _ = project
    cli.main(["--root", str(root), "all"])
    with pytest.raises(SystemExit, match="npm ci"):
        cli.main(["--root", str(root), "site"])
