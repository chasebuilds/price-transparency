import pytest
from helpers import GOOD, Builder

from price_transparency.model import REQUIRED_HEADER_V2, REQUIRED_HEADER_V3, Policy
from price_transparency.quality import RULES, valid_code


def test_clean_data_has_no_flags():
    b = Builder()
    b.many([100, 105, 110, 120, 130])
    assert b.rules() == []


@pytest.mark.parametrize("rule", list(RULES))
def test_every_rule_has_title_severity_effect(rule):
    title, sev, effect = RULES[rule]
    assert title and sev in {"error", "warning"} and effect in {"none", "row", "rate"}
    assert (sev == "error") == (effect in {"row", "rate"})


def test_rule_ids_run_pt001_to_pt022():
    assert list(RULES) == [f"PT{n:03d}" for n in range(1, 23)]


# PT001 / PT002
@pytest.mark.parametrize("field", REQUIRED_HEADER_V3)
@pytest.mark.parametrize("value", ["", "   ", None])
def test_pt001_missing_or_blank_header_field(field, value):
    h = dict(GOOD)
    if value is None:
        del h[field]
    else:
        h[field] = value
    b = Builder()
    b.add()
    flags = [f for f in b.validate(header=h).flags if f.rule == "PT001"]
    assert len(flags) == 1 and field in flags[0].message and flags[0].where == "header"


def test_pt001_two_fields_two_flags():
    h = dict(GOOD, version="", hospital_name="")
    b = Builder()
    b.add()
    assert b.rules(header=h) == ["PT001", "PT001"]


@pytest.mark.parametrize("value", ["true", "True", "TRUE", "yes", "Y", "1", "x", " true "])
def test_pt002_affirmed(value):
    b = Builder()
    b.add()
    assert "PT002" not in b.rules(header=dict(GOOD, attestation=value))


@pytest.mark.parametrize("value", ["", "false", "no", "0", "n", "maybe"])
def test_pt002_not_affirmed(value):
    b = Builder()
    b.add()
    assert b.rules(header=dict(GOOD, attestation=value)) == ["PT002"]


def test_pt002_missing_key():
    h = dict(GOOD)
    del h["attestation"]
    b = Builder()
    b.add()
    assert b.rules(header=h) == ["PT002"]


# PT003
@pytest.mark.parametrize("desc", ["", "   "])
def test_pt003_blank_description(desc):
    b = Builder()
    b.many([100, 110, 120], description=desc)
    flags = b.validate().flags
    assert [f.rule for f in flags] == ["PT003"]  # once per item, not per payer row


def test_pt003_present_description():
    b = Builder()
    b.add(description="x")
    assert b.rules() == []


# PT004 / PT005
@pytest.mark.parametrize("code,ctype,ok", [
    ("99213", "CPT", True), ("9921F", "CPT", True), ("9921T", "CPT", True),
    ("9921U", "CPT", True), ("00100", "CPT", True), ("99213", "cpt", True),
    ("9921", "CPT", False), ("992134", "CPT", False), ("9921X", "CPT", False),
    ("A9213", "CPT", False), ("", "CPT", False),
    ("J1100", "HCPCS", True), ("A0425", "HCPCS", True), ("V2020", "HCPCS", True),
    ("G0008", "HCPCS", True), ("j1100", "HCPCS", True), ("W1100", "HCPCS", False),
    ("J110", "HCPCS", False), ("J11000", "HCPCS", False), ("11000", "HCPCS", False),
    ("470", "MS-DRG", True), ("001", "MS-DRG", True), ("47", "MS-DRG", False),
    ("4700", "MS-DRG", False), ("47Z", "MS-DRG", False), ("A70", "MS-DRG", False),
    ("anything", "LOCAL", True), ("X-1", "CDM", True), ("12345", "NDC", True),
    ("250", "APR-DRG", True), ("1", "RC", True), ("Z99", "ICD", True),
    ("470", "CPTX", False), ("470", "", False), ("470", "DRG-X", False),
    ("470", "MSDRG", False), ("99213", "Cpt ", True), ("99213", " HCPCS", False),
    ("123", "APC", True), ("123", "HIPPS", True), ("123", "EAPG", True), ("123", "CDT", True)])
def test_valid_code(code, ctype, ok):
    assert (valid_code(code, ctype) is None) is ok


def test_pt004_no_code():
    b = Builder()
    b.many([100, 110], codes=())
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT004"]
    assert v.excluded == {0, 1}


