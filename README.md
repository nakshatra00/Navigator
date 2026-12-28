# Direct-plan mutual fund NAV and expense database

For the **shared office site**, start with [Windows setup and daily commands](README-CMD.md). Use a verified transfer folder to keep the populated database. The local pilot instructions below are for development and historical reference.

A manually operated SQLite data pilot for Indian mutual funds, covering **16 October–15 November 2026, inclusive**, with resumable NAV and TER history backfills across the identifiable Direct-plan fund universe. It contains identifiable Direct Growth, Direct IDCW, and other explicitly published Direct variants, together with available expense disclosures, official classifications, and structures for custom categories and peer sets.

The app reads AMFI data from **`data/amfi.sqlite`** and keeps your own work (peer sets, snapshots, anchor dates, custom classifications) in **`data/workspace.sqlite`**. See **Complete AMFI database**. Sections below that mention `data/nav.sqlite`, `init`, `collect`, `ingest`, `report` or `validate` describe the earlier database, which is used only in a folder without `data/amfi.sqlite`. The Vue frontend and FastAPI service operate locally. No scheduler, cloud service, or paid subscription has been installed.

> **GitHub / ZIP users:** The repository archive contains source code, not the local database, downloaded source reports, generated reports, peer sets, saved snapshots or anchor dates. The counts below describe the original populated workspace and are not included data. Follow **Set up a fresh checkout** to create an empty database and collect recent data.

## Set up a fresh checkout

These commands assume Windows PowerShell, Python 3.11 or newer, Node.js 20.19+ or 22.12+, and pnpm are installed. Open PowerShell in the extracted project folder (or cloned repository), then run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend build
.\navdb.ps1 init
.\navdb.ps1 update
.\navdb.ps1 serve
```

Open [http://127.0.0.1:9000](http://127.0.0.1:9000) and keep the server window open. `update` requires an internet connection and imports currently available observations for the last 14 calendar days; it does not recreate the full historical database or peer sets. Create peer sets in the app. To use the existing populated workspace on another computer, transfer a separately created SQLite backup and its matching `data/raw/` source files through an appropriate private channel; do not commit them to GitHub. See **Backup and recovery** for the backup procedure. Data collection and completeness limitations still apply.

## Start the app

1. Open PowerShell and run:

   ```powershell
   Set-Location 'C:\path\to\Navigator'
   .\navdb.ps1 serve
   ```

2. When you see `NAV workspace: http://127.0.0.1:9000`, open [the NAV workspace](http://127.0.0.1:9000/) in your browser. Keep the PowerShell window open while using the app.
3. To stop the server, return to PowerShell and press **Ctrl+C**. To restart it, stop it and run `.\navdb.ps1 serve` again from the project folder.

If the page does not open, confirm that the server window is still running and that port 9000 is not already in use. On a new computer, install Python 3.11+, create a virtual environment, run `pip install -e ".[test]"`, and build the frontend with `pnpm install` and `pnpm build` in the `frontend` folder. Starting the app does not download new NAV or TER data; see **Manually update NAV and TER** below for that separate command.

## Complete AMFI database

`data/amfi.sqlite` holds every plan and option AMFI publishes (Direct and Regular; Growth, IDCW and Bonus): NAVs from April 2006 and TERs from 2018. The app shows the Direct plans from it.

```powershell
.\navdb.ps1 amfi-build    # load every saved AMFI file; files already loaded are skipped
.\navdb.ps1 update        # the same as Update Latest in the app: download the newest files and record the run in its history
.\navdb.ps1 amfi-update   # download the newest NAVs, TERs and scheme list, reaching back to the last day held
.\navdb.ps1 amfi-check    # look for gaps and inconsistencies
```

- **Your work is separate.** `amfi.sqlite` can be rebuilt from `data/raw/` at any time. `workspace.sqlite` cannot, so back it up: `.\navdb.ps1 backup <new file>`. The first time the app opens it copies saved work from `data/nav.sqlite`, which it only reads. Fund ids changed; `legacy_fund` maps the old ones.
- **Updates.** Each record in `workspace.sqlite` keeps an AMFI code, so it stays with its fund if an update regroups schemes. An update is saved in single transactions, and the app stays usable while one runs. If a crash leaves `data/amfi.lock` or `data/manual_update.lock`, check that no update is running, then delete it.
- **Codes.** NAVs use the AMFI code, one per plan and option (`series`). AMFI's TER files use a different scheme code, or before 2023 only a name (`ter_scheme`). `ter_link` joins each of those to a scheme and records how: `exact`, `inferred` (a rename AMFI does not state, accepted on evidence) or `unlinked` (kept, never guessed).
- **Names that move.** If a fund takes a name another live fund already uses, its scheme code decides, or the NAVs do. If neither can, the TER is kept as `unlinked` with the reason `held for review` and listed under Data quality.
- **Growth to Growth.** `series.main = 1` marks the one Growth code to use for each scheme and plan. Use `v_series` for the list and `v_series_ter` for the TER that applies to a code.
- **Link test.** The return gap between Direct and Regular NAVs should equal their TER gap. `ter_check` stores the result for each link.
- **Nothing is dropped silently.** See `nav_revision`, `nav_reject`, `ter_conflict`, `ter_reject` and `ter_skip`.

## Actual imported results

This section is regenerated from SQLite by `report` and `ingest`. Counts are observations, not estimates. A fund is an underlying published scheme; a NAV series is a separately reported option/variant.

<!-- BEGIN ACTUAL RESULTS -->

| Measure | Actual |
|---|---:|
| amcs | 68 |
| funds | 7,761 |
| nav_series | 10,206 |
| nav_observations | 12,208,552 |
| expense_disclosures | 2,221,424 |
| categories | 17 |
| subcategories | 104 |
| peer_sets | 2 |

Funds with expense data: **2,032 / 7,761**. This means at least one disclosure, not complete daily coverage.
NAV dates: **2013-01-01–2026-11-16**; expense dates: **2018-04-06–2026-11-16**.
Distinct published NAV dates: 5068; expense dates: 3090.
Growth series: 4,383; IDCW series: 5,046; other published variants: 777.

Funds without mapped expense data:

