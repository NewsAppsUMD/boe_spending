"""Paths and CSV helpers shared by the pipeline steps."""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

RAW_COLUMNS = [
    "fiscal_year",
    "agency_name",
    "payee_name",
    "payee_zip",
    "amount",
    "purpose_of_payment_baltimore",
    "mbe",
]


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def raw(self):
        return self.root / "data/raw/spending.csv"

    @property
    def metadata(self):
        return self.root / "data/raw/metadata.json"

    @property
    def clean(self):
        return self.root / "data/processed/spending.csv"

    @property
    def reference(self):
        return self.root / "data/reference"

    @property
    def build(self):
        return self.root / "build"

    @property
    def database(self):
        return self.build / "boe_spending.db"

    @property
    def report(self):
        return self.build / "report.md"


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, columns):
    """Write through a temporary file so a failed run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def money(value):
    """Parse an amount exactly; raise ValueError on anything unusable."""
    try:
        amount = Decimal(value.replace(",", "").replace("$", "").strip())
    except (InvalidOperation, AttributeError):
        raise ValueError(f"not an amount: {value!r}") from None
    if not amount.is_finite():
        raise ValueError(f"not an amount: {value!r}")
    return amount
