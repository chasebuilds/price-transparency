# price-transparency

[![ci](https://github.com/chasebuilds/price-transparency/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/price-transparency/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

A hospital price transparency file validator and comparer for analysts. Point it at one or
more hospital standard-charge files (CSV in the "tall" layout, CSV in the "wide" layout, or
JSON, in the CMS template V3.0.0 or V2.x layout) and it reads them into one model, flags rows that look wrong, and shows the price spread
across payers for each code, cash price against the median negotiated rate, a comparison of
hospitals on shared codes, and a shoppable-services view for a list of common codes.

**Who it's for:** revenue cycle, pricing and compliance-adjacent analysts who need to read hospital standard-charge files, spot rows that need review, and compare prices across payers and hospitals.

**All data in this repository is synthetic.** The four demo files (three in the V3.0.0 layout,
one in the V2.0.0 layout) come from a seeded
generator in the repo. They describe no real hospital, payer or price, and no real hospital's
file is stored here. To try it on a real public file, download that file yourself from the
hospital's website and point the tool at it (see "Running it on a real file" below).

![Overview of the price transparency report, light theme](docs/overview-light.png)

![Flags table with rule filters, dark theme](docs/flags-dark.png)

[Live example report](https://chasebuilds.github.io/price-transparency/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo.

- How much data is in the files? 4 files, 1,234 rows read, 126 codes priced, 35 codes shared by more than one file.
- Which rows need review? 80 flags, 23 of them errors (rules PT001 to PT022).
- Where is the price spread within one code widest? CPT 99283 at Dogwood Hollow: 23.09x between the lowest and highest negotiated dollar rate (a flagged outlier, PT013).
- How do hospitals compare on a shared code? Laparoscopic cholecystectomy (CPT 47562), median negotiated rate 6,903.75 at Birchwood vs 4,950.78 at Cedar Point, 1.39x.
- How does cash compare with negotiated rates? At Alder Valley the discounted cash price for CPT 80053 is 0.75x the median negotiated rate.

- Stdlib only at runtime (Python 3.11+). No numpy, no pandas.
- Outputs: text, JSON, CSV, and a self-contained HTML report (no CDN, no external assets).
- Rules are labelled `PT001` to `PT022` so a flag can be cited, filtered and tracked.
- The layouts follow the CMS Hospital Price Transparency templates V3.0.0 (the default) and
  V2.x as published in https://github.com/CMSgov/hospital-price-transparency (checked
  2026-12-05): column and field names, the header block, the attestation text, the code and
  drug types, and the conditional requirements the templates state. The version is read from
  the file's `version` value. The mapping lives in `loader.py`.
- This tool does not certify CMS compliance, and a clean run does not mean a file complies.
- Related: [readmit-lab](https://github.com/chasebuilds/readmit-lab), a hospital readmissions
  analyzer, and [ed-flow](https://github.com/chasebuilds/ed-flow), an emergency department
  throughput analyzer, both built the same way.

## Quickstart

```sh
git clone https://github.com/chasebuilds/price-transparency
cd price-transparency
python -m pip install .

price-transparency demo demo-data                    # writes 4 synthetic files + every report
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

**Template version.** Each file is read as V3.0.0 or V2.x. The `version` value decides (a value
starting with 3 or 2); when it is blank or unrecognized the column or field names decide
(`hospital_location`, `affirmation` and `estimated_amount` mean V2.x), and the default is
V3.0.0. The report shows the version it used in the `Spec` column (`v3` or `v2`). Validation
follows that version: for example, V3.0.0 needs `type_2_npi`, `attester_name` and the
allowed-amount columns, and V2.x needs `estimated_amount` instead.

**CSV (both layouts).** Row 1 holds the header field names, row 2 their values, row 3 the
column names, and data starts on row 4. V3.0.0 header fields: `hospital_name`,
`last_updated_on`, `version`, `location_name`, `hospital_address`, `license_number|[state]`
(the state follows the bar, such as `license_number|OH`; the number may be blank),
`type_2_npi` (several NPIs separated by `|`), `attester_name` and the attestation column,
whose header is the CMS attestation sentence and whose value is `true` or `false`. V2.x uses
`hospital_location` in place of `location_name` and has no `type_2_npi` or `attester_name`;
its attestation sentence is the shorter V2 text. Any column starting "To the best of its
knowledge" is read as the attestation. The older short name `affirmation` is also accepted.

**Tall columns (V3.0.0).** `description`, `code|1`, `code|1|type` (and `code|2` and so on),
`modifiers`, `setting`, `drug_unit_of_measurement`, `drug_type_of_measurement`,
`standard_charge|gross`, `standard_charge|discounted_cash`, `payer_name`, `plan_name`,
`standard_charge|negotiated_dollar`, `standard_charge|negotiated_percentage`,
`standard_charge|negotiated_algorithm`, `median_amount`, `10th_percentile`,
`90th_percentile`, `count`, `standard_charge|methodology`, `standard_charge|min`,
`standard_charge|max`, `additional_generic_notes`. The optional `billing_class` column (listed
as an optional element in the V3.0.0 data dictionary) is read when present.

**Tall columns (V2.x).** The same, except there is no `median_amount`, `10th_percentile`,
`90th_percentile` or `count`, and `estimated_amount` is present.

**Wide columns.** The same item columns without `payer_name` and `plan_name`, plus per payer
plan: `standard_charge|PAYER|PLAN|negotiated_dollar`, `...|negotiated_percentage`,
`...|negotiated_algorithm`, `...|methodology`, `median_amount|PAYER|PLAN`,
`10th_percentile|PAYER|PLAN`, `90th_percentile|PAYER|PLAN`, `count|PAYER|PLAN` and
`additional_payer_notes|PAYER|PLAN` (V3.0.0), or `estimated_amount|PAYER|PLAN` in place of the
allowed-amount columns (V2.x). A column that starts with `standard_charge|` but does not parse
to payer, plan and field is flagged (PT014) and skipped.

**JSON.** V3.0.0: `hospital_name`, `last_updated_on`, `version`, `location_name` (list),
`hospital_address` (list), `type_2_npi` (list), `license_information` (`license_number`,
`state`), `attestation` (`attestation`, `confirm_attestation`, `attester_name`) and
`standard_charge_information`: a list of items with `description`, `code_information`
(`code`, `type`), `drug_information` (`unit`, `type`) and `standard_charges` (`setting`,
`gross_charge`, `discounted_cash`, `minimum`, `maximum`, `modifier_code`,
`additional_generic_notes`, `payers_information` with `payer_name`, `plan_name`,
`methodology`, `standard_charge_dollar`, `standard_charge_percentage`,
`standard_charge_algorithm`, `median_amount`, `10th_percentile`, `90th_percentile`, `count`,
`additional_payer_notes`). V2.x JSON uses `hospital_location` and `affirmation`
(`affirmation`, `confirm_affirmation`) and `estimated_amount` in place of the allowed-amount
fields.

Code types accepted: CPT, HCPCS, ICD, DRG, MS-DRG, R-DRG, S-DRG, APS-DRG, AP-DRG, APR-DRG,
TRIS-DRG, APC, NDC, HIPPS, LOCAL, EAPG, CDT, RC, CDM, plus CMG and MS-LTC-DRG in V3.0.0. A CPT
code is five characters (four digits and a digit or F, T or U), an HCPCS code is a letter A to
V and four digits, and an MS-DRG is three digits. Drug types of measurement: GR, ME, ML, UN,
F2, GM, EA. Methodologies: `case rate`, `fee schedule`, `per diem`,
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
2. **Spread per code.** For each price key (code type and code of the item's first code, plus
   setting, modifiers and billing class) the positive negotiated **dollar** rates are
   collected across payer plans. Inpatient and outpatient rates, or a rate with modifier 26
   and one without, are never pooled: they price different services under one code. Modifier
   order and case do not matter (`26|TC` equals `tc, 26`). The table gives the count,
   minimum, first quartile, median, third quartile, maximum, the IQR (Q3 - Q1) and
   max / min. Quartiles use linear interpolation between the two nearest values (the common
   "type 7" rule). Percentage and algorithm rates are not converted to dollars unless the
   file also gives a dollar amount.
3. **Cash vs median.** The discounted cash price divided by the median negotiated dollar rate
   for the same price key. Below 1.00x means the cash price is under the typical negotiated
   rate.
4. **Compare.** A price key (code, setting, modifiers and billing class) that two or more
   files price; a code priced only outpatient in one file and only inpatient in another is not
   compared. JSON files carry no billing class, so they match only CSV rows whose
   `billing_class` is blank. For each file, the median negotiated dollar rate; the ratio is the highest median over the lowest. Files differ in payers, so a
   wide ratio is a prompt to look, not a finding.
5. **Shoppable view.** The median, minimum and maximum for each code in the policy list, per
   file, one line per setting and modifier combination found. The default list is
   **illustrative**: it is not the CMS list of 300 shoppable services and does not claim to
   match it.
6. **Outliers (PT013).** Within one file and one price key with at least `min_rates` clean
   rates:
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
| PT016 | Drug item missing unit or type of measurement | warning | none |
| PT017 | Allowed amount data missing for a rate | warning | none |
| PT018 | Allowed-amount percentiles out of order | warning | none |
| PT019 | Count of allowed amounts has an invalid value | warning | none |
| PT020 | Type 2 NPI is not 10 digits | warning | none |
| PT021 | Last updated date is not a valid date | warning | none |
| PT022 | Minimum or maximum missing although dollar rates are given | warning | none |

Effect "row" or "rate" means the row (or that payer rate) is left out of the price
statistics; "none" means it stays in. PT003, PT004, PT005, PT006, PT007, PT010, PT016 and
PT022 are raised once per item (all payer rows of one item together); PT012 once per
duplicated source row; PT017, PT018 and PT019 once per payer rate; PT001, PT002, PT020 and
PT021 once per header problem.

What each rule checks, by template version:

- **PT001** header fields that may not be blank: `hospital_name`, `last_updated_on`,
  `version`, the location field, `hospital_address`, and for V3.0.0 `type_2_npi`; and a
  two-letter license state in the `license_number|STATE` header (the license number itself may
  be blank). **PT002** the attestation value is not `true`, or (V3.0.0) `attester_name` is blank.
- **PT004/PT005** an item needs a code and code type pair; a code with no type, or a type with
  no code, is flagged. V3.0.0 adds the code types CMG and MS-LTC-DRG.
- **PT008** a negotiated dollar, percentage or algorithm needs a payer and plan, and a named
  payer or plan needs a rate. **PT009** a rate needs a methodology that fits it, and `other`
  needs an explanation in the payer notes or generic notes.
- **PT016** an NDC code needs `drug_unit_of_measurement` and a valid `drug_type_of_measurement`.
- **PT017** V3.0.0: a percentage or algorithm rate needs `count`, and a count other than 0
  needs `median_amount`, `10th_percentile` and `90th_percentile`; a count of 0 needs a note.
  V2.x: a percentage or algorithm rate with no dollar amount needs `estimated_amount`.
- **PT018** the 10th percentile is above the median, or the median above the 90th percentile.
  **PT019** `count` is not `0`, `1 through 10`, or a whole number of 11 or more with no
  thousands separator. **PT020** a `type_2_npi` (V3.0.0) is not 10 digits (no checksum is
  tested). **PT021** `last_updated_on` is not YYYY-MM-DD, M/D/YYYY or MM/DD/YYYY.
  **PT022** a dollar rate is given but `standard_charge|min` or `standard_charge|max` is blank.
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

**Demo totals.** The four demo files hold 1,234 rows. The generator plants 80 flags (23
errors, 57 warnings), exactly the counts in the table below, and 35 codes are priced by two or
more of the files.

| Rule | Planted |
|---|---|
| PT001 | 2 |
| PT002 | 2 |
| PT003 | 4 |
| PT004 | 3 |
| PT005 | 5 |
| PT006 | 4 |
| PT007 | 4 |
| PT008 | 4 |
| PT009 | 7 |
| PT010 | 5 |
| PT011 | 6 |
| PT012 | 5 |
| PT013 | 7 |
| PT014 | 2 |
| PT015 | 4 |
| PT016 | 3 |
| PT017 | 4 |
| PT018 | 2 |
| PT019 | 2 |
| PT020 | 1 |
| PT021 | 1 |
| PT022 | 3 |

The planted outliers sit at 15 times a normal rate, so they top the "widest spread" table in
the demo report. That shows the flag finds them, not anything about real prices.

## Sample output

`price-transparency report examples/demo` (first lines; the last file is in the V2.0.0 layout):

<!-- sample-start -->
```text
price-transparency report: Synthetic hospital price files (fictional)
Synthetic data only. Flags are for review. Layouts follow the CMS hospital price transparency templates V3.0.0 and V2.x; this tool does not certify CMS compliance.

Files
  File            Format    Spec     Rows   Used  Codes  Err  Warn  Name
  alder_valley    csv-tall  v3        434    392     33    9    15  Alder Valley Medical Center (fictional)
  birchwood       csv-wide  v3        350    319     32    4    16  Birchwood Regional Hospital (fictional)
  cedar_point     json      v3        257    236     30    7    15  Cedar Point Community Hospital (fictional)
  dogwood_hollow  csv-tall  v2        193    185     31    3    11  Dogwood Hollow Hospital (fictional)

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
- **Follows the templates, not compliant.** The layouts follow the CMS templates V3.0.0 and
  V2.x as published in github.com/CMSgov/hospital-price-transparency (checked 2026-12-05) and
  do not implement the full rule set (modifier-only rows and `modifier_information`, the
  optional `financial_aid_policy` and `general_contract_provisions` elements, and the
  regulation's content requirements are not read or checked). Nothing here is CMS compliant,
  and this tool does not certify CMS compliance.
- **Fictional identifiers.** The demo NPIs start with 9 (no real type 2 NPI does), the demo
  NDC labeler code 99999 and the license numbers are invented.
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