@pytest.mark.parametrize("codes", [(("99213", "CPTX"),), (("9921X", "CPT"),),
                                   (("99213", ""),), (("99213", "CPT"), ("47", "MS-DRG"))])
def test_pt005_bad_code(codes):
    b = Builder()
    b.many([100, 110], codes=codes)
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT005"]
    assert v.excluded == {0, 1}


def test_pt005_names_the_problem():
    b = Builder()
    b.add(codes=(("99213", "CPTX"),))
    assert "CPTX" in b.validate().flags[0].message


def test_two_codes_both_valid():
    b = Builder()
    b.add(codes=(("99213", "CPT"), ("470", "MS-DRG")))
    assert b.rules() == []


# PT006 / PT007
def test_pt006_gross_missing_on_every_row_flags_once():
    b = Builder()
    b.many([100, 110, 120], gross=None)
    assert b.rules() == ["PT006"]


def test_pt006_one_row_has_gross_is_fine():
    b = Builder()
    b.add(gross=None)
    b.add(gross=300.0)
    assert b.rules() == []


def test_pt007_cash_missing():
    b = Builder()
    b.many([100, 110, 120], cash=None)
    assert b.rules() == ["PT007"]


def test_pt006_pt007_separate_items_each_flag():
    b = Builder()
    b.add(description="A", gross=None)
    b.add(description="B", gross=None)
    assert b.rules() == ["PT006", "PT006"]


# PT008
@pytest.mark.parametrize("payer,plan", [("", "PPO"), ("Acme", ""), ("", ""), ("  ", "PPO"),
                                        ("Acme", "  ")])
def test_pt008_missing_payer_or_plan(payer, plan):
    b = Builder()
    b.add(payer=payer, plan=plan)
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT008"] and v.excluded == {0}


@pytest.mark.parametrize("kw", [{"dollar": None, "pct": 0.5}, {"dollar": None, "algo": "x"},
                                {"dollar": 5.0}])
def test_pt008_any_rate_kind_counts(kw):
    b = Builder()
    b.add(payer="", plan="", methodology="", **kw)
    assert "PT008" in b.rules()


def test_pt008_item_row_without_rate_is_fine():
    b = Builder()
    b.add(payer="", plan="", dollar=None, methodology="")
    assert b.rules() == []


# PT009
@pytest.mark.parametrize("method,kw,flagged", [
    ("fee schedule", {"dollar": 5.0}, False),
    ("case rate", {"dollar": 5.0}, False),
    ("per diem", {"dollar": 5.0}, False),
    ("Fee   Schedule", {"dollar": 5.0}, False),
    ("percent of total billed charges", {"dollar": None, "pct": 0.5}, False),
    ("percent of total billed charges", {"dollar": 5.0, "pct": 0.5}, False),
    ("other", {"dollar": None, "algo": "formula", "notes": "explained"}, False),
    ("other", {"dollar": 5.0, "notes": "explained"}, False),
    ("other", {"dollar": None, "pct": 0.4, "notes": "explained"}, False),
    ("other", {"dollar": 5.0, "algo": "formula"}, True),
    ("", {"dollar": 5.0}, True),
    ("", {"dollar": None, "pct": 0.5}, True),
    ("", {"dollar": None, "algo": "x"}, True),
    ("fee schedule", {"dollar": None, "pct": 0.5}, True),
    ("case rate", {"dollar": None, "algo": "x"}, True),
    ("per diem", {"dollar": None}, True),
    ("percent of total billed charges", {"dollar": 5.0}, True),
    ("other", {"dollar": None}, True),
    ("surprise billing", {"dollar": 5.0}, True),
    ("fee schedule", {"dollar": None, "bad": ("dollar",)}, False),
    ("percent of total billed charges", {"dollar": None, "bad": ("percentage",)}, False),
    ("", {"dollar": None, "bad": ("dollar",)}, True)])
def test_pt009_methodology(method, kw, flagged):
    b = Builder()
    b.add(methodology=method, **kw)
    assert ("PT009" in [f.rule for f in b.validate().flags]) is flagged


def test_pt009_methodology_with_no_rate_still_checked():
    b = Builder()
    b.add(payer="", plan="", dollar=None, methodology="fee schedule")
    assert b.rules() == ["PT009"]


def test_pt009_no_rate_no_methodology_is_fine():
    b = Builder()
    b.add(payer="", plan="", dollar=None, methodology="")
    assert b.rules() == []


