"""README claims are backed by real output: hand-worked numbers, sample block, links."""

import math
import re
from pathlib import Path

import pytest
from helpers import Builder

from price_transparency.analysis import analyze, spreads_for
from price_transparency.cli import build_parser
from price_transparency.demo import PLANTED
from price_transparency.loader import load_datasets, load_policy
from price_transparency.model import CODE_TYPES, METHODOLOGIES, Policy
from price_transparency.quality import RULES, validate
from price_transparency.reports import to_text
from price_transparency.stats import log_robust_z, median, percentile

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")

ALLOWED_URLS: set[str] = set()
ALLOWED_PREFIXES = ("https://github.com/chasebuilds/", "https://github.com/CMSgov/", "https://img.shields.io/",
                    "https://chasebuilds.github.io/")


@pytest.fixture(scope="module")
def demo():
    d = ROOT / "examples" / "demo"
    return analyze(load_datasets(d), load_policy(d))


def test_first_line():
    assert README.splitlines()[0] == "# price-transparency"


@pytest.mark.parametrize("heading", [
    "## Quickstart", "## Input layouts", "## Policy file", "## How the numbers are built",
    "## Flags", "## Hand-worked examples", "## Sample output", "## Running it on a real file",
    "## Development", "## Honest limits", "## License"])
def test_sections_present(heading):
    assert f"\n{heading}\n" in README


def test_related_line_links_both_siblings():
    assert "[readmit-lab](https://github.com/chasebuilds/readmit-lab)" in README
    assert "[ed-flow](https://github.com/chasebuilds/ed-flow)" in README
    assert "- Related:" in README


def test_spread_example():
    xs = [100, 120, 140, 160, 200]
    assert median(xs) == 140 and percentile(xs, 25) == 120 and percentile(xs, 75) == 160
    b = Builder()
    b.many(xs, cash=112.0)
    ds = b.dataset()
    (s,) = spreads_for(ds, validate(ds))
    assert (s.median, s.iqr, s.ratio) == (140, 40, 2.0)
    assert s.cash_vs_median == pytest.approx(0.8)
    for text in ("100, 120, 140, 160 and 200", "median\n**140**", "**40**", "**2.00x**",
                 "112 / 140 = **0.80x**"):
        assert text in README, text


def test_outlier_example():
    zs = log_robust_z([90, 100, 100, 110, 1000])
    assert round(zs[4], 1) == 15.5 and round(zs[3], 2) == 0.64
    assert round(0.6745 * math.log(10) / 0.10, 1) == 15.5
    for text in ("90, 100, 100, 110 and 1000", "MAD 0.095", "**15.5**", "0.64"):
        assert text in README, text
    assert round(abs(math.log(90) - math.log(100)), 3) == 0.105
    assert round(abs(math.log(110) - math.log(100)), 3) == 0.095


def test_min_max_example():
    b = Builder()
    b.many([100, 120, 140], minimum=100.0, maximum=140.0)
    assert b.rules() == []
    b2 = Builder()
    b2.many([100, 120, 140], minimum=50.0, maximum=140.0)
    assert b2.rules() == ["PT010"]
    assert "A minimum of 50 is flagged as PT010" in README


def test_demo_totals(demo):
    assert len(demo.summaries) == 4
    assert sum(s.rows_read for s in demo.summaries) == 1234
    assert sum(s.codes for s in demo.summaries) == 126
    assert len(demo.flags) == 80 == sum(PLANTED.values())
    assert sum(s.errors for s in demo.summaries) == 23
    assert sum(s.warnings for s in demo.summaries) == 57
    assert len(demo.compare) == 35
    for text in ("4 files, 1,234 rows read, 126 codes priced, 35 codes shared",
                 "80 flags, 23 of them errors", "The four demo files hold 1,234 rows",
                 "80 flags (23\nerrors, 57 warnings)", "35 codes are priced"):
        assert text in README, text


@pytest.mark.parametrize("rule,n", sorted(PLANTED.items()))
def test_planted_table(rule, n):
    assert f"| {rule} | {n} |" in README


def test_sample_output_matches_real_report(demo):
    m = re.search(r"<!-- sample-start -->\n```text\n(.*?)```\n<!-- sample-end -->", README, re.S)
    assert m, "sample block missing"
    assert to_text(demo).startswith(m.group(1))


def test_policy_block_matches_demo_policy():
    text = (ROOT / "examples" / "demo" / "policy.toml").read_text(encoding="utf-8")
    block = re.search(r"## Policy file\n\n```toml\n(.*?)```", README, re.S).group(1)
    assert block == text


@pytest.mark.parametrize("rule", list(RULES))
def test_flag_table_lists_every_rule_with_the_right_severity_and_effect(rule):
    title, sev, effect = RULES[rule]
    m = re.search(rf"\| {rule} \| (.*?) \| (error|warning) \| (none|row|rate) \|", README)
    assert m and (m.group(1), m.group(2), m.group(3)) == (title, sev, effect)


