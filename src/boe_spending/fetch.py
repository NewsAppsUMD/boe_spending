"""Download the state's dataset when it has changed."""

import csv
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from .common import RAW_COLUMNS, write_csv

DATASET = "t6vk-rvwe"
SITE = "https://opendata.maryland.gov"
PAGE_SIZE = 25_000
# The API answers 403 to Python's default User-Agent.
HEADERS = {"User-Agent": "boe-spending-pipeline/1.0"}


class FetchError(Exception):
    pass


def http_get(url, attempts=4, opener=urllib.request.urlopen, sleep=time.sleep):
    """GET with backoff on network errors, throttling and server errors."""
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            with opener(request, timeout=60) as response:
                return response.read().decode("utf-8-sig")
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise FetchError(f"{url} answered HTTP {error.code}") from error
            problem = error
        except OSError as error:
            problem = error
        if attempt < attempts:
            sleep(2**attempt)
    raise FetchError(f"{url} failed after {attempts} tries: {problem}")


def resource_url(kind, **params):
    query = urllib.parse.urlencode({f"${k}": v for k, v in params.items()})
    return f"{SITE}/resource/{DATASET}.{kind}?{query}"


def get_metadata(get):
    view = json.loads(get(f"{SITE}/api/views/{DATASET}.json"))
    columns = [c["fieldName"] for c in view["columns"] if not c["fieldName"].startswith(":")]
    if sorted(columns) != sorted(RAW_COLUMNS):
        raise FetchError(f"the state changed its columns: expected {RAW_COLUMNS}, got {columns}")
    updated = datetime.fromtimestamp(view["rowsUpdatedAt"], timezone.utc)
    return {
        "dataset": DATASET,
        "source": f"{SITE}/d/{DATASET}",
        "rows_updated_at": updated.isoformat().replace("+00:00", "Z"),
    }


def get_rows(get, page_size=PAGE_SIZE):
    expected = int(json.loads(get(resource_url("json", select="count(*) as n")))[0]["n"])
    rows = []
    while len(rows) < expected:
        text = get(
            resource_url(
                "csv",
                select=",".join(RAW_COLUMNS),
                order=":id",
                limit=page_size,
                offset=len(rows),
            )
        )
        page = list(csv.DictReader(io.StringIO(text)))
        if not page:
            break
        rows.extend(page)
    if len(rows) != expected:
        raise FetchError(f"expected {expected} rows, downloaded {len(rows)}")
    return rows


def run(paths, force=False, get=http_get):
    """Refresh the raw snapshot. Returns False when the state has nothing new."""
    metadata = get_metadata(get)
    if not force and paths.raw.exists() and paths.metadata.exists():
        saved = json.loads(paths.metadata.read_text())
        if saved["rows_updated_at"] == metadata["rows_updated_at"]:
            return False
    rows = get_rows(get)
    if get_metadata(get) != metadata:
        raise FetchError("the state updated the data during the download; run it again")
    rows.sort(key=lambda r: [r[c] for c in RAW_COLUMNS])  # keeps git diffs readable
    write_csv(paths.raw, rows, RAW_COLUMNS)
    metadata["row_count"] = len(rows)
    paths.metadata.write_text(json.dumps(metadata, indent=2) + "\n")
    return True
