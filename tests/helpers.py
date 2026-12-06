"""Small hand-built datasets for tests. Everything is synthetic."""

from __future__ import annotations

from dataclasses import replace

from price_transparency.model import Dataset, Policy, Row
from price_transparency.quality import Validation, validate

GOOD = {"hospital_name": "Test Hospital", "last_updated_on": "2026-01-01", "version": "3.0.0",
        "location_name": "Testville", "hospital_address": "1 Test Way",
        "type_2_npi": "9990000001", "license_number": "L-1", "license_state": "OH",
        "attestation": "true", "attester_name": "Test Attester"}


class Builder:
    def __init__(self, name: str = "t", spec: str = "v3", auto_minmax: bool = True) -> None:
        self.rows: list[Row] = []
        self.name = name
        self.spec = spec
        self.auto_minmax = auto_minmax  # fill min and max from the dollar rates when both blank

    def add(self, **kw) -> Row:
        n = len(self.rows) + 4
        d = dict(where=f"line {n}", description="Item A", codes=(("99213", "CPT"),),
                 billing_class="facility", setting="outpatient", gross=300.0, cash=150.0,
                 payer=f"Payer{n}", plan="PPO", dollar=200.0, methodology="fee schedule")
        d.update(kw)
        d.setdefault("sig", (d["where"],))
        r = Row(**d)
        self.rows.append(r)
        return r

    def many(self, dollars: list[float], **kw) -> list[Row]:
        return [self.add(dollar=x, **kw) for x in dollars]

    def dataset(self, header: dict[str, str] | None = None,
                bad_columns: tuple[str, ...] = ()) -> Dataset:
        rows = list(self.rows)
        if self.auto_minmax:
            by: dict[tuple, list[float]] = {}
            for r in rows:
                if r.dollar is not None and r.dollar > 0:
                    by.setdefault(r.group_key, []).append(r.dollar)
            rows = [replace(r, minimum=min(by[r.group_key]), maximum=max(by[r.group_key]))
                    if r.group_key in by and r.minimum is None and r.maximum is None else r
                    for r in rows]
        return Dataset(self.name, "csv-tall", dict(GOOD if header is None else header),
                       tuple(rows), bad_columns, self.spec)

    def validate(self, policy: Policy | None = None, **kw) -> Validation:
        return validate(self.dataset(**kw), policy)

    def rules(self, policy: Policy | None = None, **kw) -> list[str]:
        return [f.rule for f in self.validate(policy, **kw).flags]


def rules_of(v: Validation) -> list[str]:
    return [f.rule for f in v.flags]
