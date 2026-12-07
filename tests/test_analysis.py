import pytest
from helpers import Builder

from price_transparency.analysis import analyze, compare_rows, spreads_for
from price_transparency.model import Policy
from price_transparency.quality import validate


def spreads(b):
    ds = b.dataset()
    return spreads_for(ds, validate(ds))


def hand_example():
    b = Builder()
    b.many([100, 120, 140, 160, 200], cash=112.0, gross=500.0)
    return b


def test_spread_hand_example():
    (s,) = spreads(hand_example())
    assert (s.n, s.minimum, s.q1, s.median, s.q3, s.maximum) == (5, 100, 120, 140, 160, 200)
    assert s.iqr == 40 and s.ratio == 2.0
    assert s.cash == 112 and s.gross == 500
    assert s.cash_vs_median == pytest.approx(0.8)
    assert (s.ctype, s.code, s.payers) == ("CPT", "99213", 5)


def test_error_flagged_rows_are_left_out():
    b = hand_example()
    b.add(dollar=0.0)
    b.add(payer="", plan="", dollar=1.0)
    (s,) = spreads(b)
    assert s.n == 5 and s.minimum == 100


def test_warning_rows_stay_in():
    b = hand_example()
    b.add(dollar=9000.0)  # PT013 outlier is only a warning
    (s,) = spreads(b)
    assert s.n == 6 and s.maximum == 9000


def test_bad_code_rows_are_left_out():
    b = Builder()
    b.many([100, 110], codes=(("99213", "CPTX"),))
    assert spreads(b) == ()


def test_percentage_only_rates_are_not_in_the_spread():
    b = Builder()
    b.add(dollar=None, pct=0.5, methodology="percent of total billed charges")
    assert spreads(b) == ()


@pytest.mark.parametrize("cash,expected", [(None, None), (0.0, None), (70.0, 0.5)])
def test_cash_vs_median(cash, expected):
    b = Builder()
    b.many([140, 140], cash=cash)
    (s,) = spreads(b)
    assert s.cash_vs_median == pytest.approx(expected) if expected else s.cash_vs_median is None


def test_codes_are_separate():
    b = Builder()
    b.many([100, 110], codes=(("99213", "CPT"),))
    b.many([200, 210], codes=(("99214", "CPT"),), description="B")
    assert [(s.code, s.median) for s in spreads(b)] == [("99213", 105), ("99214", 205)]


def test_type_and_code_are_normalized():
    b = Builder()
    b.add(codes=(("j1100", "hcpcs"),), dollar=5.0)
    (s,) = spreads(b)
    assert (s.ctype, s.code) == ("HCPCS", "J1100")


def test_gross_is_taken_once_per_item_not_per_payer_row():
    b = Builder()
    b.many([100, 110, 120], gross=500.0)
    b.many([100, 110, 120], gross=900.0, description="B", codes=(("99213", "CPT"),))
    (s,) = spreads(b)
    assert s.gross == 700


def make_hospitals():
    a, c = Builder("a"), Builder("c")
    a.many([100, 100], codes=(("99213", "CPT"),), cash=80.0)
    a.many([50, 50], codes=(("99214", "CPT"),), description="B")
    c.many([150, 150], codes=(("99213", "CPT"),), cash=120.0)
    c.many([70, 70], codes=(("97110", "CPT"),), description="C")
    return a, c


def test_compare_shared_codes_only():
    a, c = make_hospitals()
    sp = {"a": spreads(a), "c": spreads(c)}
    (row,) = compare_rows(sp)
    assert (row.code, row.low, row.high) == ("99213", "a", "c")
    assert row.ratio == pytest.approx(1.5)
    assert row.medians == {"a": 100, "c": 150} and row.cash == {"a": 80, "c": 120}


def test_compare_single_file_is_empty():
    assert compare_rows({"a": spreads(make_hospitals()[0])}) == ()


def test_compare_sorted_widest_first():
    a, c = Builder("a"), Builder("c")
    for code, x, y in (("99213", 100, 110), ("99214", 100, 300), ("99215", 100, 200)):
        a.many([x, x], codes=((code, "CPT"),), description=code)
        c.many([y, y], codes=((code, "CPT"),), description=code)
    rows = compare_rows({"a": spreads(a), "c": spreads(c)})
    assert [r.code for r in rows] == ["99214", "99215", "99213"]


def test_compare_three_files():
    bs = [Builder(n) for n in "abc"]
    for b, x in zip(bs, (100, 200, 150), strict=True):
        b.many([x, x])
    rows = compare_rows({b.name: spreads(b) for b in bs})
    assert (rows[0].low, rows[0].high, rows[0].ratio) == ("a", "b", 2.0)


def test_analyze_end_to_end():
    a, c = make_hospitals()
    an = analyze([a.dataset(), c.dataset()], Policy(shoppable=(("CPT", "99213"), ("CPT", "1"))))
    assert an.names == ("a", "c") and len(an.summaries) == 2
    assert an.summaries[0].rows_read == 4 and an.summaries[0].codes == 2
    assert len(an.compare) == 1
    s1, s2 = an.shoppable
    assert s1.spreads["a"].median == 100 and s1.spreads["c"].median == 150
    assert s2.spreads == {"a": None, "c": None} and s2.description == ""


def test_summary_counts_flags_by_severity():
    b = Builder()
    b.add(gross=None)  # warning
    b.add(description="B", dollar=0.0)  # error
    (s,) = analyze([b.dataset()]).summaries
    assert (s.errors, s.warnings, s.flags) == (1, 1, 2) and s.rows_used == 1


def test_shoppable_description_comes_from_a_file():
    a, c = make_hospitals()
    an = analyze([a.dataset(), c.dataset()], Policy(shoppable=(("CPT", "99214"),)))
    assert an.shoppable[0].description == "B"
    assert an.shoppable[0].spreads["c"] is None


def test_labels_use_header_name():
    a = Builder("a")
    a.add()
    assert analyze([a.dataset()]).labels == {"a": "Test Hospital"}


def test_settings_and_modifiers_are_not_pooled():
    b = Builder()
    b.many([100, 110], cash=90.0)
    b.many([5000, 5500], setting="inpatient", cash=4000.0)
    b.many([40, 44], modifiers="26", cash=30.0)
    got = {(s.setting, s.modifiers): (s.n, s.minimum, s.maximum, s.cash) for s in spreads(b)}
    assert got == {("outpatient", ""): (2, 100, 110, 90.0),
                   ("inpatient", ""): (2, 5000, 5500, 4000.0),
                   ("outpatient", "26"): (2, 40, 44, 30.0)}


def test_modifier_order_and_case_do_not_split_a_key():
    b = Builder()
    b.add(dollar=100.0, modifiers="26|tc")
    b.add(dollar=120.0, modifiers="TC, 26")
    (s,) = spreads(b)
    assert s.n == 2 and s.modifiers == "26|TC"


def test_compare_needs_the_same_setting():
    a, c = Builder("a"), Builder("c")
    a.many([100, 100])
    c.many([300, 300], setting="inpatient")
    assert compare_rows({"a": spreads(a), "c": spreads(c)}) == ()
    c.many([150, 150])
    (row,) = compare_rows({"a": spreads(a), "c": spreads(c)})
    assert row.setting == "outpatient" and row.ratio == 1.5


def test_outlier_pool_is_per_setting():
    b = Builder()
    b.many([100, 105, 110, 95, 100, 102])
    b.add(dollar=5000.0, setting="inpatient")  # pooled with outpatient, this would be PT013
    assert "PT013" not in b.rules()
    b.add(dollar=5000.0)
    assert "PT013" in b.rules()