- 360 ONE Dynamic Bond Fund
- 360 ONE LIQUID FUND
- Aditya Birla SUn Life Fixed Term Plan - Series OF (1151 days
- Aditya Birla Sun Life 5 Star Multi Manager FoF Scheme
- Aditya Birla Sun Life 5 Star Multi Manager FoF Scheme
- Aditya Birla Sun Life Asset Allocation - Aggressive Plan
- Aditya Birla Sun Life Asset Allocation - Aggressive Plan
- Aditya Birla Sun Life Asset Allocation - Moderate Plan
- Aditya Birla Sun Life Asset Allocation - Moderate Plan
- Aditya Birla Sun Life Asset Allocation-Conservative Plan
- Aditya Birla Sun Life Asset Allocation-Conservative Plan
- Aditya Birla Sun Life Banking & PSU Debt Fund
- Aditya Birla Sun Life Banking & PSU Debt Fund - Monthly Dividend
- Aditya Birla Sun Life Banking & PSU Debt Fund - Weekly Dividend
- Aditya Birla Sun Life Buy India Fund
- Aditya Birla Sun Life Buy India Fund
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 16
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 17
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 18
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 19
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 20
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 21
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 23
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 25
- Aditya Birla Sun Life Capital Protection Oriented Fund - Series 26
- Aditya Birla Sun Life Commodity Equities Fund - Global Agri Plan
- Aditya Birla Sun Life Commodity Equities Fund - Global Agri Plan
- Aditya Birla Sun Life Constant Maturity 10 Year Gilt Fund
- Aditya Birla Sun Life Constant Maturity 10 Year Gilt Fund - Quarterly Dividend
- Aditya Birla Sun Life Credit Risk Fund- Segregated Portfolio 1
- Showing 30 of 5,729; see `reports/ter_missing_funds.csv` for the full list.

Open issue counts (issues may represent a series, fund, or source/date; they are not all missing funds):

- `historical_ter_invalid`: 55
- `historical_ter_unmapped`: 100,707
- `invalid_published_scheme_code`: 66
- `multiple_growth_variants`: 33
- `nav_value_invalid`: 32,691
- `plan_ambiguous`: 123,244
- `provisional_fund_identity`: 5,868
- `published_zero_nav`: 84,429
- `ter_conflict`: 3
- `ter_fund_unmatched`: 719

Integrity, date, relationship and source-hash verification: **PASS**. See `reports/validation.json`.

<!-- END ACTUAL RESULTS -->

Inspect `reports/fund_coverage.csv`, `reports/series_coverage.csv`, and `reports/calendar_coverage.csv` for the actual coverage of each fund/series/date. The presence of any expense data for a fund does **not** imply all 31 dates are covered. Coverage describes the retrieved sources, not an independently certified complete industry census.

## Quick start on this computer

Run these commands in PowerShell from the project directory:

```powershell
Set-Location 'C:\path\to\Navigator'
.\navdb.ps1 validate
.\navdb.ps1 test
.\navdb.ps1 report
.\navdb.ps1 list funds --search 'HDFC'
.\navdb.ps1 list categories
.\navdb.ps1 list subcategories
.\navdb.ps1 export nav reports/nav_export.csv --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 export expenses reports/expense_export.csv --start 2026-10-16 --end 2026-11-15
```

The launcher uses the project `.venv` when available, an installed Python, or this computer's Codex bundled Python. `NAVDB_PYTHON` can specify an executable explicitly. FastAPI and Uvicorn are required for the web service; XLSX parsing uses Python's ZIP/XML support and does not require Excel.

### Manually update NAV and TER

No scheduler runs automatically. To retrieve currently available AMFI values yourself, open PowerShell in this project directory and run:

```powershell
Set-Location 'C:\path\to\Navigator'
.\navdb.ps1 update
```

The command uses the current date in India and rechecks the preceding 13 calendar days (14 inclusive). It downloads fresh latest and historical NAV reports and fresh monthly TER exports; it does not reuse a stale monthly file. It accepts only identifiable Direct plans and archives each run separately in `data/raw/manual_updates/`. A run report with source URLs, counts, errors, and latest accepted NAV and matched TER dates is written to `reports/manual_updates/`; its path and status appear in the output. `finished` means the source requests and imports completed, not that every fund has published the requested end date. Some funds publish late and no holiday values are fabricated. After an update, press Refresh view or reload the application; the dashboard shows the last days for which nearly every fund has a NAV and a TER, and the trailing 31-day NAV coverage. Returns defaults to that NAV date, which stays on the last business day over weekends and holidays. Existing saved snapshots are unchanged.

If the computer was offline longer than the lookback, use explicit date windows of at most 90 days and repeat for any remaining gaps:

```powershell
.\navdb.ps1 update --start 2026-10-01 --end 2026-10-31
```

A partial or failed run exits non-zero and its report lists failed sources; rerun the same dates once the problem is resolved. Repeated imports do not duplicate accepted NAV keys or identical TER disclosures. Conflicting published values are retained and flagged rather than silently replaced. Only run one update at a time. If a forced termination leaves `data/manual_update.lock`, first verify that no update is running; then remove that lock and rerun. Use `.\navdb.ps1 validate` to check the database and archived source hashes, or `.\navdb.ps1 report` to regenerate the full coverage files; both can take time on the historical database.

Data sources: [AMFI latest NAV text](https://portal.amfiindia.com/spages/NAVAll.txt), [AMFI historical NAV download](https://www.amfiindia.com/net-asset-value/nav-download), and [AMFI TER disclosures](https://www.amfiindia.com/ter-of-mf-schemes). Source snapshots, request URLs, hashes and source rows are stored locally. These are manual downloads, and source availability, schemas and reporting can change.

The archived August 2026 AMFI TER workbook records successive old and new names against the same scheme codes for several Medium to Long and other funds. The importer recognizes the explicitly checked transitions in `navdb.backfill_ter_universe` only when the scheme code resolves uniquely; other shared codes or unverified names remain unresolved. Their historical disclosures can be safely reprocessed from existing files with `python -m navdb.backfill_amfi_renames` using an environment where the package is installed (or with `$env:PYTHONPATH='src'` before invoking the project Python). Results and remaining unmapped rows are recorded in `reports/amfi_rename_ter_backfill.json`. Evidence includes the archived August 2026, November 2025, and June 2025 AMFI workbooks and DSP’s official scheme-comparison disclosure; the actual observation and source row remain attached to every disclosure. This does not create rates for unpublished dates or guarantee uninterrupted TER coverage.

### Open the local frontend

```powershell
.\navdb.ps1 serve
```

Open **http://127.0.0.1:9000** in a browser. Keep the terminal running while using the app; press Ctrl+C to stop it. The app binds to the local machine only. If setting up elsewhere, create a virtual environment and install the project with `pip install -e ".[test]"`; build the Vue frontend with `pnpm install` and `pnpm build` inside `frontend`.

Open **Returns** and choose a peer set from the page title. You can also open Returns from a peer-set page. Results calculate by themselves whenever you change the peer set, the **As of** date or the dates in use. Switch between **Net** and **Gross** beside the date. FYTD uses 31 March and QTD uses the prior quarter-end as anchors. Periods of up to one year use simple annualisation: `((end NAV / start NAV) - 1) × 365 / actual calendar days × 100`. Longer periods are compounded: `((end NAV / start NAV) ^ (365 / actual calendar days) - 1) × 100`. The requested dates decide which one applies, so every fund in a comparison uses the same method and 1Y stays simple even when a NAV is carried forward. This applies to Returns, Returns history, Download NAV and their exports. A published NAV up to seven calendar days before a requested date is eligible. For each anchor and selected return basis, rank eligible members by return from highest to lowest. Q1, Q2 and Q3 are the returns at positions `round-half-up(N/4)`, `round-half-up(N/2)` and `round-half-up(3N/4)`, respectively, clamped to rank 1 when necessary. With 13 funds the cutoff positions are 3, 7 and 10; with four they are 1, 2 and 3. Q2 is this rank-based cutoff and need not equal the conventional interpolated median. Tied returns share competition rank (one plus the number of strictly greater returns), and a tie can cross a cutoff without changing its return. Q4 is the lowest eligible fund return, at rank N. Differences are fund return minus cutoff in percentage points; the screen switches between net and estimated gross annualised ranks and gaps. At least two valid returns are needed for thresholds. Results show actual NAV dates, values, day counts, and unavailable values explicitly. All 168 requested universe-wide NAV report windows have been processed; coverage can still be incomplete for individual series because ambiguous, invalid or absent source records are not accepted. See `reports/universe_nav_backfill.json`.

The **Your fund** card shows the first Aditya Birla fund in the peer set for the selected period and net/gross basis: its rank, return and gap to Q1, plus the gap to Q2 and Q3 when it is below them. Click a column heading to sort the returns table; click again to reverse the order. In **All periods** view, click a period heading to sort by that period. Sorting uses unrounded values, puts unavailable values last, and is reflected in CSV exports. The fund rows show the latest stored Direct Growth NAV and plan-scoped TER on or before the return date; a disclosure more than seven calendar days old is flagged, not assumed to be missing. Select any table value for its NAV inputs, annualisation, average TER, gross estimate, and (for gap cells) ranked cutoff calculation. Saved snapshots retain their stored values; live freshness dates are not attached to them. Press the left and right arrow keys to change the period and up and down to move through the funds; Enter opens the fund. **Export to Excel** saves the funds, period and columns shown, with AMFI codes, NAV dates and unrounded values; its second sheet has the dates and quartile cutoffs. Use the **More** menu on Returns to choose columns, open or save a snapshot, export CSV, choose the membership date and manage funds.

Returns history and rolling charts show optional Q1, Q2 and Q3 lines for metrics on the same basis used to rank funds: annualised returns. These lines include all eligible peer funds, regardless of which fund lines are selected. Q2 is the configured rank-based cutoff, not necessarily the interpolated statistical median.

The preset choices include **1D, 1W, 2W, 1M, 2M, 3M and 6M**, as well as FYTD, QTD and longer periods. For 1D comparisons, the application compares the latest eligible end NAV with the preceding published NAV (within seven calendar days), including when the requested end date is a weekend or holiday. Annualisation uses the actual days between those NAVs. For 1W and 2W the requested anchors are 7 and 14 calendar days before the end date; month anchors use calendar months with month-end clamping. Each fund uses its own eligible published NAVs on or before those anchors. A missing or zero NAV leaves the return unavailable. The rolling view supports the same short periods; fixed-anchor history treats a chosen preset as a single fixed date across the history.

By default, Returns calculates every standard period (FYTD, QTD, 1D, 1W, 2W, 1M, 2M, 3M, 6M, 1Y, 3Y and 5Y). Use **+ Date** on Returns to add a custom date or a saved one. In the same menu, **Choose periods and saved dates** lets you choose standard periods and create named fixed dates. Named dates are stored in the SQLite `anchor_dates` table; archive and restore them without altering historical snapshots. After you change the selection, your chosen set of anchors is saved in this browser on this computer. Existing selected named dates are retained when moving to the all-standard-period default. Returns shows one period at a time: choose a period tab to change it, or **All periods** for the side-by-side view. Saved comparisons retain their original anchor names and dates even if a named date is later edited or archived. A maximum of 20 anchors can be calculated at once.

The Returns comparison also lets you select either the members active on the return date or members active on a separately chosen membership date (the default). A fixed membership date lets you compare today's peer set on an earlier date without changing its recorded membership history. Saved comparison snapshots retain their membership choice and the constituent funds; earlier snapshots without a fixed date retain their original return-date membership behavior.

To edit a peer set, select it on Returns and choose **Manage funds** in the **More** menu. Use **Add funds** to search and add members, or **Remove** beside a member to choose the first date it is excluded. The **Membership dates** tab lets you edit an interval or restore a member by clearing its end date, subject to the no-overlap rule. Removing a member preserves its previous membership and does not delete its NAV or TER data. Saved snapshots retain their original members; recalculate live comparisons to use changes. When using historical membership dates, members removed later can still appear.

**Download NAV** in the top navigation saves NAVs to Excel or CSV. **Point to point** has one row per fund: AMFI code, ISIN, the NAV and its date at both ends, the return and the annualised return. Each NAV is the latest published in the seven days up to the chosen date. **Daily history** has one row per published NAV date and one column per fund, with AMFI codes and ISINs on top; missing NAVs stay blank. Start from a peer set, untick funds, or add any fund by name or AMFI code. Excel files are written in the browser and need no internet. They keep dates, NAVs and AMFI codes as dates and numbers.

On the peer-set page, **Download** saves the funds or the membership dates as shown, to Excel or CSV. **NAV history** there exports a CSV for a chosen date range. Its columns are funds, with ISIN and AMFI code on separate header rows, and its rows are published NAV dates. Choose a fixed membership date to include the same funds throughout, or historical membership to include observations only while each fund belonged to the set. Missing NAVs stay blank; no values are carried forward. A missing or conflicting ISIN is blank, as are NAVs for funds without a selected representative Direct Growth series. The date range can precede the saved membership when a fixed membership is chosen.

For movement over time, open **Returns history** in the top navigation. Choose the peer set from the page title and a view from the tabs: **Rolling** (opens on 1Y), **Since a date** and **Daily change**. The chart, the **Your fund** card and the fund list update by themselves. The card shows your fund on the last date: its rank, return and gap to Q1, the gap to Q2 and Q3 when it is below them, its average rank over the days shown, and on how many of them it was at or above Q1. The page opens with your fund and the Q1 and Q2 lines, over a grey area from the lowest to the highest fund each day; tick funds or lines in the list to change that. If the peer set has no Aditya Birla fund, it opens with the three leading funds. The heading of the chart chooses what to show: annualised or actual period return, rank, gaps to Q1–Q4, or average TER. The last five years load at once and the chart opens on the last one. To change the dates, drag across the chart to zoom, hold Ctrl and turn the mouse wheel, or hold Shift and drag to move along; use **Zoom in**, **Zoom out** and **Back**; drag the strip under the chart; type the dates above it; or choose 3M to All. Double-click for the first view. This calculates nothing again. Click a day to pin it: pointing at another day then also shows the change since the pinned one. **Your fund against its peers**, under the chart, shows the rank of your fund over the quartile bands, or its gap to Q1, Q2 or one fund, on the same dates. **Save picture** saves both graphs as a PNG. **Load earlier years**, or an earlier first date, adds older days. **Daily change** plots the actual 1D NAV return; it uses the latest eligible NAV and its previous published NAV, and weekends and holidays repeat the last available change rather than inventing NAVs. **Since a date** keeps one start date, standard, saved or chosen, and loads every day since. Standard start dates are resolved once against the last date shown and stay fixed across the history. Long ranges load a year at a time with progress; the interface permits up to 10,000 days. **Export to Excel** saves every fund in the peer set and the quartile cutoffs for the dates on the chart. In **More**, choose whether to apply today's peer set (the default) or the members on another date to every date, or use the members active on each date. Retrospective membership does not alter membership dates and does not imply the fund belonged to the set in the past. Rank and quartile calculations include the full applicable peer set even when some funds are hidden. Open **Daily table** under the chart for the values of the funds shown, newest first. Every date uses the same seven-day NAV lookup and TER rules as the comparison; hover table values for actual NAV dates and data warnings. Missing data and inactive members display as unavailable. The history is calculated from the current database and is not a saved snapshot; later data or membership corrections can change it.

Use the **Rolling** view for daily moving-window comparisons. Select 1 or 2 weeks, 1, 2, 3 or 6 months, 1, 3 or 5 years, or a custom number of calendar days. The cards above show your fund in the six common periods; click one to open it. Only dates on which a fund in the peer set published a NAV are listed, so weekends and holidays are not repeated. Each row is an end date with its own requested rolling start; month and year boundaries use calendar arithmetic with month-end clamping. The latest eligible Direct Growth NAV within seven days of each boundary supplies the actual start/end dates. Every rolling window ranks funds on annualised returns. For 1Y that is the return scaled to 365 days, so funds whose NAV dates differ by a day or two are compared fairly; **Actual return** in the chart heading shows it unscaled. The summary under the chart gives each fund's average, lowest and highest rolling return, the share of negative ones, its average rank, the share of days in each quartile and the share on which your fund was ahead, for the dates shown. Click a heading to sort. It counts only days on which the fund published a NAV, as do the average rank and the days at or above Q1. **Download rolling returns** saves several periods for one range of dates in one Excel file: a summary, a sheet of daily values for each period, and the details of the method. Ranks and quartile gaps use annualised returns, compounded for windows longer than one year; calendar-weighted TER rules remain the same. Choose a fixed membership date or membership active on each end date; quartiles use the return at the corresponding ranked cutoff, across all eligible members, independent of which lines are visible. The table and CSV include requested start dates; hover cells or use chart tooltips for the actual NAV dates and warnings. The daily calculation is on demand, not a stored snapshot, and may leave gross or net values unavailable where source data is missing. Long ranges load in batches; each backend batch reuses NAV and TER observations for the peer set.

Select any value in the daily table to check that fund and date. The window shows the requested window, actual NAV dates and source values, actual day count, the net period formula and TER-adjusted period formula when available. The browser independently checks those arithmetic results against the returned values; missing NAV or TER remains unavailable, and a mismatch is flagged. This checks arithmetic, not the authenticity or completeness of the source disclosures. Details are rounded for display, while the check uses unrounded values.

Use **Export CSV** beside a table to download the rows and columns currently displayed. The comparison export follows the selected anchor view and net/gross basis; the history export, in **More**, follows what the chart shows and the ticked funds, oldest day first. The fund library exports every matching fund, and Data quality up to 3,000 rows of the chosen check. **Data** in the top bar has the updates, the data-quality checks and the classifications. Exports preserve display formatting and include a UTF-8 byte-order mark for Excel; use the existing NAV and TER exports for source-precision observations.

On the history chart, hover or tap to inspect a date, or focus the graph and use the arrow keys. Tooltips show the selected funds and their values; for quartile gaps they also show the fund's annualised return, the applicable cutoff rank and the return at that rank. Gaps are computed using unrounded returns, so subtracting the rounded tooltip values can differ by 0.01 percentage points. The tooltip shows up to five selected funds; select fewer funds to inspect others.

The chart's scale fits the values shown; tick **Start the scale at zero** in **More** to include zero. Shaded chart regions indicate dates with no active peer members. When using historical memberships, the chart can have gaps before the recorded start of the peer set; select a fixed membership date to compare the same cohort retrospectively. Tooltips include both actual NAV dates and values. The rolling start moves daily, so a return can change even on a date when the end NAV remains unchanged.

**Estimated gross annualised return** puts back the Direct-plan total TER that is taken from the NAV every day. The growth of the NAV is multiplied by `e ^ (average TER × actual NAV days / 365)`, where the average TER is weighted by calendar days, and is then annualised like the net return. Weight each rate over calendar days after the actual starting NAV date through and including the actual ending NAV date. Each disclosure is carried forward from its observation date until the next disclosure; an observation on the start NAV date can establish the first rate. The gross result is unavailable if the first covered day has no preceding disclosure, or if different rates conflict on a relevant date. Carry-forward beyond seven days is flagged because a source report or disclosure may be missing. This is an estimate, not an exact reconstruction of gross investment performance: disclosure dates do not prove effective dates and the composition/definition of published total TER may change over time. No missing TER is treated as zero. The horizontal table shows net returns followed by TER-adjusted gross returns, with actual-period returns to the left of annualised returns for each, followed by ranks and distances to Q1–Q4. Gross is the default basis for ranks, quartile gaps and the fund summary; use the Net toggle to change it. Actual-period gross is the same growth, not annualised. Snapshots saved before 28 December 2026 added the TER instead and keep their stored values. The net/gross toggle selects separate annualised ranks and gaps. Cell tooltips show actual NAV dates, average TER and warnings. Red/green backgrounds show relative performance for return and rank columns; gap cells show the sign of the difference. These colours do not change the numeric values.

**Save snapshot** preserves the comparison membership, dates, actual NAV values, source hashes, thresholds and calculation version. The existing expense tables and versioned snapshot JSON accommodate these inputs and results; no schema migration is needed. The new snapshots also retain the TER intervals, source rows and hashes. If NAV, TER or membership inputs change before saving, recalculate. Previously saved snapshots remain unchanged and keep their original calculation method; missing Q4 values in older snapshots remain unavailable. Actual-period results may be derived from stored NAV inputs and TER. Recalculate to save results under the current method. Historical peer membership is evaluated on the selected end date; earlier NAV values can be used regardless of when the member joined.

### Portable Python setup

Python **3.11 or newer**, with SQLite and HTTPS support, is required. From the project directory:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
python -m navdb --help
python -m navdb validate
python -m unittest discover -s tests -v
```

An optional `pip install -e .` exposes the `navdb` command. Network access is required only for `collect`. Reading, importing saved sources, reporting, classification management, and tests run locally.

## Reproduce the pilot

The delivered database is already populated. These commands safely reuse the archived snapshots and repeat the import:

```powershell
.\navdb.ps1 init --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 collect --kind all --fallbacks --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 ingest --kind all --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 validate
.\navdb.ps1 report
```

`collect` downloads missing files; it reuses existing complete snapshots. It does not overwrite a successfully archived report. Downloads use a temporary `.part` file, bounded retries, and content checks. A content hash mismatch on an archived path stops that import rather than silently changing source history. Use a new root to capture a separate pilot/snapshot instead of modifying original files.


The universe-wide TER backfill processed all 105 available indexed AMFI monthly reports from 2018 through 15 November 2026; downloading every listed report does not establish complete TER coverage. Original reports are in `data/raw/universe_ter_history/`; per-month counts, unmatched rows, conflicts, failures and progress are in `reports/universe_ter_backfill.json`. The AMFI month indexes retrieved for this period do not list February or March 2018. The importer uses a uniquely mapped official scheme code plus a matching exact fund name or a documented historical alias; it rejects codes shared by different source names unless every name is a specifically verified alias for that same scheme. If a usable code is unavailable, it requires a unique exact name or uniquely established historical NAV alias with no known code conflict. It never uses fuzzy matching. Published zero and missing TER remain distinct, plan scope and components are preserved, and differing same-day disclosures remain flagged. Missing or ambiguous historical matches are not filled by another fund.

To resume the manual job after interruption, run from the project directory:

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'src')
.\.venv\Scripts\python.exe -m navdb.backfill_ter_universe
.\navdb.ps1 report
```

SBI Mutual Fund identifies SBI Banking & PSU Fund as the former name of SBI Banking & PSU Debt Fund in its [October 2026 factsheet](https://www.sbimf.com/docs/default-source/scheme-factsheets/all-sbimf-schemes-factsheet-october-2026.pdf). The importer recognizes these two exact names for official scheme code `SBIM/O/D/BPF/09/10/0034`, including reports where both names appear. Other conflicting names remain excluded. Archived SBI rows can be reprocessed idempotently using `$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m navdb.backfill_sbi_ter`; results are in `reports/sbi_ter_rename_backfill.json`.

Aditya Birla Sun Life Gilt Fund was previously named Aditya Birla Sun Life Government Securities Fund, as confirmed in its [statement of additional information](https://mutualfund.adityabirlacapital.com/-/media/bsl/files/resources/forms/statementofadditionalinformation/statement_of_additional_information-301026.pdf). The two verified names are matched to official scheme code `ABSL/O/D/GIL/99/10/0011`, with conflicts still rejected. To reprocess archived reports idempotently, run `$env:PYTHONPATH="src"; .\.venv\Scripts\python.exe -m navdb.backfill_absl_gilt_ter`; see `reports/absl_gilt_ter_rename_backfill.json`.

Run only one instance at a time. `reports/ter_coverage_by_fund.csv` reports first and last disclosed dates and counts; those endpoints do not imply complete daily coverage. `data/backups/pre_universe_ter_backfill_2026-11-16.sqlite` is the pre-import backup. No daily schedule has been configured.

The four selected Banking & PSU Direct plans also have AMFI historical monthly expense exports, stored under `data/raw/ter_history_banking/`. `reports/banking_ter_backfill.json` lists available report downloads, failures, and the observed date range for each fund. Retrieve or safely rerun the targeted importer from PowerShell using `$env:PYTHONPATH = (Join-Path $PWD 'src')` followed by `.\.venv\Scripts\python.exe -m navdb.backfill_ter`; it reuses verified files and does not replace existing disclosures. Historical scheme names are matched only within the official AMC export using documented exact aliases, including the IDFC-to-Bandhan rename. All 420 reports listed for the targeted funds and indexed months were retrieved; February and March 2018 were absent from the retrieved AMFI month indexes. The earliest mapped disclosure for each fund is 5 June 2018. Historical data before the first available disclosure cannot support a gross calculation. Different published total TER definitions are retained, so comparisons spanning a definition change need care.

The universe-wide Direct-plan NAV backfill processes official open-ended, closed-ended and interval reports from 1 January 2013 through 15 October 2026, working backwards in 90-day windows. All 168 requested reports have been processed without download failures: see `reports/universe_nav_backfill.json` for completed windows, exclusions and status; `data/raw/universe_nav_history/` contains the original compressed reports. It accepts identifiable Direct plans only and keeps ambiguous rows as issues. The earlier four-fund and pilot records remain in place. The process can be resumed after interruption by running these PowerShell commands from the project directory:

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'src')
.\.venv\Scripts\python.exe -m navdb.backfill_universe
.\navdb.ps1 report
```

Only run one backfill process at a time. Check the status before using the history as complete; a successfully downloaded report can still contain excluded or unavailable records. `data/backups/pre_universe_backfill_2026-11-16.sqlite` is the pre-backfill SQLite backup. The job is manual; no daily schedule has been set up.

The four selected Banking & PSU series were additionally backfilled from 2013 through 15 October 2026. `reports/banking_backfill.json` records the official 90-day request windows, earliest/latest observations, failures, and conflicts; `reports/banking_verification.json` records source-row reconciliation. Original AMFI reports are retained as gzip files under `data/raw/banking_history/`. The third-party discovery files supply inception hints only; accepted NAV values come from the official AMFI reports.

To reconstruct into a separate database without touching the supplied database, copy `data/raw` into a new root's `data/raw`, then run:

```powershell
.\navdb.ps1 --root 'C:\path\to\another-pilot' init --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 --root 'C:\path\to\another-pilot' ingest --kind all --start 2026-10-16 --end 2026-11-15
```

Each database has one configured window. A different window requires a separate root. Commands accept explicit dates, with a maximum 90-day pilot window; the targeted AMC fallback URLs are specifically for this October/November 2026 pilot. Missing sources or partial imports appear in `data_issues` and `ingestion_runs`. Check their status and `reports/import_summary.json`; a completed process alone does not establish complete source coverage.

## Project files

```text
data/
  amfi.sqlite                   All AMFI NAV and TER data
  workspace.sqlite              Peer sets, snapshots, anchor dates, classifications
  nav.sqlite                    Earlier database, no longer used by the app
  raw/                          Original downloaded source bytes
    manifest.json               URLs, parameters, timestamps, SHA-256 hashes
src/navdb/
  schema.sql                    Tables, constraints, triggers, and SQL views
  core.py                       Connections, schema upgrades, exact values, provenance
  parsers.py                    Current/legacy NAV and XLSX readers
  collect.py                    Manual collection and source inventory
  ingest.py                     Direct filtering, identity mapping, NAV/TER ingestion
  reporting.py                  Coverage, integrity verification, README results
  cli.py                        User commands
tests/test_navdb.py              Temporary-database tests
reports/
  coverage.md / coverage.json    Generated actual counts and limitations
  validation.json               Latest integrity and lineage checks
  import_summary.json           Import runs, counters, and failures
  unresolved_records.csv        Issue records, including resolved audit history
  fund_coverage.csv              Per-fund NAV range/count and expense count
  series_coverage.csv            Per-series date range and count
  ter_missing_funds.csv          Funds without any mapped expense disclosure
  growth_representative_review.csv  Funds requiring a Growth-series choice
  nav_dates.csv / ter_dates.csv  Actual publication counts by date
  calendar_coverage.csv          Every requested calendar date, including zero counts
navdb.ps1                       PowerShell launcher
  pyproject.toml                  Package metadata and FastAPI dependencies
README.md                       This handover
```

## Sources and methodology

### Official NAV sources

- [AMFI NAV downloads](https://www.amfiindia.com/net-asset-value/nav-download).
- [Current complete NAV report](https://portal.amfiindia.com/spages/NAVAll.txt), used for metadata and identifier context, **not** to insert out-of-window NAVs.
- [Historical open-ended report for this pilot](https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?tp=1&frmdt=16-Oct-2026&todt=15-Nov-2026). Equivalent requests use `tp=2` for closed-ended and `tp=3` for interval schemes. AMFI documents a 90-day historical-download window.

Historical files determine which series existed in the requested month. Current active-fund membership alone does not determine the imported universe. The parser supports distinct current/historical column order and older six-column reports. It tracks the AMC and category section surrounding each row, including category boundaries where AMFI does not repeat the AMC name.

### Direct identification and underlying fund identity

1. Prefer an explicit Direct Plan field. If absent in older records, require a bounded `Direct` token in the published series name.
2. Exclude Regular plans. Conflicting current/historical labels, absent plan evidence, and unmappable rows go to the issue report. ETFs are not automatically labeled Direct.
3. Group options using the **explicit parent Scheme Name and AMC published in the current AMFI metadata**, linked to historical rows by AMFI series code. Distinct AMC/parent labels remain distinct.
4. Where an explicit parent is unavailable, keep a provisional fund per AMFI series instead of merging on a shortened or similar name.
5. Retain historical series names in `series_aliases`, plus AMFI codes and both payout/growth and reinvestment ISIN roles in `identifiers`.

Name-based grouping is a source-derived mapping, not independent verification of legal continuity. `funds.identity_basis` states the basis. A unique normalized complete name is used when connecting expenses, and competing official codes prevent an automatic match. There is no fuzzy matching. Status, merger continuity, and launch dates are not guessed. Do not use these names alone to stitch historical returns across different schemes.

Growth/IDCW classification uses the published option text. Other explicitly Direct variants stay in the database as `OTHER`, with their original label. NAV values are never interpolated or forward-filled. Published zero NAVs are preserved and flagged, including exhausted/segregated portfolios; returns across zero must not be computed.

### Official expense sources

- [AMFI expense disclosures](https://www.amfiindia.com/ter-of-mf-schemes).
- Full monthly exports from `/api/populate-te-rdata-revised`, with `MF_ID=All`, `Month=10-2026` or `11-2026`, `strCat=-1`, `strType=-1`, and `excel=true`.
- [Carnelian daily TER](https://carnelianmf.com/daily-ter) and its official downloadable 2026 report, used to fill missing observations.
- [quant statutory disclosures](https://quantmutual.com/statutory-disclosures), including its official October and November 2026 XLSX reports, checked as fallback sources.

The AMFI JSON endpoint caps pages at 100 records even if a larger page size is requested. The delivered importer uses complete XLSX exports, not the first JSON page. The small JSON probes, public page scripts, and disclosure pages remain archived as discovery evidence. `quant_ter_request.json` records the public POST listing request; it is a request artifact, not a disclosure.

Expenses are matched only to an existing accepted Direct fund, using a unique normalized full fund name and a nonconflicting published scheme-code field. Some code fields contain a fund name or a “not allotted” placeholder: these remain in the raw source and produce a warning, but are never stored as real identifiers. Unique full-name mappings can still retain their expense observations; they do not establish an independently verified scheme identifier. Regular-plan columns remain in the original archive but are not imported into the expense tables. AMC fallback observations fill uncovered fund/dates; they do not replace AMFI observations already present. quant Silver ETF and quant Silver ETF FOF are different funds: the ETF's TER is not substituted for the FOF's missing TER.

### Expense units and definitions

- Numeric rates are **annual percentage points**. A value of `0.65` means `0.65%`, not `65%`.
- Preserve the published total TER separately from BER, brokerage, transaction costs, and statutory levies. Do not recompute or replace the published total by summing components.
- `observation_date` is the source TER Date. `effective_date` stays null unless explicitly established; a date of observation is not automatically an effective date.
- The current published definition is stored as `AMFI_BER_2026`, including AMC fallback reports using that disclosure layout. This identifies the layout/definition, not the publisher; `source_id` identifies the actual publisher.
- `reference_start` and `reference_end` describe the published financial-year reference period for annualized cumulative cost components. They are not the time over which a total TER can be assumed constant. The page's May–March rule uses financial-year start through the preceding month end.
- Preserve `scope='plan'` and a null `series_id` when the report discloses the Direct plan. This is not a claim of a separately measured expense for each IDCW variant.
- Missing values stay null; published zero is stored as zero. No backward filling, daily interpolation, or synthetic effective dates are used.
- XLSX values with more than eight decimal places are flagged if needed for an uncovered observation; binary spreadsheet artifacts are not silently rounded.

## Database schema and relationships

Schema version is available through `PRAGMA user_version` (currently **4**). Versioned initialization/upgrades preserve data. SQLite foreign keys are enabled by the application; enable them in other writing clients too. Imports use one writer, WAL mode, a busy timeout, and full synchronous commits. Store the live database on a local disk.

```mermaid
erDiagram
    amcs ||--o{ funds : manages
    funds ||--o{ plans : has
    plans ||--o{ nav_series : publishes
    nav_series ||--o{ nav_observations : values
    nav_series ||--o{ series_aliases : names
    funds ||--o{ fund_classifications : classified
    categories ||--o{ subcategories : contains
    subcategories ||--o{ fund_classifications : assigns
    subcategories ||--o{ peer_sets : contains
    peer_sets ||--o{ peer_set_memberships : includes
    funds ||--o{ peer_set_memberships : joins
    plans ||--o{ expense_disclosures : discloses
    expense_disclosures ||--o{ expense_components : contains
    source_documents ||--o{ nav_observations : traces
    source_documents ||--o{ expense_disclosures : traces
```

| Table | Key and meaning |
|---|---|
| `settings` | Fixed inclusive pilot start/end dates. |
| `amcs` | Internal AMC ID, official source name, optional AMFI identifier. |
| `funds` | Stable internal ID, AMC, unique identity key, parent name, identity basis, source; lifecycle fields may be unknown. |
| `plans` | One `DIRECT` plan per fund in this pilot; Regular values are disallowed. |
| `nav_series` | Unique AMFI code, Direct plan, exact source/option labels, type, plan-identification basis, source row, representative flag. |
| `series_aliases` | Historical published name per series/source with first/last observed dates and original source row. |
| `identifiers` | Fund-level official scheme codes or series-level AMFI/ISIN identifiers; retain separate ISIN roles. `SEBI_SCHEME` holds AMFI's `NSDL Scheme Code` value as published. |
| `categories`, `subcategories` | Parent-child taxonomy with official/custom origin at category level, archive flags, and source. Subcategories inherit their parent's origin. |
| `fund_classifications` | Fund/subcategory assignment, observation date, optional proven effective dates, and source. |
| `peer_sets` | Named collection under one subcategory; unique name within that subcategory. |
| `peer_set_memberships` | Fund/set membership using half-open dates `[valid_from, valid_to)`, with reason. Triggers prevent overlaps and membership before a known launch date. |
| `nav_observations` | Primary key `(series_id, valuation_date)`; scaled integer, original numeric text, source document and original line number. |
| `nav_conflicts` | Conflicting candidate values with source row; first accepted observation is retained for review. |
| `expense_disclosures` | Fund-plan/optional-series scope, observation/effective/reference dates, frequency, definition, published total, raw Direct fields, source worksheet row, unique content fingerprint. |
| `expense_components` | Original Direct component label and exact/null value per disclosure. |
| `source_documents` | Archived relative path, original URL, request parameters, UTC retrieval time from saved snapshot, SHA-256, kind, parser version. |
| `ingestion_runs` | Start/finish times, status, and counters/errors; historical runs remain visible. |
| `data_issues` | Stable deduplicated issue key, entity, detail, source/row, and open/resolved status. |
| `audit_events` | UTC time and details of manual classification, peer membership, representative choice, and archive operations. |
| `anchor_dates` | Named fixed anchor dates, archive state and timestamps; selected anchors are stored in the browser. |
| `comparison_snapshots`, `comparison_results` | Immutable saved peer comparison, exact request/result and fund-level period inputs; source hashes identify the archived NAV reports. |

### Return API

The local FastAPI service exposes these endpoints:

| Method and path | Purpose |
|---|---|
| `GET /api/returns/anchors?end_date=2026-11-15&periods=FYTD,QTD,1Y` | Resolve predefined periods to anchor dates; pass `custom=YYYY-MM-DD` when including `CUSTOM`. |
| `POST /api/returns/calculate` | Calculate any anchor dates for selected fund IDs. Body: `fund_ids`, `end_date`, and `anchors` such as `[{"key":"FYTD","anchor_date":"2026-03-31"}]`. |
| `GET /api/anchor-dates`, `POST /api/anchor-dates`, `PATCH /api/anchor-dates/{id}` | List, create, edit or archive named fixed dates. |
| `POST /api/peers/{id}/comparisons/calculate` | Calculate the active peer members' returns and quartiles. Body: `end_date` and `anchors`. |
| `GET /api/peers/{id}/returns-history?anchor_date=YYYY-MM-DD&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Daily results against one fixed anchor, with dated peer memberships, actual NAV dates, eligibility counts, and data warnings. Optional `membership_as_of=YYYY-MM-DD` fixes peer members as of that date for the entire request; otherwise membership varies daily. Maximum 366 calendar days per request; the interface batches longer ranges. |
| `GET /api/peers/{id}/rolling-returns?period=1Y&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Daily rolling comparisons; `period` is `1D`, `1W`, `2W`, `1M`, `2M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, or `CUSTOM` with integer `days`. Optional `membership_as_of` fixes the peer cohort. Maximum 366 dates per request; the interface batches longer ranges. |
| `GET /api/peers/{id}/rolling-grid?periods=1M,1Y&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Rolling returns, ranks and quartile cutoffs of up to 12 periods and ten years at once, as lists, for the dates on which a member published a NAV. `CUSTOM` with `days` and `membership_as_of` work as in `rolling-returns`, which gives the NAVs and warnings of a day. |
| `POST /api/peers/{id}/comparisons` | Save the comparison. Include the preview response's `signature` as `expected_signature`; a changed input requires recalculation. |
| `GET /api/peers/{id}/comparisons` | List saved snapshots for that peer set. |
| `GET /api/peers/{id}/comparisons/{snapshot_id}` | Retrieve an unchanged saved snapshot, including calculation inputs. |

All POST requests require JSON and the local session token returned as `csrf_token` by `GET /api/bootstrap`, sent in the `X-Navdb-Token` header. The Vue app handles this automatically. The 7-day lookback is inclusive; missing, zero, or coincident NAV inputs are reported as unavailable. The backend uses the configured representative Direct Growth series and never replaces a missing Direct NAV with a Regular NAV.

### Exact numeric storage

`nav_scaled`, `total_ter_scaled`, and component `value_scaled` use **scale 100,000,000**. For example, NAV `10.12345678` is integer `1012345678`; TER `0.65%` is integer `65000000`. Python parses with `Decimal`, checks eight-place precision and signed 64-bit limits, and retains original text. NAV is nonnegative; a source zero is flagged. SQLite `REAL` is not used for canonical numeric storage.

Use raw text or Python `Decimal(integer) / Decimal(100000000)` for exact presentation. SQL division by `100000000.0` is convenient for approximate display only. Valuation/disclosure dates use ISO dates. System timestamps use UTC. Date-based current membership uses IST.

## Categories and peer sets

Official classification comes from the published AMFI category section. Labels are preserved rather than silently unifying singular/plural variants. `Other / source classification` is a container for source sections without a category/subcategory separator; its child preserves the original label. The report retrieval date is the **classification observation date**, not proof of the category throughout October/November.

Custom additions use a custom category and custom subcategories beneath it, leaving official taxonomy unchanged. Custom assignments coexist with official assignments. A peer set may live under either an official or custom subcategory and may contain a fund from any official category. Additional classification is not required to add that fund.

Example commands below are illustrative and **have not been applied to the delivered database**. Substitute returned IDs; do not assume example numeric IDs exist:

```powershell
.\navdb.ps1 category-add 'My Research'
.\navdb.ps1 subcategory-add <category_id> 'Core Equity'
.\navdb.ps1 subcategory-add <category_id> 'Large Cap Alternatives'
.\navdb.ps1 peer-add <core_subcategory_id> 'Core shortlist' --description 'Manually curated'
.\navdb.ps1 peer-add <alternatives_subcategory_id> 'Large cap substitutes'
.\navdb.ps1 list funds --search 'Flexi'
.\navdb.ps1 member-add <core_peer_id> <fund_id> --from 2026-10-16 --reason 'Research selection'
.\navdb.ps1 member-add <alternatives_peer_id> <same_fund_id> --from 2026-10-16
.\navdb.ps1 list members --as-of 2026-10-31
.\navdb.ps1 member-remove <core_peer_id> <fund_id> --on 2026-11-01 --reason 'Review'
.\navdb.ps1 classify <fund_id> <custom_subcategory_id> --observed 2026-11-16
.\navdb.ps1 archive peer <peer_id>
```

One fund in two peer sets is one fund and one set of NAV series, not copied observations. Removal closes the membership interval; it does not delete NAVs. Membership can resume on or after the prior interval's end. Archived entities retain history. Manual category/subcategory archiving is restricted to custom taxonomy.

Where exactly one Direct Growth series exists, it is selected as the representative. Where several exist, no automatic choice is made. Inspect `reports/growth_representative_review.csv`, then explicitly select if appropriate:

```powershell
.\navdb.ps1 representative <growth_series_id>
```

The choice is audited. `v_peer_growth_nav` includes one selected Growth series per member fund and only dates when that fund belonged to the set. It excludes unresolved Growth choices. Full NAV exports include all stored options unless filtered by SQL.

## SQL views and examples

| View | Meaning |
|---|---|
| `v_latest_nav` | Latest available NAV per series, with its actual valuation date. |
| `v_fund_classifications` | Latest observed official classification plus persistent custom assignments; observation/effective dates remain visible. |
| `v_peer_set_members` | All membership intervals, including historical intervals. |
| `v_current_peer_set_members` | Membership active on today's IST calendar date. |
| `v_latest_expenses` | Latest observation for each plan/scope/series/definition; conflicting candidates remain visible. |
| `v_peer_growth_nav` | Selected Direct Growth history within each peer membership interval. |

Open `data/nav.sqlite` in a SQLite client, or use Python's `sqlite3`. Examples:

```sql
-- Latest Growth NAVs, keeping actual source dates.
SELECT fund_id, fund_name, amfi_code, valuation_date, raw_value AS nav
FROM v_latest_nav WHERE option_type = 'GROWTH'
ORDER BY fund_name;

-- One fund's options and historical observations.
SELECT s.amfi_code, s.option_name, n.valuation_date, n.raw_value
FROM nav_observations n
JOIN nav_series s ON s.id = n.series_id
JOIN plans p ON p.id = s.plan_id
WHERE p.fund_id = :fund_id
ORDER BY s.amfi_code, n.valuation_date;

-- Members on a historical date (exclusive end dates).
SELECT * FROM v_peer_set_members
WHERE peer_set_id = :peer_id AND valid_from <= '2026-10-31'
  AND (valid_to IS NULL OR valid_to > '2026-10-31');

-- Peer-set Growth history: one chosen series, membership dates enforced.
SELECT * FROM v_peer_growth_nav WHERE peer_set_id = :peer_id
ORDER BY fund_name, valuation_date;

-- Latest published plan expenses. Do not treat reference dates as effective dates.
SELECT fund_id, fund_name, scope, observation_date, effective_date,
       total_raw, definition_version, source_id, source_row
FROM v_latest_expenses ORDER BY fund_name;

-- Published components and lineage of a disclosure.
SELECT e.observation_date, c.source_label, c.raw_value,
       d.path, d.url, e.source_row
FROM expense_disclosures e
JOIN expense_components c ON c.disclosure_id = e.id
JOIN source_documents d ON d.id = e.source_id
WHERE e.id = :disclosure_id;

-- An accepted NAV's exact original source line.
SELECT s.amfi_code, n.valuation_date, n.raw_value, d.path, n.source_row
FROM nav_observations n JOIN nav_series s ON s.id = n.series_id
JOIN source_documents d ON d.id = n.source_id
WHERE s.amfi_code = :amfi_code ORDER BY n.valuation_date;

SELECT kind, COUNT(*) FROM data_issues WHERE status = 'open' GROUP BY kind;
PRAGMA integrity_check;
PRAGMA foreign_key_check;
```

Do not join all expense rows to every NAV by fund alone: that multiplies NAV observations. Retrieve plan disclosures separately or join a resolved single disclosure on the exact observation date and scope. The Returns calculation uses a disclosed-rate carry-forward assumption for estimation only; it does not assert an effective-dated daily TER series.

### Filtered exports

```powershell
.\navdb.ps1 export nav reports/one_fund.csv --fund-id <fund_id>
.\navdb.ps1 export nav reports/peer_options.csv --peer-id <peer_id>
.\navdb.ps1 export expenses reports/peer_expenses.csv --peer-id <peer_id>
.\navdb.ps1 export nav reports/category.csv --category-id <category_id>
.\navdb.ps1 export nav reports/subcategory.csv --subcategory-id <subcategory_id>
.\navdb.ps1 export members reports/members.csv --start 2026-10-16 --end 2026-11-15
.\navdb.ps1 export classifications reports/classifications.csv --start 2026-11-16 --end 2026-11-16
```

Peer NAV/expense exports enforce membership on each observation date. Category/subcategory exports select **observed assignments**, not a proven historical classification as of each NAV date. Classification exports filter the classification observation date, which may be outside the pilot NAV window. CSVs are UTF-8 with a BOM for convenient Windows opening; exact raw numeric text and integer values are available.

## Quality, limitations, and verification

- Ambiguous plan classifications are excluded from accepted NAV data. Some unmapped expense rows belong to products without accepted Direct NAV series; issue counts do not equal omitted in-scope funds.
- Fund names and classification labels are source snapshots. Do not infer liquidation, merger, or active status from absence or stale data.
- Actual source values on weekends are retained. An absent date is not automatically a holiday or a collection failure. No market-calendar completeness claim is made.
- Source zeros are retained with `published_zero_nav` warnings. Missing or unsupported values are flagged separately.
- Conflicting NAV candidates are preserved in `nav_conflicts`, retaining the first accepted value. Conflicting expense candidates are retained together and flagged; `v_latest_expenses` can therefore return more than one row for an unresolved scope/date.
- First and later import summaries remain in the audit trail. Resolved parsing exclusions remain in `data_issues` with `status='resolved'`; open issues and resolved history are distinguishable in the CSV.
- Source files preserve entire official exports, including rows/dates outside the selected month. The universe-wide Direct-plan NAV backfill imports earlier observations for identifiable series; the historical TER backfill also imports matched Direct-plan disclosures outside the pilot window. Expense reference periods and metadata observation dates may legitimately fall outside it.

Run tests and checks:

```powershell
.\navdb.ps1 test
.\navdb.ps1 validate
.\navdb.ps1 report
```

The `test` command uses the launcher's Python, so it also works on this computer without `python` on PATH. Tests use temporary databases and never add example peers to the delivered dataset. They cover legacy/current formats, conflicting plans, exact values, zeros/nulls, idempotency, homonymous expense codes, aliases, Growth selection, cross-category memberships and overlaps, source hashes, and backup restoration.

`reports/validation.json` records integrity checks, foreign keys, accepted date bounds, Direct-only plans, exact NAV storage, uniqueness, membership overlap checks, representative validity, and source-file hashes. `reports/pilot_verification.json`, when present, additionally records full source-row reconciliation, actual-data rerun counts, and backup verification. Test execution results are saved in `reports/test_results.txt`.

To independently reconcile the added Banking & PSU history with the archived AMFI reports, run `python tests/verify_banking_history.py` with `PYTHONPATH=src`. The browser comparison was checked at desktop and 390-pixel mobile widths; wide result tables scroll within their panel.

## Backup and recovery

Create a consistent manual SQLite backup, even while WAL mode is enabled:

```powershell
.\navdb.ps1 backup 'C:\path\to\backup\nav-pilot.sqlite'
```

The backup target must be new. Copy `data/raw/` and its manifest alongside the database, preserving paths. A database backup alone does not contain the original report bytes. Close all database connections before manually replacing a database from backup; restore the backup as `data/nav.sqlite` in a new project/data root with its raw directory, then validate. Do not copy only the live main SQLite file while a writer is active. Same-disk backups do not protect against disk loss.

## Deferred work

Scheduling, cloud hosting, paid-source integration, a full AMC adapter catalogue, automated identity/merger resolution, comparison screens for other peer sets, and portfolio management are deferred.

