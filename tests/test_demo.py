"""The generator is seeded, deterministic, and matches the committed examples byte for byte."""

import csv
import io
import json
import random
from pathlib import Path

import pytest

from price_transparency.analysis import analyze
from price_transparency.cli import write_outputs
from price_transparency.demo import (
    ATTESTER,
    CATALOG,
    FILES,
    PLAN,
    PLANTED,
    POLICY_TOML,
    SEED,
    generate,
    write_demo,
)
from price_transparency.loader import load_datasets, load_policy
from price_transparency.quality import RULES, validate

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ["report.txt", "report.json", "spread.csv", "compare.csv", "shoppable.csv",
           "flags.csv", "report.html"]


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    d = tmp_path_factory.mktemp("demo") / "demo"
    write_demo(d)
    write_outputs(d, d / "out")
    return d


@pytest.fixture(scope="module")
def an(demo):
    return analyze(load_datasets(demo), load_policy(demo))


@pytest.fixture(scope="module")
def files():
    return generate(SEED)


def test_generate_is_deterministic(files):
    assert generate(SEED) == files


def test_other_seed_gives_other_data(files):
    assert generate(SEED + 1) != files


def test_default_seed_value():
    assert SEED == 20261206


def test_generate_does_not_touch_global_random():
    random.seed(5)
    before = random.random()
    random.seed(5)
    generate(SEED)
    assert random.random() == before


def test_file_names(files):
    assert tuple(files) == ("alder_valley.csv", "birchwood.csv", "cedar_point.json",
                            "dogwood_hollow.csv", "policy.toml") == FILES


@pytest.mark.parametrize("name", FILES)
def test_inputs_match_committed(demo, name):
    assert (demo / name).read_bytes() == (ROOT / "examples" / "demo" / name).read_bytes()


@pytest.mark.parametrize("name", OUTPUTS)
def test_outputs_match_committed(demo, name):
    assert (demo / "out" / name).read_bytes() == (
        ROOT / "examples" / "demo" / "out" / name).read_bytes()


def test_html_example_matches(demo):
    assert (demo / "out" / "report.html").read_bytes() == (
        ROOT / "docs" / "example-report.html").read_bytes()


def test_policy_text_matches_constant():
    assert (ROOT / "examples" / "demo" / "policy.toml").read_text(encoding="utf-8") == POLICY_TOML


@pytest.mark.parametrize("seed_offset", [1, 2, 3])
def test_planted_counts_hold_for_other_seeds(tmp_path, seed_offset):
    write_demo(tmp_path, SEED + seed_offset)
    got = {r: 0 for r in RULES}
    for ds in load_datasets(tmp_path):
        for f in validate(ds, load_policy(tmp_path)).flags:
            got[f.rule] += 1
    assert got == {r: PLANTED.get(r, 0) for r in RULES}


@pytest.mark.parametrize("rule,n", sorted(PLANTED.items()))
def test_each_rule_fires_exactly_the_planted_number_of_times(an, rule, n):
    assert sum(f.rule == rule for f in an.flags) == n


def test_every_rule_is_planted():
    assert set(PLANTED) == set(RULES)
    assert all(PLANTED[r] == sum(PLAN[r]) for r in PLAN)


@pytest.mark.parametrize("rule", sorted(PLAN))
@pytest.mark.parametrize("h", [0, 1, 2, 3])
def test_planted_per_file(an, rule, h):
    name = an.names[h]
    assert sum(f.rule == rule and f.file == name for f in an.flags) == PLAN[rule][h]


def test_no_unplanned_rules(an):
    assert {f.rule for f in an.flags} == set(PLANTED)


def test_formats_and_template_versions(an):
    assert [s.source_format for s in an.summaries] == ["csv-tall", "csv-wide", "json", "csv-tall"]
    assert [s.spec for s in an.summaries] == ["v3", "v3", "v3", "v2"]


def test_v3_tall_file_uses_the_cms_v3_header_names(files):
    rows = list(csv.reader(io.StringIO(files["alder_valley.csv"])))
    assert rows[0][:5] == ["hospital_name", "last_updated_on", "version", "location_name",
                           "hospital_address"]
    assert "type_2_npi" in rows[0] and "attester_name" in rows[0] and "license_number|OH" in rows[0]
    assert rows[0][7].startswith("To the best of its knowledge and belief, this hospital")
    assert rows[1][2] == ""  # the planted PT001: blank version
    for col in ("median_amount", "10th_percentile", "90th_percentile", "count",
                "drug_unit_of_measurement", "drug_type_of_measurement"):
        assert col in rows[2]
    assert "estimated_amount" not in rows[2] and "billing_class" not in rows[2]


def test_v2_file_uses_the_cms_v2_header_names(files):
    rows = list(csv.reader(io.StringIO(files["dogwood_hollow.csv"])))
    assert rows[0][3] == "hospital_location" and rows[1][2] == "2.0.0"
    assert rows[0][6].startswith("To the best of its knowledge and belief, the hospital")
    assert "estimated_amount" in rows[2] and "median_amount" not in rows[2]
    assert "type_2_npi" not in rows[0]


def test_fictional_npis_start_with_9(files):
    rows = list(csv.reader(io.StringIO(files["alder_valley.csv"])))
    assert rows[1][6] == "9990000001"


def test_tall_file_shape(files):
    rows = list(csv.reader(io.StringIO(files["alder_valley.csv"])))
    assert rows[0][0] == "hospital_name" and rows[2][0] == "description"
    assert "payer_name" in rows[2] and len(rows) > 300


def test_wide_file_shape(files):
    rows = list(csv.reader(io.StringIO(files["birchwood.csv"])))
    assert "payer_name" not in rows[2]
    head = "standard_charge|Larkspan Health Plan (fictional)|PPO|"
    assert any(c.startswith(head) for c in rows[2])


def test_json_file_shape(files):
    doc = json.loads(files["cedar_point.json"])
    assert len(doc["standard_charge_information"]) > 25 and doc["version"] == "3.0.0"
    assert set(doc["attestation"]) == {"attestation", "confirm_attestation", "attester_name"}
    assert doc["type_2_npi"] == ["9990000003", "9990000004"] and "affirmation" not in doc
    assert any("drug_information" in i for i in doc["standard_charge_information"])


def test_catalog_codes_are_unique_and_cover_three_types():
    assert len({c[0] for c in CATALOG}) == len(CATALOG) == 36
    assert {c[1] for c in CATALOG} == {"CPT", "HCPCS", "MS-DRG"}


def test_hospital_names_say_fictional(an):
    assert all("(fictional)" in s.label for s in an.summaries)
    assert "(fictional)" in ATTESTER


def test_hospitals_overlap_on_codes(an):
    assert len(an.compare) >= 30


def test_planted_outliers_top_the_spread(an):
    top = sorted((s for n in an.names for s in an.spreads[n]), key=lambda s: -s.ratio)[:6]
    assert all(s.ratio > 10 for s in top)


def test_prices_are_positive_in_spread(an):
    assert all(s.minimum > 0 for n in an.names for s in an.spreads[n])


def test_birchwood_priced_above_cedar_point(an):
    high = sum(c.high == "birchwood" for c in an.compare)
    low = sum(c.low == "cedar_point" for c in an.compare)
    assert high > len(an.compare) * 0.8 and low > len(an.compare) * 0.8


def test_shoppable_list_has_a_code_no_file_prices(an):
    miss = [s for s in an.shoppable if all(v is None for v in s.spreads.values())]
    assert [(s.ctype, s.code) for s in miss] == [("CPT", "27447")]
