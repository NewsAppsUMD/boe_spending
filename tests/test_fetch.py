import io
import json
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

from boe_spending import fetch
from boe_spending.common import RAW_COLUMNS, Paths, read_csv


class FakeState:
    """Answers the three kinds of request the pipeline makes."""

    def __init__(self, rows, updated=1_700_000_000, columns=RAW_COLUMNS, count=None):
        self.rows, self.updated, self.columns = rows, updated, columns
        self.count = len(rows) if count is None else count
        self.pages = 0

    def __call__(self, url):
        if "/api/views/" in url:
            return json.dumps(
                {"rowsUpdatedAt": self.updated, "columns": [{"fieldName": c} for c in self.columns]}
            )
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        if "count(*)" in query["$select"]:
            return json.dumps([{"n": str(self.count)}])
        assert query["$order"] == ":id"
        self.pages += 1
        start = int(query["$offset"])
        page = self.rows[start : start + int(query["$limit"])]
        return "\n".join([",".join(RAW_COLUMNS), *(",".join(r) for r in page)])


def rows(n):
    return [("2024", "Kent", f"PAYEE {n - i}", "21620", "30000.00", "", "") for i in range(n)]


def test_downloads_every_page():
    state = FakeState(rows(7))
    assert len(fetch.get_rows(state, page_size=3)) == 7
    assert state.pages == 3


def test_short_download_is_an_error():
    with pytest.raises(fetch.FetchError, match="expected 9 rows, downloaded 7"):
        fetch.get_rows(FakeState(rows(7), count=9), page_size=3)


def test_snapshot_is_sorted_and_second_run_does_nothing(tmp_path):
    paths, state = Paths(tmp_path), FakeState(rows(5))
    assert fetch.run(paths, get=state) is True
    names = [r["payee_name"] for r in read_csv(paths.raw)]
    assert names == sorted(names)
    before = paths.raw.read_bytes(), paths.metadata.read_bytes()
    pages = state.pages
    assert fetch.run(paths, get=state) is False
    assert state.pages == pages
    assert (paths.raw.read_bytes(), paths.metadata.read_bytes()) == before
    state.updated += 1
    assert fetch.run(paths, get=state) is True


def test_changed_columns_stop_the_run_and_keep_the_old_snapshot(tmp_path):
    paths = Paths(tmp_path)
    fetch.run(paths, get=FakeState(rows(2)))
    before = paths.raw.read_bytes()
    with pytest.raises(fetch.FetchError, match="changed its columns"):
        fetch.run(paths, get=FakeState(rows(3), updated=1, columns=[*RAW_COLUMNS, "extra"]))
    assert paths.raw.read_bytes() == before


def http_error(code):
    return urllib.error.HTTPError("https://example.test", code, "", {}, None)


def test_forbidden_fails_at_once():
    calls = []

    def opener(request, timeout):
        calls.append(request)
        raise http_error(403)

    with pytest.raises(fetch.FetchError, match="403"):
        fetch.http_get("https://example.test", opener=opener, sleep=lambda s: None)
    assert len(calls) == 1
    assert "Python-urllib" not in calls[0].get_header("User-agent")


def test_server_errors_are_retried():
    answers = [http_error(503), TimeoutError("slow"), io.BytesIO(b"ok")]

    def opener(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert fetch.http_get("https://example.test", opener=opener, sleep=lambda s: None) == "ok"
