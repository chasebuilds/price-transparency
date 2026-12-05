import csv
import io
import json

import pytest
from helpers import Builder

from price_transparency.analysis import analyze
from price_transparency.model import Policy
from price_transparency.quality import RULES
from price_transparency.reports import (
    NOTE,
    SHOP_NOTE,
    SPREAD_HEADER,
    compare_csv,
    flag_dict,
    flags_csv,
    flags_text,
    money,
    ratio,
    shoppable_csv,
    spread_csv,
    to_json,
    to_text,
)


@pytest.fixture(scope="module")
def an():
    a, c = Builder("a"), Builder("c")
    a.many([100, 120, 140, 160, 200], cash=112.0)
    a.add(description="B", codes=(("99214", "CPT"),), gross=None, dollar=50.0)
    c.many([150, 170, 190, 210, 250], cash=140.0)
    return analyze([a.dataset(), c.dataset()], Policy(
        org_name="Org <x>", shoppable=(("CPT", "99213"), ("CPT", "99214"), ("CPT", "27447"))))


def parse(text):
    return list(csv.DictReader(io.StringIO(text)))


@pytest.mark.parametrize("x,expected", [(None, "-"), (0, "0.00"), (1234.5, "1,234.50"),
                                        (0.005, "0.01"), (1e6, "1,000,000.00")])
def test_money(x, expected):
    assert money(x) == expected


@pytest.mark.parametrize("x,expected", [(None, "-"), (1, "1.00x"), (2.345, "2.35x"),
                                        (0.8, "0.80x")])
def test_ratio(x, expected):
    assert ratio(x) == expected


def test_spread_csv_header_and_rows(an):
    text = spread_csv(an)
    assert text.splitlines()[0] == ",".join(SPREAD_HEADER)
    rows = parse(text)
    assert [r["hospital"] for r in rows] == ["a", "a", "c"]
    r = rows[0]
    assert (r["code"], r["median"], r["iqr"], r["max_over_min"]) == ("99213", "140.0", "40.0",
                                                                      "2.0")
    assert r["cash_vs_median"] == "0.8" and rows[1]["gross"] == ""


def test_compare_csv(an):
    rows = parse(compare_csv(an))
    assert [r["hospital"] for r in rows] == ["a", "c"]
    assert rows[0]["code"] == "99213" and rows[0]["high_over_low"] == "1.357"
    assert (rows[0]["lowest_hospital"], rows[0]["highest_hospital"]) == ("a", "c")


def test_shoppable_csv(an):
    rows = parse(shoppable_csv(an))
    assert len(rows) == 6
    found = {(r["code"], r["hospital"]): r for r in rows}
    assert found[("99213", "a")]["found"] == "yes" and found[("99213", "a")]["median"] == "140.0"
    assert found[("99214", "c")]["found"] == "no" and found[("99214", "c")]["median"] == ""
    assert found[("27447", "a")]["found"] == "no"


def test_flags_csv_and_text(an):
    rows = parse(flags_csv(an.flags))
    assert rows and rows[0]["flag_id"].startswith("PT")
    assert set(rows[0]) == {"file", "flag_id", "rule", "severity", "where", "message"}
    assert "PT006-001" in flags_text(an.flags)
    assert flags_text([]) == "No flags.\n"


def test_flag_dict_keys(an):
    assert set(flag_dict(an.flags[0])) == {"id", "rule", "severity", "file", "where", "message"}


def test_json_structure(an):
    doc = json.loads(to_json(an))
    assert set(doc) == {"note", "shoppable_note", "hospitals", "rules", "flag_counts", "flags",
                        "spread", "compare", "shoppable"}
    assert doc["note"] == NOTE and doc["shoppable_note"] == SHOP_NOTE
    assert set(doc["rules"]) == set(RULES)
    assert doc["flag_counts"] == {"PT006": 1}
    assert len(doc["hospitals"]) == 2 and len(doc["spread"]) == 3
    assert doc["compare"][0]["median_negotiated"] == {"a": 140.0, "c": 190.0}
    assert doc["shoppable"][2]["hospitals"] == {"a": None, "c": None}


def test_text_sections(an):
    t = to_text(an)
    for s in ("Files", "Flags by rule", "Widest price spread", "Hospital comparison",
              "Shoppable services (illustrative)", "Flags (1; showing 1)", NOTE, SHOP_NOTE):
        assert s in t
    assert t.endswith("\n") and "\r" not in t


@pytest.mark.parametrize("rule", list(RULES))
def test_text_lists_every_rule(an, rule):
    assert f"  {rule} " in to_text(an)


def test_text_single_file_has_no_comparison():
    b = Builder()
    b.add()
    assert "Hospital comparison" not in to_text(analyze([b.dataset()]))


def test_text_limit(an):
    full, one = to_text(an, 0 or None), to_text(an, 1)
    assert len(one) < len(full) and "showing 1" in one


def test_text_is_deterministic(an):
    assert to_text(an) == to_text(an) and to_json(an) == to_json(an)


def test_text_shows_dash_for_missing_shoppable(an):
    line = next(x for x in to_text(an).splitlines() if "CPT 27447" in x)
    assert line.split()[-2:] == ["-", "-"]