# PT010
@pytest.mark.parametrize("mn,mx,flagged", [
    (100.0, 140.0, False), (None, None, False), (100.0, None, False), (None, 140.0, False),
    (100.004, 140.004, False), (100.0, 139.996, False),
    (50.0, 140.0, True), (100.0, 150.0, True), (110.0, 140.0, True), (100.0, 130.0, True),
    (101.0, 140.0, True), (100.0, 139.0, True), (0.0, 0.0, True), (150.0, 90.0, True)])
def test_pt010_min_max(mn, mx, flagged):
    b = Builder()
    b.many([100, 120, 140], minimum=mn, maximum=mx)
    got = [f.rule for f in b.validate().flags]
    assert ("PT010" in got) is flagged
    if flagged:
        assert got.count("PT010") == 1


def test_pt010_ignores_excluded_rates():
    b = Builder(auto_minmax=False)
    b.many([100, 120, 140], minimum=100.0, maximum=140.0)
    b.add(dollar=0.0)  # PT011, left out of the min and max check
    b.add(payer="", plan="", dollar=9999.0)  # PT008
    assert "PT010" not in b.rules()


def test_pt010_skipped_without_dollar_rates():
    b = Builder()
    b.add(dollar=None, pct=0.5, methodology="percent of total billed charges", minimum=1.0,
          median=90.0, p10=70.0, p90=120.0, count="30")
    assert b.rules() == []


def test_pt010_message_names_both_numbers():
    b = Builder()
    b.many([100, 140], minimum=50.0, maximum=140.0)
    msg = b.validate().flags[0].message
    assert "50.00" in msg and "100.00" in msg


# PT011
@pytest.mark.parametrize("dollar,flagged", [(0.0, True), (-1.0, True), (-0.01, True),
                                            (0.01, False), (1.0, False), (1e6, False)])
def test_pt011_dollar(dollar, flagged):
    b = Builder()
    b.add(dollar=dollar)
    got = b.rules()
    assert ("PT011" in got) is flagged
    assert b.validate().excluded == ({0} if flagged else frozenset())


@pytest.mark.parametrize("pct,flagged", [(0.0, True), (-0.5, True), (0.5, False)])
def test_pt011_percentage(pct, flagged):
    b = Builder()
    b.add(dollar=None, pct=pct, methodology="percent of total billed charges")
    assert ("PT011" in b.rules()) is flagged


@pytest.mark.parametrize("field", ["gross", "cash", "minimum", "maximum"])
@pytest.mark.parametrize("value", [0.0, -3.0])
def test_pt011_item_level_prices(field, value):
    b = Builder()
    b.many([100, 110], **{field: value})
    assert "PT011" in b.rules()


# PT012
def test_pt012_duplicate_rows():
    b = Builder()
    b.add(sig=("same",))
    b.add(sig=("same",))
    b.add(sig=("same",))
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT012", "PT012"]
    assert v.excluded == {1, 2}
    assert "line 4" in v.flags[0].message


def test_pt012_expanded_wide_rows_count_once():
    b = Builder()
    b.add(where="line 4", sig=("w",), payer="A")
    b.add(where="line 4", sig=("w",), payer="B")
    b.add(where="line 5", sig=("w",), payer="A")
    b.add(where="line 5", sig=("w",), payer="B")
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT012"] and v.excluded == {2, 3}


def test_pt012_different_sigs_are_not_duplicates():
    b = Builder()
    b.add(sig=("a",))
    b.add(sig=("b",))
    assert b.rules() == []


def test_pt012_empty_sig_never_matches():
    b = Builder()
    b.add(sig=())
    b.add(sig=())
    assert b.rules() == []


# PT013
def test_pt013_flags_high_outlier():
    b = Builder()
    b.many([100, 105, 110, 120, 130, 5000])
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT013"] and "5,000.00" in v.flags[0].message
    assert v.excluded == frozenset()


def test_pt013_flags_low_outlier():
    b = Builder()
    b.many([100, 105, 110, 120, 130, 5])
    assert b.rules() == ["PT013"]


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_pt013_needs_min_rates(n):
    b = Builder()
    b.many([100.0] * (n - 1) + [9000.0])
    assert b.rules() == []


def test_pt013_min_rates_is_configurable():
    b = Builder()
    b.many([100, 100, 100, 9000])
    assert b.rules(Policy(outlier_min_n=4)) == ["PT013"]


@pytest.mark.parametrize("z,flagged", [(3.5, True), (10.0, True), (30.0, False)])
def test_pt013_threshold(z, flagged):
    b = Builder()
    b.many([100, 100, 100, 100, 100, 1000])  # z = 0.6745 * ln 10 / 0.1 = 15.5
    assert (b.rules(Policy(outlier_z=z)) == ["PT013"]) is flagged


