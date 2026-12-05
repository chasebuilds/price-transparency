import json

import pytest

from price_transparency.loader import (
    InputError,
    find_files,
    load_csv,
    load_datasets,
    load_file,
    load_json,
    load_policy,
    parse_code_ref,
    parse_money,
    parse_policy,
)
from price_transparency.model import DEFAULT_SHOPPABLE

HEAD1 = ("hospital_name,last_updated_on,version,hospital_location,hospital_address,"
         "license_number|XX,affirmation\n")
HEAD2 = "Test Hospital,2026-01-01,2.0.0,Testville,1 Test Way,L-1,true\n"
TALL_COLS = ("description,code|1,code|1|type,billing_class,setting,standard_charge|gross,"
             "standard_charge|discounted_cash,payer_name,plan_name,"
             "standard_charge|negotiated_dollar,standard_charge|negotiated_percentage,"
             "standard_charge|negotiated_algorithm,standard_charge|methodology,"
             "standard_charge|min,standard_charge|max\n")


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize("text,value,bad", [
    ("", None, False), ("   ", None, False), (None, None, False), ("12", 12.0, False),
    ("12.50", 12.5, False), (" 12.5 ", 12.5, False), ("$1,234.50", 1234.5, False),
    ("1,000", 1000.0, False), ("-5", -5.0, False), ("0", 0.0, False), ("0.00", 0.0, False),
    (".5", 0.5, False), ("1e3", 1000.0, False), ("N/A", None, True), ("n/a", None, True),
    ("abc", None, True), ("12 dollars", None, True), ("nan", None, True), ("inf", None, True),
    ("-inf", None, True), ("--5", None, True), ("1.2.3", None, True), ("TBD", None, True),
    (12, 12.0, False), (12.5, 12.5, False), (True, None, True)])
def test_parse_money(text, value, bad):
    assert parse_money(text) == (value, bad)


@pytest.mark.parametrize("text,expected", [
    ("CPT:99213", ("CPT", "99213")), ("cpt:99213", ("CPT", "99213")),
    (" MS-DRG : 470 ", ("MS-DRG", "470")), ("hcpcs:j1100", ("HCPCS", "J1100"))])
def test_parse_code_ref(text, expected):
    assert parse_code_ref(text) == expected


@pytest.mark.parametrize("text", ["99213", "CPT:", ":99213", "", "CPT 99213"])
def test_parse_code_ref_rejects(text):
    with pytest.raises(InputError):
        parse_code_ref(text)


def test_tall_csv(tmp_path):
    p = write(tmp_path / "a.csv", HEAD1 + HEAD2 + TALL_COLS
              + "Visit,99213,CPT,facility,outpatient,300,150,Acme,PPO,200,,,fee schedule,200,210\n"
              + "Visit,99213,CPT,facility,outpatient,300,150,Zed,HMO,,0.5,,percent of total "
                "billed charges,200,210\n")
    ds = load_csv(p)
    assert ds.name == "a" and ds.source_format == "csv-tall"
    assert ds.label == "Test Hospital" and ds.header["license_number"] == "L-1"
    assert len(ds.rows) == 2
    r = ds.rows[0]
    assert (r.description, r.codes, r.gross, r.cash) == ("Visit", (("99213", "CPT"),), 300, 150)
    assert (r.payer, r.plan, r.dollar, r.minimum, r.maximum) == ("Acme", "PPO", 200, 200, 210)
    assert r.where == "line 4" and ds.rows[1].where == "line 5"
    assert ds.rows[1].pct == 0.5 and ds.rows[1].dollar is None
    assert r.sig != ds.rows[1].sig


def test_tall_csv_second_code_slot(tmp_path):
    cols = TALL_COLS.replace("code|1|type,", "code|1|type,code|2,code|2|type,")
    p = write(tmp_path / "a.csv", HEAD1 + HEAD2 + cols
              + "V,99213,CPT,470,MS-DRG,facility,outpatient,1,1,A,B,1,,,,1,1\n")
    r = load_csv(p).rows[0]
    assert r.codes == (("99213", "CPT"), ("470", "MS-DRG"))


def test_tall_csv_bad_number_is_kept_as_flaggable(tmp_path):
    p = write(tmp_path / "a.csv", HEAD1 + HEAD2 + TALL_COLS
              + "V,99213,CPT,facility,outpatient,300,150,A,B,N/A,,,fee schedule,,\n")
    r = load_csv(p).rows[0]
    assert r.dollar is None and r.bad == ("dollar",)


def test_tall_csv_skips_blank_lines(tmp_path):
    p = write(tmp_path / "a.csv", HEAD1 + HEAD2 + TALL_COLS + ",,,,,,,,,,,,,,\n"
              + "V,99213,CPT,facility,outpatient,300,150,A,B,10,,,fee schedule,,\n")
    assert len(load_csv(p).rows) == 1


