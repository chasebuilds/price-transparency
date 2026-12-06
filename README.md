# price-transparency

[![ci](https://github.com/chasebuilds/price-transparency/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/price-transparency/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

A hospital price transparency file validator and comparer for analysts. Point it at one or
more hospital standard-charge files (CSV in the "tall" layout, CSV in the "wide" layout, or
JSON) and it reads them into one model, flags rows that look wrong, and shows the price spread
across payers for each code, cash price against the median negotiated rate, a comparison of
hospitals on shared codes, and a shoppable-services view for a list of common codes.

**Who it's for:** revenue cycle, pricing and compliance-adjacent analysts who need to read hospital standard-charge files, spot rows that need review, and compare prices across payers and hospitals.

**All data in this repository is synthetic.** The three demo files come from a seeded
generator in the repo. They describe no real hospital, payer or price, and no real hospital's
file is stored here. To try it on a real public file, download that file yourself from the
hospital's website and point the tool at it (see "Running it on a real file" below).

![Overview of the price transparency report, light theme](docs/overview-light.png)

![Flags table with rule filters, dark theme](docs/flags-dark.png)

[Live example report](https://chasebuilds.github.io/price-transparency/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo.

- How much data is in the files? 3 files, 1,041 rows read, 95 codes priced, 36 codes shared by more than one file.
- Which rows need review? 53 flags, 20 of them errors (rules PT001 to PT015).
- Where is the price spread within one code widest? MS-DRG 690 at Birchwood: 23.74x between the lowest and highest negotiated dollar rate (a flagged outlier, PT013).
- How do hospitals compare on a shared code? Laparoscopic cholecystectomy (CPT 47562), median negotiated rate 7,339.83 at Birchwood vs 4,824.34 at Cedar Point, 1.52x.
- How does cash compare with negotiated rates? At Alder Valley the discounted cash price for CPT 80053 is 0.73x the median negotiated rate.

- Stdlib only at runtime (Python 3.11+). No numpy, no pandas.
- Outputs: text, JSON, CSV, and a self-contained HTML report (no CDN, no external assets).
- Rules are labelled `PT001` to `PT015` so a flag can be cited, filtered and tracked.
- The layouts are **modeled on** the CMS Hospital Price Transparency template (v2.x) at
  https://github.com/CMSgov/hospital-price-transparency. The field names were written from
  memory of that template and were **not checked against the CMS repository** when this was
  built (the documentation could not be fetched). If you hit a real file whose names differ,
  the mapping lives in `loader.py`.
- This tool does not certify CMS compliance, and a clean run does not mean a file complies.
- Related: [readmit-lab](https://github.com/chasebuilds/readmit-lab), a hospital readmissions
  analyzer, and [ed-flow](https://github.com/chasebuilds/ed-flow), an emergency department
  throughput analyzer, both built the same way.

## Quickstart

```sh
git clone https://github.com/chasebuilds/price-transparency
cd price-transparency
python -m pip install .

price-transparency demo demo-data                    # writes 3 synthetic files + every report
price-transparency report demo-data                  # text report to stdout
price-transparency report demo-data --format html -o report.html
price-transparency report demo-data --format json -o report.json
price-transparency report demo-data --format csv -o spread.csv
price-transparency flags demo-data --rule PT010      # validation flags, one rule
price-transparency spread demo-data -o spread.csv    # per-code price spread
price-transparency compare demo-data -o compare.csv  # hospitals on shared codes
price-transparency shoppable demo-data               # illustrative shoppable-services view
```

`PATH` is a file or a folder of `.csv` and `.json` files. `--policy PATH` points at another
policy file. Exit code 2 means bad input, and the message names the file.

The committed demo lives in [examples/demo](examples/demo) (inputs) and
[examples/demo/out](examples/demo/out) (every report). The HTML report is
[docs/example-report.html](docs/example-report.html).

## Input layouts

| File | Layout | Notes |
|---|---|---|
| `*.csv` with a `payer_name` column | tall | One row per item and payer plan. |
| `*.csv` without a `payer_name` column | wide | One row per item; payer plans are columns. |
| `*.json` | json | `standard_charge_information` list. |
| `policy.toml` | policy | Optional; see below. |

**CSV (both layouts).** Row 1 holds the header field names, row 2 their values, row 3 the
column names, and data starts on row 4. Header fields: `hospital_name`, `last_updated_on`,
`version`, `hospital_location`, `hospital_address`, `license_number|XX` (the state follows the
bar) and an attestation column, read here as `affirmation` (the real template uses a long
sentence; a column starting "To the best of its knowledge" is also accepted).

**Tall columns.** `description`, `code|1`, `code|1|type` (and `code|2` and so on),
`billing_class`, `setting`, `modifiers`, `standard_charge|gross`,
`standard_charge|discounted_cash`, `payer_name`, `plan_name`, `standard_charge|negotiated_dollar`,
`standard_charge|negotiated_percentage`, `standard_charge|negotiated_algorithm`,
`standard_charge|methodology`, `estimated_amount`, `standard_charge|min`,
`standard_charge|max`, `additional_generic_notes`.

**Wide columns.** The same item columns without `payer_name` and `plan_name`, plus per payer
plan: `standard_charge|PAYER|PLAN|negotiated_dollar`, `...|negotiated_percentage`,
`...|negotiated_algorithm`, `...|methodology` and `estimated_amount|PAYER|PLAN`. A column
that starts with `standard_charge|` but does not parse to payer, plan and field is flagged
(PT014) and skipped.

**JSON.** `hospital_name`, `last_updated_on`, `version`, `hospital_location`,
`hospital_address`, `license_information.license_number`, `affirmation.affirmation`, and
`standard_charge_information`: a list of items with `description`, `code_information`
(`code`, `type`) and `standard_charges` (`setting`, `billing_class`, `gross_charge`,
`discounted_cash`, `minimum`, `maximum`, `payers_information` with `payer_name`, `plan_name`,
`methodology`, `standard_charge_dollar`, `standard_charge_percentage`,
`standard_charge_algorithm`).

Code types accepted: CPT, HCPCS, ICD, DRG, MS-DRG, R-DRG, S-DRG, APS-DRG, AP-DRG, APR-DRG,
TRIS-DRG, APC, NDC, HIPPS, LOCAL, EAPG, CDT, RC, CDM. A CPT code is five characters (four
digits and a digit or F, T or U), an HCPCS code is a letter A to V and four digits, and an
MS-DRG is three digits. Methodologies: `case rate`, `fee schedule`, `per diem`,
`percent of total billed charges`, `other`.

A bad value in a row (text where a price should be, a missing code) never stops the run: it
becomes a flag. Only a missing file, a file that cannot be parsed, or a missing description
column raises an error.

## Policy file

```toml
org_name = "Synthetic hospital price files (fictional)"

[outliers]
z_threshold = 3.5      # PT013 flags a rate whose robust z on log price is beyond this
min_rates = 5          # a code needs at least this many payer rates to be tested

[shoppable]
# Illustrative list only. It is not the CMS list of shoppable services.
codes = [
  "CPT:99213", "CPT:99214", "CPT:99283", "CPT:70450", "CPT:71046", "CPT:73721",
  "CPT:74177", "CPT:76805", "CPT:77067", "CPT:80053", "CPT:85025", "CPT:93000",
  "CPT:45378", "CPT:29881", "CPT:47562", "CPT:66984", "CPT:27447",
  "MS-DRG:470", "MS-DRG:775", "MS-DRG:788",
]
```

Unknown keys are errors, so a typo does not silently do nothing. With no policy file the
defaults above apply.

## How the numbers are built

1. **Clean rates.** Rows with an error-severity flag (PT004, PT005, PT008, PT011, PT012) are
   left out of every price statistic. Warning-severity rows stay in.
2. **Spread per code.** For each code (type and code, all settings pooled) the positive
   negotiated **dollar** rates are collected across payer plans. The table gives the count,
   minimum, first quartile, median, third quartile, maximum, the IQR (Q3 - Q1) and
   max / min. Quartiles use linear interpolation between the two nearest values (the common
   "type 7" rule). Percentage and algorithm rates are not converted to dollars unless the
   file also gives a dollar amount.
3. **Cash vs median.** The discounted cash price divided by the median negotiated dollar rate
   for the same code. Below 1.00x means the cash price is under the typical negotiated rate.
4. **Compare.** A code that two or more files price. For each file, the median negotiated
   dollar rate; the ratio is the highest median over the lowest. Files differ in payers, so a
   wide ratio is a prompt to look, not a finding.
5. **Shoppable view.** The median, minimum and maximum for each code in the policy list, per
   file. The default list is **illustrative**: it is not the CMS list of 300 shoppable
   services and does not claim to match it.
6. **Outliers (PT013).** Within one file and one code with at least `min_rates` clean rates:
   take the natural log of each rate, the median and the median absolute deviation (MAD) of
   the logs, and compute z = 0.6745 x (log rate - median) / spread. The spread is the MAD with a
   floor of 0.10, so a tight cluster of nearly equal rates cannot make a 5% difference look
   odd. A rate with |z| above `z_threshold` is flagged.
7. **Min and max (PT010).** For each item, the file's `min` should equal the lowest clean payer
   dollar rate and `max` the highest (within half a cent). Discounted cash is not included in
   this check.

## Flags

| Rule | Flag | Severity | Effect |
|---|---|---|---|
| PT001 | Required header field missing | warning | none |
| PT002 | Attestation missing or not affirmed | warning | none |
| PT003 | Item description missing | warning | none |
| PT004 | Code missing | error | row |
| PT005 | Code type invalid or code does not fit its type | error | row |
| PT006 | Gross charge missing | warning | none |
| PT007 | Discounted cash price missing | warning | none |
| PT008 | Negotiated rate with no payer or plan | error | rate |
| PT009 | Methodology inconsistent with the rate given | warning | none |
| PT010 | Minimum or maximum does not match the payer rates | warning | none |
| PT011 | Price is zero or negative | error | rate |
| PT012 | Duplicate row | error | row |
| PT013 | Implausible outlier within its code | warning | none |
| PT014 | Wide-format column does not parse to payer and plan | warning | none |
| PT015 | Price text is not a number | warning | none |

Effect "row" or "rate" means the row (or that payer rate) is left out of the price
statistics; "none" means it stays in. PT003, PT004, PT005, PT006, PT007 and PT010 are raised
once per item (all payer rows of one item together); PT012 once per duplicated source row.
A flag says "review this row". It does not say the row is wrong, and it is not a compliance
finding. Each flag has an id such as `PT005-003`, the file, the line (or JSON item) and a
message.

## Hand-worked examples

These are asserted by `tests/test_readme.py`.

**Spread.** Negotiated rates of 100, 120, 140, 160 and 200: the minimum is 100, the median
**140**, Q1 is 120 and Q3 is 160, so the IQR is **40**, and max / min is **2.00x**.

**Cash vs median.** A cash price of 112 against that median of 140 is 112 / 140 = **0.80x**.

**Outlier.** Rates of 90, 100, 100, 110 and 1000. The logs have median ln 100 and MAD 0.095,
which the 0.10 floor lifts to 0.10. For 1000 the z is 0.6745 x 2.303 / 0.10 = **15.5**, far
beyond 3.5. For 110 it is 0.6745 x 0.095 / 0.10 = 0.64, so it is not flagged.

**Min and max.** An item with payer rates 100, 120 and 140 should list a minimum of 100 and a
maximum of 140. A minimum of 50 is flagged as PT010.

**Demo totals.** The three demo files hold 1,041 rows. The generator plants 53 flags (20
errors, 33 warnings), exactly the counts in the table below, and 36 codes are priced by two or
more of the files.

| Rule | Planted |
|---|---|
| PT001 | 2 |
| PT002 | 1 |
| PT003 | 3 |
| PT004 | 3 |
| PT005 | 4 |
| PT006 | 3 |
| PT007 | 3 |
| PT008 | 4 |
| PT009 | 6 |
| PT010 | 4 |
| PT011 | 5 |
| PT012 | 4 |
| PT013 | 6 |
| PT014 | 2 |
| PT015 | 3 |

The planted outliers sit at 15 times a normal rate, so they top the "widest spread" table in
the demo report. That shows the flag finds them, not anything about real prices.

## Sample output

`price-transparency report examples/demo` (first lines):

<!-- sample-start -->
```text
price-transparency report: Synthetic hospital price files (fictional)
Synthetic data only. Flags are for review. The layout is modeled on the CMS hospital price transparency template; this tool does not certify CMS compliance.

Files
  File            Format       Rows   Used  Codes  Err  Warn  Name
  alder_valley    csv-tall      434    392     33    9    11  Alder Valley Medical Center (fictional)
  birchwood       csv-wide      350    319     32    4    12  Birchwood Regional Hospital (fictional)
  cedar_point     json          257    236     30    7    10  Cedar Point Community Hospital (fictional)

```
<!-- sample-end -->

## Running it on a real file

Download a standard-charges file yourself from a hospital's website (they are public) into a
folder of your own, outside this repository, and run `price-transparency report YOUR-FOLDER`.
Real files can be very large (hundreds of megabytes); this tool reads a whole file into memory,
so start with a smaller one. If the hospital used a layout or column names that differ from
the ones listed above, rows will be flagged or skipped rather than guessed at. Do not commit
real files to this repository.

## Development

```sh
python -m pip install -e ".[dev]"
ruff check .
python -m pytest
```

The demo is deterministic (`random.Random(20261206)`); a test regenerates it and compares it
byte for byte with `examples/` and `docs/example-report.html`. The generator damages a known
number of rows on purpose so every flag rule has something to find.

## Honest limits

- **Synthetic data only.** Every hospital, payer, code price and address here is invented. The
  generator plants known defects, so the demo results show that the checks can find them, not
  anything about real hospitals.
- **Modeled on, not compliant.** The layouts follow the CMS template as remembered, were not
  checked against the CMS repository, and do not implement the full rule set. Nothing here
  is CMS compliant, and this tool does not certify CMS compliance.
- **Illustrative shoppable list.** The default list is a small invented sample, not the CMS
  list of shoppable services.
- **Dollar rates only.** Percentage and algorithm-only rates are not turned into dollars, so
  a payer paid by percentage alone is absent from the spread.
- **Review prompts, not findings.** Flags and outliers are prompts for review; a real price
  can be unusual for good reasons.
- Not affiliated with CMS or any hospital.
- Not medical, legal or compliance advice.

## License

MIT. See [LICENSE](LICENSE).