def test_rule_range_stated():
    assert "`PT001` to `PT022`" in README and len(RULES) == 22


def test_urls_are_allowlisted():
    urls = re.findall(r"https?://[^\s)\]>\"'`]+", README)
    assert urls
    for url in urls:
        assert url in ALLOWED_URLS or url.startswith(ALLOWED_PREFIXES), url


def test_quickstart_commands_exist():
    parser = build_parser()
    cmds = set(parser._subparsers._group_actions[0].choices)
    used = set(re.findall(r"^price-transparency (\w+)", README, re.M))
    assert used and used <= cmds and {"report", "flags", "spread", "compare", "demo"} <= used


@pytest.mark.parametrize("phrase", [
    "synthetic data only", "follows the templates, not compliant",
    "does not certify cms compliance",
    "illustrative", "not affiliated", "not medical, legal or compliance advice",
    "nothing here\n  is cms compliant".replace("\n  ", " ")])
def test_honest_limits_content(phrase):
    limits = " ".join(README.split("## Honest limits")[1].split("## License")[0].lower().split())
    assert phrase in limits


def test_layouts_checked_against_the_cms_repository():
    flat = " ".join(README.split())
    assert ("follow the CMS Hospital Price Transparency templates V3.0.0 (the default) "
            "and V2.x") in flat
    assert "github.com/CMSgov/hospital-price-transparency" in flat and "checked 2026-12-05" in flat
    assert "from memory" not in flat and "not checked against" not in flat


def test_what_it_answers_numbers_match_the_demo(demo):
    spread = max((s for n in demo.names for s in demo.spreads[n]), key=lambda s: s.ratio)
    assert (spread.hospital, spread.ctype, spread.code, f"{spread.ratio:.2f}") == (
        "dogwood_hollow", "CPT", "99283", "23.09")
    c = next(c for c in demo.compare if (c.ctype, c.code) == ("CPT", "47562"))
    assert (c.high, c.low, f"{c.ratio:.2f}") == ("birchwood", "cedar_point", "1.39")
    assert (f"{c.medians['birchwood']:,.2f}", f"{c.medians['cedar_point']:,.2f}") == (
        "6,903.75", "4,950.78")
    s = next(s for s in demo.spreads["alder_valley"] if s.code == "80053")
    assert f"{s.cash_vs_median:.2f}" == "0.75"
    for text in ("CPT 99283 at Dogwood Hollow: 23.09x", "6,903.75 at Birchwood vs 4,950.78",
                 "1.39x", "CPT 80053 is 0.75x"):
        assert text in README, text


def test_wording_never_claims_compliance():
    flat = " ".join(README.lower().split())
    for bad in ("cms compliant", "cms-compliant", "certifies"):
        for m in re.finditer(bad, flat):
            window = flat[max(0, m.start() - 60):m.end()]
            assert re.search(r"\b(not|nothing|no|never)\b|does not|n't", window), window


def test_says_no_real_hospital_file_is_stored():
    assert "All data in this repository is synthetic" in README
    assert "no real hospital's\nfile is stored here" in README


@pytest.mark.parametrize("word", ["hometown", "my school", "university", "college", "my family",
                                  "athlet", "varsity"])
def test_no_personal_context_in_readme(word):
    assert word not in README.lower()


def test_relative_links_resolve():
    for target in re.findall(r"\]\(([^)#:]+)\)", README):
        assert (ROOT / target).exists(), target


def test_readme_defaults_match_policy_defaults():
    d = Policy()
    assert (d.outlier_z, d.outlier_min_n) == (3.5, 5)
    assert "z_threshold = 3.5" in README and "min_rates = 5" in README


@pytest.mark.parametrize("ctype", sorted(CODE_TYPES))
def test_code_types_listed(ctype):
    flat = " ".join(README.split())
    assert re.search(rf"(?<![A-Za-z-]){re.escape(ctype)}(?![A-Za-z-])", flat), ctype


@pytest.mark.parametrize("method", sorted(METHODOLOGIES))
def test_methodologies_listed(method):
    assert f"`{method}`" in README


@pytest.mark.parametrize("field", [
    "hospital_name", "last_updated_on", "version", "location_name", "hospital_location",
    "hospital_address", "type_2_npi", "attester_name", "license_number|[state]",
    "drug_unit_of_measurement", "drug_type_of_measurement", "median_amount",
    "10th_percentile", "90th_percentile", "count", "estimated_amount",
    "additional_generic_notes", "additional_payer_notes", "modifiers", "confirm_attestation",
    "drug_information", "standard_charge|gross", "standard_charge|discounted_cash", "payer_name",
    "plan_name", "standard_charge|negotiated_dollar", "standard_charge|negotiated_percentage",
    "standard_charge|negotiated_algorithm", "standard_charge|methodology",
    "standard_charge|min", "standard_charge|max", "payers_information",
    "standard_charge_information", "gross_charge", "discounted_cash"])
def test_field_names_documented(field):
    assert f"`{field}`" in README or field in README