def test_csv_header_matching_ignores_case_and_bom(tmp_path):
    p = tmp_path / "a.csv"
    p.write_bytes(b"\xef\xbb\xbf" + (HEAD1.upper() + HEAD2 + TALL_COLS.upper()
                                       + "V,99213,CPT,x,y,1,1,A,B,1,,,,,\n").encode())
    ds = load_csv(p)
    assert ds.header["hospital_name"] == "Test Hospital" and len(ds.rows) == 1


def test_csv_attestation_long_name(tmp_path):
    h1 = HEAD1.replace("affirmation", "To the best of its knowledge and belief, this hospital")
    ds = load_csv(write(tmp_path / "a.csv", h1 + HEAD2 + TALL_COLS))
    assert ds.header["affirmation"] == "true"


def test_wide_csv(tmp_path):
    cols = ("description,code|1,code|1|type,billing_class,setting,standard_charge|gross,"
            "standard_charge|discounted_cash,standard_charge|min,standard_charge|max,"
            "standard_charge|Acme|PPO|negotiated_dollar,"
            "standard_charge|Acme|PPO|methodology,estimated_amount|Acme|PPO,"
            "standard_charge|Zed|HMO|negotiated_dollar,"
            "standard_charge|Zed|HMO|negotiated_percentage,standard_charge|Zed|HMO|methodology,"
            "standard_charge|Acme|negotiated_dollar,standard_charge|Zed|HMO|negotiated_rate\n")
    p = write(tmp_path / "w.csv", HEAD1 + HEAD2 + cols
              + "V,99213,CPT,f,o,300,150,100,200,100,fee schedule,100,,0.5,percent of total "
                "billed charges,5,6\n"
              + "V2,99214,CPT,f,o,300,150,,,,,,,,,,\n")
    ds = load_csv(p)
    assert ds.source_format == "csv-wide"
    assert [(r.payer, r.plan) for r in ds.rows] == [("Acme", "PPO"), ("Zed", "HMO"), ("", "")]
    assert ds.rows[0].dollar == 100 and ds.rows[0].methodology == "fee schedule"
    assert ds.rows[1].pct == 0.5 and ds.rows[1].dollar is None
    assert ds.rows[0].where == ds.rows[1].where == "line 4"
    assert ds.rows[0].sig == ds.rows[1].sig
    assert ds.bad_columns == ("standard_charge|Acme|negotiated_dollar",
                              "standard_charge|Zed|HMO|negotiated_rate")


@pytest.mark.parametrize("col", [
    "standard_charge|Acme|negotiated_dollar", "standard_charge|Acme|PPO|bogus",
    "standard_charge|Acme|PPO|negotiated_dollar|extra", "standard_charge||PPO|negotiated_dollar",
    "standard_charge|Acme||negotiated_dollar", "estimated_amount|Acme",
    "additional_payer_notes|Acme", "estimated_amount|Acme||"])
def test_wide_bad_columns(tmp_path, col):
    p = write(tmp_path / "w.csv", HEAD1 + HEAD2 + f"description,code|1,code|1|type,{col}\n"
              + "V,1,CPT,1\n")
    assert load_csv(p).bad_columns == (col,)


@pytest.mark.parametrize("col", [
    "standard_charge|Acme|PPO|negotiated_dollar", "standard_charge|Acme|PPO|negotiated_percentage",
    "standard_charge|Acme|PPO|negotiated_algorithm", "standard_charge|Acme|PPO|methodology",
    "estimated_amount|Acme|PPO", "additional_payer_notes|Acme|PPO", "standard_charge|gross",
    "standard_charge|min", "notes_of_mine"])
def test_wide_good_columns(tmp_path, col):
    p = write(tmp_path / "w.csv", HEAD1 + HEAD2 + f"description,code|1,code|1|type,{col}\n"
              + "V,1,CPT,1\n")
    assert load_csv(p).bad_columns == ()


@pytest.mark.parametrize("text", [
    "", HEAD1, HEAD1 + HEAD2, HEAD1 + HEAD2 + "code|1,payer_name\n"])
def test_csv_errors(tmp_path, text):
    with pytest.raises(InputError):
        load_csv(write(tmp_path / "bad.csv", text))


