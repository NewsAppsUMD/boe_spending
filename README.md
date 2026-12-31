# Contracted Out: Maryland school board spending

Payments of $25,000 or more by Maryland's 24 public school systems, from the state's
[County Board of Education Spending Disclosures](https://opendata.maryland.gov/Education/County-Board-of-Education-Spending-Disclosures/t6vk-rvwe),
cleaned up so payees can be searched and compared. Districts must report these payments under
[Education Article §5-115](https://mgaleg.maryland.gov/mgawebsite/Laws/StatuteText?article=ged&section=5-115&enactments=false).

A project of CNS Maryland, Philip Merrill College of Journalism, University of Maryland.

## Run it

Install [uv](https://docs.astral.sh/uv/), then:

```bash
uv run boe all
```

This downloads the state's data if it has changed, cleans and checks it, and builds:

| File | What it is |
|---|---|
| `data/raw/spending.csv` | The state's data, sorted but otherwise untouched |
| `data/processed/spending.csv` | The cleaned data |
| `build/boe_spending.db` | SQLite database with full-text search |
| `build/report.md` | What changed since the last snapshot, and warnings to check |

Each step also runs alone: `fetch`, `clean`, `validate`, `report`, `build`. To compare with any
older copy of the state's CSV, use `uv run boe report --old FILE`. Run the tests with `uv run pytest`.

[DATA_UPDATE.md](DATA_UPDATE.md) covers updates and reviewing payee names.

## Website and automatic updates

`site/` is a search page in plain HTML, CSS and JavaScript, with nothing to install or compile.
`boe site` packs the cleaned data into one file, `payments.json`, that the page loads and searches in
the visitor's browser. To see it locally:

```bash
uv run boe build
uv run boe site
python3 -m http.server --directory build/site
```

`site/data.js` does the filtering, totals and sorting; `site/app.js` handles the page. With Node.js
installed, test the first with `node --test tests/data.test.mjs`.

For questions the page can't answer, download the SQLite database from the site and query it with SQL.

GitHub Actions runs three workflows:

- **Check for new state data** runs every Monday. If the state has updated the data, it pushes the new
  version to a branch and opens an issue with the change report and a link for opening a pull request.
  Nothing is published until someone merges it.
- **Test** checks every pull request.
- **Publish website** rebuilds the site when `main` changes. This needs Settings → Pages → Source set
  to "GitHub Actions".

## Before you use the numbers

- **Totals are not vendor spending.** Payees include tax agencies, pension systems, insurers and
  payroll transfers. `non_vendor = 1` marks governments, unions, credit unions and similar payees
  listed in `data/reference/non_vendors.csv`. Not every payee has been checked, so some are missing.
  Payroll processors, retirement plans, banks and public utilities are not marked.
- **Years start at different points.** Howard and Montgomery go back to FY2010, Baltimore County
  and Prince George's to FY2012. All districts were required to report starting with FY2019.
- **The state revises old years.** Baltimore County's FY2023 total fell from $1.84 billion to
  $486 million between the September 2025 and April 2026 versions.
- **Not every payee name has been standardized.** `name_reviewed = 0` marks those that haven't, so
  one company may still appear under several names, mostly from FY2023 on.
- **Repeated rows are kept and flagged.** They may be mistakes or separate, identical payments.
  Ask the district before adding or removing them.

## Columns in the cleaned data

| Column | Meaning |
|---|---|
| `fiscal_year` | Year ending June 30 |
| `agency_name`, `agency_slug` | School system |
| `payee_name` | Standardized payee |
| `payee_zip` | Five-digit ZIP; blank if foreign or unusable |
| `amount` | Dollars |
| `purpose`, `mbe` | Purpose and minority business status; required only of Baltimore County |
| `non_vendor` | 1 if the payee is on the non-vendor list |
| `name_reviewed` | 1 if someone has checked the payee's standard name |
| `duplicate` | 1 on second and later copies of an identical row |
| `under_threshold` | 1 if the row is under $25,000 |
| `agency_name_raw`, `payee_name_raw`, `payee_zip_raw` | Values as the state published them |

## Reference tables

These files in `data/reference/` are edited by hand:

- `agencies.csv`: names, FIPS codes and alternate spellings, separated by `|`
- `payee_names.csv`: standard name for each payee, looked up by normalized name
- `payee_conflicts.csv`: names the 2023 review left with two answers; not applied
- `non_vendors.csv`: payees that aren't vendors
- `known_issues.csv`: explanations for warnings, so reports list them separately

`scripts/seed_reference.py` records how the first versions were recovered from git history.
The 2023 working files are in the `archive-2023` tag. `templates/` belongs to the older
[Heroku site](https://md-boe-spending.herokuapp.com), which covers FY2019-2022.
