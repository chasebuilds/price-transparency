"""Price spread per code, cash vs negotiated, hospital comparison and the shoppable view."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from price_transparency.model import Dataset, Flag, Policy
from price_transparency.quality import Validation, severity_counts, validate
from price_transparency.stats import median, percentile


@dataclass(frozen=True)
class CodeSpread:
    hospital: str
    ctype: str
    code: str
    description: str
    n: int
    payers: int
    minimum: float
    q1: float
    median: float
    q3: float
    maximum: float
    gross: float | None
    cash: float | None

    @property
    def iqr(self) -> float:
        return self.q3 - self.q1

    @property
    def ratio(self) -> float:
        return self.maximum / self.minimum

    @property
    def cash_vs_median(self) -> float | None:
        return None if self.cash is None else self.cash / self.median


@dataclass(frozen=True)
class CompareRow:
    ctype: str
    code: str
    description: str
    medians: dict[str, float]
    cash: dict[str, float | None]
    low: str
    high: str

    @property
    def ratio(self) -> float:
        return self.medians[self.high] / self.medians[self.low]


@dataclass(frozen=True)
class ShoppableRow:
    ctype: str
    code: str
    description: str
    spreads: dict[str, CodeSpread | None]


@dataclass(frozen=True)
class Summary:
    name: str
    label: str
    source_format: str
    rows_read: int
    rows_used: int
    codes: int
    flags: int
    errors: int
    warnings: int
    spec: str = "v3"


@dataclass(frozen=True)
class Analysis:
    policy: Policy
    names: tuple[str, ...]
    labels: dict[str, str]
    summaries: tuple[Summary, ...]
    flags: tuple[Flag, ...]
    spreads: dict[str, tuple[CodeSpread, ...]]
    compare: tuple[CompareRow, ...]
    shoppable: tuple[ShoppableRow, ...]


def spreads_for(ds: Dataset, v: Validation) -> tuple[CodeSpread, ...]:
    rates: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, r in enumerate(ds.rows):
        if i not in v.excluded and r.primary and r.dollar is not None and r.dollar > 0:
            rates[r.primary].append(i)
    out = []
    for (ctype, code), idx in sorted(rates.items()):
        vals = [ds.rows[i].dollar or 0.0 for i in idx]
        gross: dict[tuple, float] = {}
        cash: dict[tuple, float] = {}
        for i in (j for j, r in enumerate(ds.rows) if r.primary == (ctype, code)
                  and j not in v.excluded):
            r = ds.rows[i]
            if r.gross is not None and r.gross > 0:
                gross.setdefault(r.group_key, r.gross)
            if r.cash is not None and r.cash > 0:
                cash.setdefault(r.group_key, r.cash)
        out.append(CodeSpread(
            hospital=ds.name, ctype=ctype, code=code, description=ds.rows[idx[0]].description,
            n=len(vals), payers=len({(ds.rows[i].payer, ds.rows[i].plan) for i in idx}),
            minimum=min(vals), q1=percentile(vals, 25) or 0.0, median=median(vals) or 0.0,
            q3=percentile(vals, 75) or 0.0, maximum=max(vals),
            gross=median(list(gross.values())), cash=median(list(cash.values()))))
    return tuple(out)


def compare_rows(spreads: dict[str, tuple[CodeSpread, ...]]) -> tuple[CompareRow, ...]:
    by_code: dict[tuple[str, str], dict[str, CodeSpread]] = defaultdict(dict)
    for name, items in spreads.items():
        for s in items:
            by_code[(s.ctype, s.code)][name] = s
    out = []
    for (ctype, code), per in sorted(by_code.items()):
        if len(per) < 2:
            continue
        med = {n: s.median for n, s in per.items()}
        low = min(med, key=lambda n: (med[n], n))
        high = max(med, key=lambda n: (med[n], n))
        desc = next(s.description for s in per.values() if s.description)
        out.append(CompareRow(ctype, code, desc, med, {n: s.cash for n, s in per.items()},
                              low, high))
    return tuple(sorted(out, key=lambda c: (-c.ratio, c.ctype, c.code)))


def shoppable_rows(spreads: dict[str, tuple[CodeSpread, ...]],
                   policy: Policy) -> tuple[ShoppableRow, ...]:
    index = {n: {(s.ctype, s.code): s for s in items} for n, items in spreads.items()}
    out = []
    for ctype, code in policy.shoppable:
        per = {n: idx.get((ctype, code)) for n, idx in index.items()}
        desc = next((s.description for s in per.values() if s and s.description), "")
        out.append(ShoppableRow(ctype, code, desc, per))
    return tuple(out)


def analyze(datasets: list[Dataset], policy: Policy | None = None) -> Analysis:
    pol = policy or Policy()
    flags: list[Flag] = []
    sums = []
    spreads: dict[str, tuple[CodeSpread, ...]] = {}
    for ds in datasets:
        v = validate(ds, pol)
        flags += v.flags
        spreads[ds.name] = spreads_for(ds, v)
        sc = severity_counts(v.flags)
        sums.append(Summary(ds.name, ds.label, ds.source_format, len(ds.rows),
                            len(ds.rows) - len(v.excluded), len(spreads[ds.name]),
                            len(v.flags), sc["error"], sc["warning"], ds.spec))
    return Analysis(pol, tuple(d.name for d in datasets), {d.name: d.label for d in datasets},
                    tuple(sums), tuple(flags), spreads, compare_rows(spreads),
                    shoppable_rows(spreads, pol))
