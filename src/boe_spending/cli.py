"""Command line entry point: uv run boe <step>."""

import argparse
import json
import sys
from pathlib import Path

from . import build, clean, fetch, names, report, site, validate
from .common import Paths, read_csv


def write_report(paths, metadata, warnings, explained, old=None):
    changes = None
    if old is not None:
        agencies = clean.load_agencies(paths.reference / "agencies.csv")
        changes = report.compare(old, report.read_snapshot(paths.raw), agencies)
    text = report.render(metadata, read_csv(paths.clean), warnings, explained, changes)
    paths.build.mkdir(parents=True, exist_ok=True)
    paths.report.write_text(text)
    print(f"Report: {paths.report}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="boe", description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help=argparse.SUPPRESS)
    steps = parser.add_subparsers(dest="step", required=True)
    for step, text in [
        ("all", "run every step"),
        ("fetch", "download the state's data if it has changed"),
        ("clean", "standardize the snapshot"),
        ("validate", "check the snapshot"),
        ("report", "describe changes since an older snapshot"),
        ("build", "build the SQLite database"),
        ("site", "assemble the website in build/site"),
        ("names", "list unreviewed payee names, or apply a reviewed list"),
    ]:
        sub = steps.add_parser(step, help=text)
        if step in ("all", "fetch"):
            sub.add_argument("--force", action="store_true", help="download even if unchanged")
        if step == "report":
            sub.add_argument("--old", type=Path, help="older copy of the state's CSV")
        if step == "names":
            sub.add_argument("--apply", type=Path, metavar="CSV", help="record y/n decisions")
    args = parser.parse_args(argv)
    paths, everything = Paths(args.root), args.step == "all"
    if not paths.reference.is_dir():
        sys.exit(f"boe: {paths.reference} not found; run this from the repository root")

    try:
        old = None
        if everything or args.step == "fetch":
            if everything and paths.raw.exists():
                old = report.read_snapshot(paths.raw)
            updated = fetch.run(paths, force=args.force)
            print("Downloaded the state's update." if updated else "The state has no update.")
        if everything or args.step == "clean":
            print(f"Cleaned {len(clean.run(paths)):,} rows.")
        if args.step == "names":
            if args.apply:
                print(f"Recorded {names.apply_review(paths, args.apply)} names. Run: uv run boe all")
            else:
                out, rows = names.write_review(paths)
                close = sum(bool(r["suggested_name"]) for r in rows)
                print(f"{len(rows):,} unreviewed names, {close:,} with a close match: {out}")
        if everything or args.step in ("validate", "report", "build"):
            metadata = json.loads(paths.metadata.read_text())
            warnings, explained = validate.run(paths, metadata)
            if everything or args.step == "validate":
                print(f"Checks passed with {len(warnings)} warnings to check.")
            if args.step == "validate":
                print("\n".join(f"  {w['text']}" for w in warnings))
            if args.step == "report" and args.old:
                old = report.read_snapshot(args.old)
            if everything or args.step == "report":
                write_report(paths, metadata, warnings, explained, old)
            if everything or args.step == "build":
                build.run(paths, metadata)
                print(f"Database: {paths.database}")
        if args.step == "site":
            print(f"Website: {site.run(paths)}")
    except (
        clean.CleanError,
        fetch.FetchError,
        site.SiteError,
        validate.ValidationError,
        ValueError,
        OSError,
    ) as e:
        sys.exit(f"boe: {e}")
