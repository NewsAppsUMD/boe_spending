"""Build the SQLite database from the cleaned file."""

import sqlite_utils

from .common import read_csv

INTEGER = ["fiscal_year", "non_vendor", "name_reviewed", "duplicate", "under_threshold"]


def run(paths, metadata):
    paths.build.mkdir(parents=True, exist_ok=True)
    tmp = paths.database.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite_utils.Database(tmp)

    agencies = read_csv(paths.reference / "agencies.csv")
    db["agencies"].insert_all(
        ({k: a[k] for k in ("slug", "agency_name", "fips_code")} for a in agencies), pk="slug"
    )

    def payments():
        for number, row in enumerate(read_csv(paths.clean), start=1):
            typed = {k: int(row[k]) for k in INTEGER}
            yield {"id": number} | row | typed | {"amount": float(row["amount"])}

    db["payments"].insert_all(
        payments(), pk="id", foreign_keys=[("agency_slug", "agencies", "slug")]
    )
    for column in ("agency_slug", "fiscal_year", "payee_name"):
        db["payments"].create_index([column])
    db["payments"].enable_fts(["payee_name", "purpose"])
    db["metadata"].insert_all({"key": k, "value": str(v)} for k, v in metadata.items())
    db.create_view(
        "agency_year_totals",
        """select agency_name, fiscal_year, count(*) as payments, sum(amount) as total,
             sum(case when non_vendor then 0 else amount end) as vendor_total
           from payments group by agency_name, fiscal_year""",
    )
    db.vacuum()
    db.conn.close()
    tmp.replace(paths.database)
