"""Small hand-built datasets for tests. Everything is synthetic."""

from __future__ import annotations

from price_transparency.model import Dataset, Policy, Row
from price_transparency.quality import Validation, validate

GOOD = {"hospital_name": "Test Hospital", "last_updated_on": "2026-01-01", "version": "2.0.0",
        "hospital_location": "Testville", "hospital_address": "1 Test Way",
        "license_number": "L-1", "affirmation": "true"}


class Builder:
    def __init__(self, name: str = "t") -> None:
        self.rows: list[Row] = []
        self.name = name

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
        return Dataset(self.name, "csv-tall", dict(GOOD if header is None else header),
                       tuple(self.rows), bad_columns)

    def validate(self, policy: Policy | None = None, **kw) -> Validation:
        return validate(self.dataset(**kw), policy)

    def rules(self, policy: Policy | None = None, **kw) -> list[str]:
        return [f.rule for f in self.validate(policy, **kw).flags]


def rules_of(v: Validation) -> list[str]:
    return [f.rule for f in v.flags]