def test_json(tmp_path):
    doc = {
        "hospital_name": "J", "last_updated_on": "2026-01-01", "version": "2.0.0",
        "hospital_location": ["A", "B"], "hospital_address": ["1 St"],
        "license_information": {"license_number": "L9", "state": "XX"},
        "affirmation": {"affirmation": True, "confirm_affirmation": True},
        "standard_charge_information": [{
            "description": "Visit", "code_information": [{"code": "99213", "type": "CPT"}],
            "standard_charges": [{
                "setting": "outpatient", "billing_class": "facility", "gross_charge": 300,
                "discounted_cash": "150", "minimum": 100, "maximum": 200,
                "payers_information": [
                    {"payer_name": "Acme", "plan_name": "PPO", "methodology": "fee schedule",
                     "standard_charge_dollar": 100},
                    {"payer_name": "Zed", "plan_name": "HMO", "methodology": "other",
                     "standard_charge_dollar": "N/A", "standard_charge_algorithm": "x"}]}]},
            {"description": "No payers", "code_information": [],
             "standard_charges": [{"gross_charge": 5}]}]}
    ds = load_json(write(tmp_path / "j.json", json.dumps(doc)))
    assert ds.source_format == "json" and ds.header["hospital_location"] == "A; B"
    assert ds.header["license_number"] == "L9" and ds.header["affirmation"] == "True"
    assert len(ds.rows) == 3
    a, z, n = ds.rows
    assert (a.payer, a.dollar, a.cash, a.where) == ("Acme", 100, 150, "item 1 charge 1 payer 1")
    assert z.bad == ("dollar",) and z.algo == "x"
    assert n.where == "item 2 charge 1" and n.codes == () and n.gross == 5


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", '{"standard_charge_information": 3}',
                                  "not json"])
def test_json_errors(tmp_path, text):
    with pytest.raises(InputError):
        load_json(write(tmp_path / "bad.json", text))


def test_load_file_dispatch_and_unsupported(tmp_path):
    with pytest.raises(InputError):
        load_file(write(tmp_path / "a.txt", "x"))
    p = write(tmp_path / "A.CSV", HEAD1 + HEAD2 + TALL_COLS)
    assert load_file(p).source_format == "csv-tall"


def test_find_files(tmp_path):
    write(tmp_path / "b.csv", "x")
    write(tmp_path / "a.json", "x")
    write(tmp_path / "policy.toml", "x")
    write(tmp_path / "notes.txt", "x")
    assert [p.name for p in find_files(tmp_path)] == ["a.json", "b.csv"]
    assert find_files(tmp_path / "b.csv") == [tmp_path / "b.csv"]


def test_find_files_errors(tmp_path):
    with pytest.raises(InputError):
        find_files(tmp_path)
    with pytest.raises(InputError):
        find_files(tmp_path / "missing")


def test_load_datasets_folder(tmp_path):
    write(tmp_path / "a.csv", HEAD1 + HEAD2 + TALL_COLS)
    assert [d.name for d in load_datasets(tmp_path)] == ["a"]


def test_policy_defaults():
    p = parse_policy("")
    assert (p.outlier_z, p.outlier_min_n, p.org_name) == (3.5, 5, "")
    assert p.shoppable == DEFAULT_SHOPPABLE


def test_policy_values():
    p = parse_policy('org_name = "X"\n[outliers]\nz_threshold = 5\nmin_rates = 8\n'
                     '[shoppable]\ncodes = ["cpt:1", "MS-DRG:470"]\n')
    assert (p.org_name, p.outlier_z, p.outlier_min_n) == ("X", 5.0, 8)
    assert p.shoppable == (("CPT", "1"), ("MS-DRG", "470"))


@pytest.mark.parametrize("text", [
    "bogus = 1", "[outliers]\nbogus = 1", "[shoppable]\nbogus = 1", "[outliers]\nz_threshold = 0",
    "[outliers]\nz_threshold = -1", "[outliers]\nz_threshold = true",
    '[outliers]\nz_threshold = "x"', "[outliers]\nmin_rates = 2", "[outliers]\nmin_rates = 5.5",
    "[outliers]\nmin_rates = true", '[shoppable]\ncodes = "CPT:1"', "[shoppable]\ncodes = [3]",
    '[shoppable]\ncodes = ["nocolon"]', "this is not toml ="])
def test_policy_errors(text):
    with pytest.raises(InputError):
        parse_policy(text)


def test_policy_empty_shoppable_list_is_allowed():
    assert parse_policy("[shoppable]\ncodes = []\n").shoppable == ()


def test_load_policy_beside_data(tmp_path):
    write(tmp_path / "policy.toml", "[outliers]\nz_threshold = 9\n")
    assert load_policy(tmp_path).outlier_z == 9
    f = write(tmp_path / "a.csv", "x")
    assert load_policy(f).outlier_z == 9


def test_load_policy_missing_file_is_default(tmp_path):
    assert load_policy(tmp_path).outlier_z == 3.5


def test_load_policy_explicit_missing(tmp_path):
    with pytest.raises(InputError):
        load_policy(tmp_path, str(tmp_path / "nope.toml"))


def test_load_policy_explicit(tmp_path):
    p = write(tmp_path / "other.toml", "[outliers]\nz_threshold = 7\n")
    assert load_policy(tmp_path, str(p)).outlier_z == 7