@pytest.mark.parametrize("dollars", [[100, 105, 110, 120, 130, 140], [100] * 6,
                                     [50, 60, 70, 80, 90, 100, 110], [100, 100, 100, 100, 104]])
def test_pt013_quiet_on_ordinary_spread(dollars):
    b = Builder()
    b.many(dollars)
    assert b.rules() == []


def test_pt013_is_per_code():
    b = Builder()
    b.many([100, 100, 100, 100, 100], codes=(("99213", "CPT"),))
    b.many([9000, 9000, 9000, 9000, 9000], codes=(("99214", "CPT"),), description="B")
    assert b.rules() == []


def test_pt013_ignores_rates_already_excluded():
    b = Builder()
    b.many([100, 100, 100, 100, 100], minimum=100.0, maximum=100.0)
    b.add(payer="", plan="", dollar=9999.0, minimum=100.0, maximum=100.0)
    assert b.rules() == ["PT008"]


# PT014 / PT015
def test_pt014_one_flag_per_bad_column():
    b = Builder()
    b.add()
    v = b.validate(bad_columns=("a|b", "c|d"))
    assert [f.rule for f in v.flags] == ["PT014", "PT014"]
    assert "'a|b'" in v.flags[0].message


def test_pt015_not_a_number():
    b = Builder()
    b.add(dollar=None, bad=("dollar",))
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT015"] and "dollar" in v.flags[0].message
    assert v.excluded == frozenset()


# structure
def test_flag_ids_count_up_per_rule():
    b = Builder()
    for k in range(3):
        b.add(description=f"d{k}", gross=None)
    assert [f.id for f in b.validate().flags] == ["PT006-001", "PT006-002", "PT006-003"]


def test_flags_sorted_by_rule():
    b = Builder()
    b.add(gross=None)
    b.add(description="", dollar=0.0)
    got = b.rules(header=dict(GOOD, version=""))
    assert got == sorted(got)


@pytest.mark.parametrize("rule", ["PT001", "PT004", "PT011"])
def test_flag_severity_matches_table(rule):
    b = Builder()
    b.add(codes=())
    b.add(description="B", dollar=0.0)
    f = next(x for x in b.validate(header=dict(GOOD, version="")).flags if x.rule == rule)
    assert f.severity == RULES[rule][1]


def test_flag_carries_file_and_where():
    b = Builder(name="myfile")
    b.add(gross=None)
    f = b.validate().flags[0]
    assert (f.file, f.where) == ("myfile", "line 4")


# V3.0.0 and V2.x rules, PT001 to PT002 variants and PT016 to PT022
def test_pt001_v2_requires_no_npi_and_names_hospital_location():
    h = dict(GOOD, version="2.0.0", location_name="")
    del h["type_2_npi"]
    b = Builder(spec="v2")
    b.add()
    flags = [f for f in b.validate(header=h).flags if f.rule == "PT001"]
    assert len(flags) == 1 and "hospital_location" in flags[0].message
    assert list(REQUIRED_HEADER_V2) == [f for f in REQUIRED_HEADER_V3 if f != "type_2_npi"]


@pytest.mark.parametrize("state", ["", "XX", "Ohio", "[state]"])
def test_pt001_license_state_must_be_a_state_code(state):
    b = Builder()
    b.add()
    got = [f for f in b.validate(header=dict(GOOD, license_state=state)).flags]
    assert [f.rule for f in got] == ["PT001"] and "license state" in got[0].message


def test_pt001_blank_license_number_is_allowed():
    b = Builder()
    b.add()
    assert b.rules(header=dict(GOOD, license_number="")) == []


def test_pt002_v3_needs_attester_name_but_v2_does_not():
    b = Builder()
    b.add()
    assert b.rules(header=dict(GOOD, attester_name="")) == ["PT002"]
    b2 = Builder(spec="v2")
    b2.add()
    assert b2.rules(header=dict(GOOD, attester_name="")) == []


@pytest.mark.parametrize("npi,flagged", [
    ("9990000001", False), ("9990000001|9990000002", False), ("999000000", True),
    ("99900000011", True), ("999000000A", True), ("9990000001|123", True)])
def test_pt020_type_2_npi_is_10_digits(npi, flagged):
    b = Builder()
    b.add()
    assert ("PT020" in b.rules(header=dict(GOOD, type_2_npi=npi))) is flagged


def test_pt020_not_checked_for_v2():
    b = Builder(spec="v2")
    b.add()
    assert "PT020" not in b.rules(header=dict(GOOD, type_2_npi="12"))


