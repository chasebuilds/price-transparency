import math

import pytest

from price_transparency.stats import (
    MIN_LOG_SPREAD,
    log_robust_z,
    mad,
    median,
    percentile,
    robust_z,
)

XS = [10, 20, 30, 40, 50]


@pytest.mark.parametrize("q,expected", [(0, 10), (10, 14), (25, 20), (40, 26), (50, 30),
                                        (60, 34), (75, 40), (90, 46), (100, 50)])
def test_percentile_of_five(q, expected):
    assert percentile(XS, q) == pytest.approx(expected)


@pytest.mark.parametrize("q", [-1, -0.001, 100.001, 101, 500])
def test_percentile_rejects_out_of_range(q):
    with pytest.raises(ValueError):
        percentile(XS, q)


@pytest.mark.parametrize("q", [0, 25, 50, 90, 100])
def test_percentile_empty_is_none(q):
    assert percentile([], q) is None


@pytest.mark.parametrize("q", [0, 33, 50, 100])
def test_percentile_single_value(q):
    assert percentile([7.5], q) == 7.5


def test_percentile_ignores_input_order():
    assert percentile([50, 10, 40, 20, 30], 90) == pytest.approx(46)


@pytest.mark.parametrize("values,expected", [
    ([1], 1), ([1, 3], 2), ([3, 1, 2], 2), ([1, 2, 3, 4], 2.5), ([5, 5, 5], 5),
    ([-2, 2], 0), ([0.1, 0.2, 0.3], 0.2), ([100, 120, 140, 160, 200], 140)])
def test_median(values, expected):
    assert median(values) == pytest.approx(expected)


def test_median_empty():
    assert median([]) is None


@pytest.mark.parametrize("values,expected", [
    ([1, 2, 3, 4, 5], 1), ([5, 5, 5, 5], 0), ([1, 1, 2, 2, 4, 6, 9], 1), ([0, 10], 5)])
def test_mad(values, expected):
    assert mad(values) == pytest.approx(expected)


def test_mad_empty():
    assert mad([]) is None


@pytest.mark.parametrize("x,center,spread,expected", [
    (10, 10, 1, 0.0), (11, 10, 1, 0.6745), (9, 10, 1, -0.6745), (12, 10, 2, 0.6745),
    (20, 10, 5, 1.349)])
def test_robust_z(x, center, spread, expected):
    assert robust_z(x, center, spread) == pytest.approx(expected)


@pytest.mark.parametrize("spread", [0, -1, -0.5])
def test_robust_z_zero_spread_is_none(spread):
    assert robust_z(5, 4, spread) is None


def test_log_robust_z_hand_example():
    zs = log_robust_z([90, 100, 100, 110, 1000])
    assert zs[4] == pytest.approx(0.6745 * math.log(10) / MIN_LOG_SPREAD)
    assert round(zs[4], 1) == 15.5
    assert zs[3] == pytest.approx(0.6745 * math.log(1.1) / MIN_LOG_SPREAD)
    assert zs[1] == zs[2] == 0


def test_log_robust_z_floor_applies_to_tight_clusters():
    zs = log_robust_z([100, 100, 100, 100, 105])
    assert zs[4] == pytest.approx(0.6745 * math.log(1.05) / MIN_LOG_SPREAD)
    assert abs(zs[4]) < 1


@pytest.mark.parametrize("n", [1, 2, 3, 7])
def test_log_robust_z_length(n):
    assert len(log_robust_z([50.0 + i for i in range(n)])) == n


def test_log_robust_z_empty():
    assert log_robust_z([]) == []


def test_log_robust_z_is_symmetric_in_ratio():
    zs = log_robust_z([100, 100, 100, 200, 50])
    assert zs[3] == pytest.approx(-zs[4])


@pytest.mark.parametrize("mult", [1.2, 1.5, 2, 3, 10, 50])
def test_bigger_multiples_give_bigger_z(mult):
    base = [100, 100, 100, 100, 100]
    a = log_robust_z(base + [100 * mult])[-1]
    b = log_robust_z(base + [100 * mult * 2])[-1]
    assert b > a
