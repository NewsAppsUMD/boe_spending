# Updating the data

The state updates the dataset about once a year, usually after counties report the fiscal year
that ended June 30. It also corrects earlier years.

A weekly check opens an issue when there is an update. Open the pull request from the link in that
issue, check out its branch, and work through these steps there. To update without waiting for the
check, start from a new branch.

1. Run `uv run boe all`. If the branch came from the weekly check, it already has the state's new data.
2. Read the report in the issue, or `build/report.md` if you started the update yourself. Look first at rows marked **revised** or **removed**, then at the
   warnings. Check anything surprising with the district or the state Department of Budget and
   Management, which maintains the dataset.
3. Record explanations in `data/reference/known_issues.csv`. The `check` column is
   `missing_year`, `big_change` or `duplicates`. For example:

   ```
   agency_slug,fiscal_year,check,note
   caroline-county,2021,big_change,Explanation and who confirmed it
   ```
4. Review payee names, below.
5. Run `uv run boe all` again, commit `data/`, and merge the pull request.

## Reviewing payee names

`uv run boe names` writes `build/names_review.csv`: payees nobody has checked, largest first, each
with the closest standard name if there is one. Fill in the `decision` column for as many as you like:

- `y` accepts `suggested_name`. You can edit the name first.
- `n` keeps the payee's own name and marks it reviewed.
- Blank leaves it for later.

Then run:

```bash
uv run boe names --apply build/names_review.csv
```

Suggestions are only spelling matches. Similar names can be different companies, so check before accepting.
If a payee is a government, union, tax agency or similar, add its standard name to
`data/reference/non_vendors.csv`.

## If a run stops

- **Changed columns**: the state renamed or added a field. Update `RAW_COLUMNS` in
  `src/boe_spending/common.py` and the code that uses it.
- **Unknown agencies**: add the new spelling to `aliases` in `data/reference/agencies.csv`.
- **Updated during the download**: run it again.