@pytest.mark.parametrize("date,flagged", [
    ("2026-11-02", False), ("11/2/2026", False), ("11/02/2026", False), ("2026-13-02", True),
    ("2026-11-31", True), ("Nov 2 2026", True), ("20261102", True)])
def test_pt021_date_format(date, flagged):
    b = Builder()
    b.add()
    assert ("PT021" in b.rules(header=dict(GOOD, last_updated_on=date))) is flagged


def test_pt004_code_type_without_code():
    b = Builder()
    b.many([100, 110], codes=(("99213", "CPT"), ("", "NDC")))
    assert b.rules() == ["PT004"]


@pytest.mark.parametrize("kw,flagged", [
    ({"drug_unit": 1.0, "drug_type": "ME"}, False),
    ({"drug_unit": None, "drug_type": "ME"}, True),
    ({"drug_unit": 1.0, "drug_type": ""}, True),
    ({"drug_unit": 1.0, "drug_type": "XX"}, True),
    ({"drug_unit": None, "drug_type": ""}, True)])
def test_pt016_ndc_needs_unit_and_type(kw, flagged):
    b = Builder()
    b.many([100, 110], codes=(("99999-0001-01", "NDC"),), **kw)
    got = b.rules()
    assert got == (["PT016"] if flagged else [])


def test_pt016_not_raised_for_a_non_drug_item():
    b = Builder()
    b.many([100, 110])
    assert "PT016" not in b.rules()


PCT = {"dollar": None, "pct": 0.5, "methodology": "percent of total billed charges",
       "minimum": 80.0, "maximum": 90.0}


def test_pt017_v3_percentage_rate_needs_count_and_percentiles():
    b = Builder()
    b.add(**PCT)
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT017"]
    assert "count" in v.flags[0].message and "median_amount" in v.flags[0].message


def test_pt017_v3_complete_allowed_amounts_pass():
    b = Builder()
    b.add(**PCT, median=90.0, p10=70.0, p90=120.0, count="25")
    assert b.rules() == []


def test_pt017_v3_count_without_median():
    b = Builder()
    b.add(count="25")
    assert b.rules() == ["PT017"]


def test_pt017_v3_count_zero_needs_notes_but_no_percentiles():
    b = Builder()
    b.add(**PCT, count="0")
    assert b.rules() == ["PT017"]
    b2 = Builder()
    b2.add(**PCT, count="0", notes="no remittances in the period")
    assert b2.rules() == []


def test_pt017_v2_percentage_needs_estimated_amount_unless_dollar_given():
    b = Builder(spec="v2")
    b.add(**PCT)
    assert b.rules() == ["PT017"]
    b2 = Builder(spec="v2")
    b2.add(**PCT, estimated=88.0)
    assert b2.rules() == []
    b3 = Builder(spec="v2")
    b3.add(**dict(PCT, dollar=85.0, minimum=85.0, maximum=85.0))
    assert b3.rules() == []


@pytest.mark.parametrize("p10,med,p90,flagged", [
    (70.0, 90.0, 120.0, False), (90.0, 90.0, 90.0, False), (120.0, 90.0, 70.0, True),
    (100.0, 90.0, 120.0, True), (70.0, 90.0, 80.0, True)])
def test_pt018_percentile_order(p10, med, p90, flagged):
    b = Builder()
    b.add(median=med, p10=p10, p90=p90, count="25")
    assert ("PT018" in b.rules()) is flagged


@pytest.mark.parametrize("count,flagged", [
    ("0", False), ("1 through 10", False), ("11", False), ("2025", False), ("1 Through 10", False),
    ("1,250", True), ("5", True), ("10", True), ("many", True), ("1.5", True), ("011", True)])
def test_pt019_count_values(count, flagged):
    b = Builder()
    b.add(median=90.0, p10=70.0, p90=120.0, count=count, notes="n")
    assert ("PT019" in b.rules()) is flagged


def test_pt022_min_and_max_missing_with_dollar_rates():
    b = Builder(auto_minmax=False)
    b.many([100, 120, 140])
    v = b.validate()
    assert [f.rule for f in v.flags] == ["PT022"] and "minimum and maximum" in v.flags[0].message
    b2 = Builder(auto_minmax=False)
    b2.many([100, 120, 140], minimum=100.0)
    assert "maximum is missing" in b2.validate().flags[0].message


def test_pt008_payer_named_with_no_rate():
    b = Builder()
    b.add(dollar=None, methodology="")
    assert b.rules() == ["PT008"]
