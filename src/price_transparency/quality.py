"""Validation flags PT001 to PT022. A flag says "review this", not "this is wrong"."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime

from price_transparency.model import (
    CODE_FORMATS,
    CODE_TYPES,
    CODE_TYPES_V2,
    COUNT_PATTERN,
    DOLLAR_METHODS,
    DRUG_TYPES,
    HEADER_LABELS_V2,
    METHODOLOGIES,
    PERCENT_METHOD,
    REQUIRED_HEADER_V2,
    REQUIRED_HEADER_V3,
    STATES,
    Dataset,
    Flag,
    Policy,
    Row,
    norm_method,
)
from price_transparency.stats import log_robust_z, median

# rule -> (title, severity, effect)
RULES: dict[str, tuple[str, str, str]] = {
    "PT001": ("Required header field missing", "warning", "none"),
    "PT002": ("Attestation missing or not affirmed", "warning", "none"),
    "PT003": ("Item description missing", "warning", "none"),
    "PT004": ("Code missing", "error", "row"),
    "PT005": ("Code type invalid or code does not fit its type", "error", "row"),
    "PT006": ("Gross charge missing", "warning", "none"),
    "PT007": ("Discounted cash price missing", "warning", "none"),
    "PT008": ("Negotiated rate with no payer or plan", "error", "rate"),
    "PT009": ("Methodology inconsistent with the rate given", "warning", "none"),
    "PT010": ("Minimum or maximum does not match the payer rates", "warning", "none"),
    "PT011": ("Price is zero or negative", "error", "rate"),
    "PT012": ("Duplicate row", "error", "row"),
    "PT013": ("Implausible outlier within its code", "warning", "none"),
    "PT014": ("Wide-format column does not parse to payer and plan", "warning", "none"),
    "PT015": ("Price text is not a number", "warning", "none"),
    "PT016": ("Drug item missing unit or type of measurement", "warning", "none"),
    "PT017": ("Allowed amount data missing for a rate", "warning", "none"),
    "PT018": ("Allowed-amount percentiles out of order", "warning", "none"),
    "PT019": ("Count of allowed amounts has an invalid value", "warning", "none"),
    "PT020": ("Type 2 NPI is not 10 digits", "warning", "none"),
    "PT021": ("Last updated date is not a valid date", "warning", "none"),
    "PT022": ("Minimum or maximum missing although dollar rates are given", "warning", "none"),
}
NPI = re.compile(r"\d{10}")
TOL = 0.005


@dataclass(frozen=True)
class Validation:
    flags: tuple[Flag, ...]
    excluded: frozenset[int]  # row indexes left out of every price statistic


def _fmt(x: float) -> str:
    return f"{x:,.2f}"


def valid_code(code: str, ctype: str, spec: str = "v3") -> str | None:
    """Return a problem text, or None when the pair is acceptable."""
    t = ctype.strip().upper()
    if t not in (CODE_TYPES_V2 if spec == "v2" else CODE_TYPES):
        return f"code type {ctype.strip() or '(blank)'!r} is not a recognized type"
    fmt = CODE_FORMATS.get(t)
    if fmt and not fmt.fullmatch(code.strip().upper()):
        return f"code {code.strip()!r} does not look like a {t} code"
    return None


def _first(vals: list):
    return next((v for v in vals if v is not None and v != ""), None)


def _valid_date(text: str) -> bool:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):  # ISO 8601, or M/D/YYYY and MM/DD/YYYY (also accepted)
        try:
            datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
        return True
    return False


def validate(ds: Dataset, policy: Policy | None = None) -> Validation:
    pol = policy or Policy()
    flags: list[Flag] = []
    counts: Counter[str] = Counter()

    def add(rule: str, where: str, message: str) -> None:
        counts[rule] += 1
        flags.append(Flag(rule, f"{rule}-{counts[rule]:03d}", RULES[rule][1], ds.name, where,
                          message))

    rows = ds.rows
    # file level
    v2 = ds.spec == "v2"
    for f in REQUIRED_HEADER_V2 if v2 else REQUIRED_HEADER_V3:
        if not ds.header.get(f, "").strip():
            label = HEADER_LABELS_V2.get(f, f) if v2 else f
            add("PT001", "header", f"required header field {label} is missing or empty")
    state = ds.header.get("license_state", "").strip().upper()
    if state not in STATES:
        add("PT001", "header", "license state is missing or not a two-letter state code "
            "(the header should read license_number|STATE)")
    if ds.header.get("attestation", "").strip().lower() not in {"true", "yes", "y", "1", "x"}:
        add("PT002", "header", "attestation is missing or not affirmed")
    if not v2 and not ds.header.get("attester_name", "").strip():
        add("PT002", "header", "attester name is missing")
    updated = ds.header.get("last_updated_on", "").strip()
    if updated and not _valid_date(updated):
        add("PT021", "header", f"last_updated_on {updated!r} is not YYYY-MM-DD "
            "(M/D/YYYY is also accepted)")
    npis = [x.strip() for x in ds.header.get("type_2_npi", "").split("|") if x.strip()]
    for n in npis if not v2 else []:
        if not NPI.fullmatch(n):
            add("PT020", "header", f"type_2_npi {n!r} is not 10 digits")

    # groups and exclusions
    excluded: set[int] = set()
    seen: dict[tuple, str] = {}
    dup_where: set[str] = set()
    dups: list[int] = []
    for i, r in enumerate(rows):
        first = seen.setdefault(r.sig, r.where) if r.sig else r.where
        if first != r.where:
            dups.append(i)
            excluded.add(i)
    groups: dict[tuple, list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if i not in excluded:
            groups[r.group_key].append(i)

    for key, idx in groups.items():
        r0 = rows[idx[0]]
        if not key[0].strip():
            add("PT003", r0.where, "item description is missing")
    code_bad: set[tuple] = set()
    for key, idx in groups.items():
        r0 = rows[idx[0]]
        if not any(c.strip() for c, _t in r0.codes):
            add("PT004", r0.where, f"no code for {r0.description or '(no description)'!r}")
            code_bad.add(key)
            continue
        lone = [t.strip() for c, t in r0.codes if not c.strip()]
        if lone:
            add("PT004", r0.where, f"code type {lone[0]!r} has no code")
            code_bad.add(key)
            continue
        probs = [p for c, t in r0.codes if (p := valid_code(c, t, ds.spec))]
        if probs:
            add("PT005", r0.where, "; ".join(probs))
            code_bad.add(key)
    for key in code_bad:
        excluded.update(groups[key])
    for idx in groups.values():
        r0 = rows[idx[0]]
        if _first([rows[i].gross for i in idx]) is None:
            add("PT006", r0.where, "gross charge is missing")
        if _first([rows[i].cash for i in idx]) is None:
            add("PT007", r0.where, "discounted cash price is missing")

    for key, idx in groups.items():
        if key in code_bad:
            continue
        r0 = rows[idx[0]]
        unit = _first([rows[i].drug_unit for i in idx])
        dtype = _first([rows[i].drug_type.strip() for i in idx])
        unit_bad = any("drug_unit" in rows[i].bad for i in idx)
        probs = []
        if any(t.strip().upper() == "NDC" for _c, t in r0.codes) or unit is not None or dtype:
            if unit is None and not unit_bad:
                probs.append("drug unit of measurement is missing")
            if not dtype:
                probs.append("drug type of measurement is missing")
            elif dtype.upper() not in DRUG_TYPES:
                probs.append(f"drug type of measurement {dtype!r} is not one of "
                             f"{', '.join(sorted(DRUG_TYPES))}")
        if probs:
            add("PT016", r0.where, "; ".join(probs))

    bad_rate: set[int] = set()
    for i, r in enumerate(rows):
        if i in excluded:
            continue
        has_rate = r.dollar is not None or r.pct is not None or r.algo
        if has_rate and (not r.payer.strip() or not r.plan.strip()):
            add("PT008", r.where, "negotiated rate has no payer or plan name")
            bad_rate.add(i)
        elif not r.has_rate and (r.payer.strip() or r.plan.strip()):
            add("PT008", r.where, "payer or plan is named but no negotiated dollar amount, "
                "percentage or algorithm is given")
    for i, r in enumerate(rows):
        if i in excluded or i in bad_rate:
            continue
        zero = [n for n, v in (("dollar amount", r.dollar), ("percentage", r.pct))
                if v is not None and v <= 0]
        if zero:
            add("PT011", r.where, f"negotiated {' and '.join(zero)} is zero or negative")
            bad_rate.add(i)
    for key, idx in groups.items():
        if key in code_bad:
            continue
        r0 = rows[idx[0]]
        for name in ("gross", "cash", "minimum", "maximum"):
            v = _first([getattr(rows[i], name) for i in idx])
            if v is not None and v <= 0:
                add("PT011", r0.where, f"{name} price is zero or negative")
    for i in dups:
        r = rows[i]
        if r.where not in dup_where:
            dup_where.add(r.where)
            add("PT012", r.where, f"same content as {seen[r.sig]}")
    excluded.update(bad_rate)

    for i, r in enumerate(rows):
        if i in dups or not (r.has_rate or r.methodology.strip()):
            continue
        probs = _method_problems(r)
        if probs:
            add("PT009", r.where, "; ".join(probs))

    for key, idx in groups.items():
        if key in code_bad:
            continue
        r0 = rows[idx[0]]
        rates = [rows[i].dollar for i in idx
                 if i not in excluded and rows[i].dollar is not None]
        probs = []
        mins = {rows[i].minimum for i in idx if rows[i].minimum is not None}
        maxs = {rows[i].maximum for i in idx if rows[i].maximum is not None}
        if rates:
            lo, hi = min(rates), max(rates)
            probs += [f"minimum {_fmt(m)} differs from the lowest payer rate {_fmt(lo)}"
                      for m in sorted(mins) if abs(m - lo) > TOL]
            probs += [f"maximum {_fmt(m)} differs from the highest payer rate {_fmt(hi)}"
                      for m in sorted(maxs) if abs(m - hi) > TOL]
        if mins and maxs and min(mins) > max(maxs) + TOL:
            probs.append("minimum is above maximum")
        if probs:
            add("PT010", r0.where, "; ".join(probs))
        if rates and not (mins and maxs):
            gone = " and ".join(n for n, got in (("minimum", mins), ("maximum", maxs))
                                if not got)
            add("PT022", r0.where, f"payer dollar rates are given but the {gone} is missing")

    pools: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, r in enumerate(rows):
        if i not in excluded and r.dollar is not None and r.dollar > 0 and r.primary:
            pools[r.primary].append(i)
    out_idx: list[tuple[int, float, float]] = []
    for idx in pools.values():
        if len(idx) < pol.outlier_min_n:
            continue
        vals = [rows[i].dollar or 0.0 for i in idx]
        zs = log_robust_z(vals)
        med = median(vals) or 0.0
        out_idx += [(i, z, med) for i, z in zip(idx, zs, strict=True)
                    if z is not None and abs(z) > pol.outlier_z]
    for i, z, med in sorted(out_idx):
        r = rows[i]
        add("PT013", r.where, f"{r.payer} / {r.plan} rate {_fmt(r.dollar or 0)} vs code median "
            f"{_fmt(med)} (robust z {z:+.1f} on log price)")

    for i, r in enumerate(rows):
        if i in dups:
            continue
        probs = _allowed_problems(r, ds.spec)
        if probs:
            add("PT017", r.where, "; ".join(probs))
        if None not in (r.p10, r.median, r.p90) and not r.p10 <= r.median <= r.p90:
            add("PT018", r.where, f"10th percentile {_fmt(r.p10)}, median {_fmt(r.median)} and "
                f"90th percentile {_fmt(r.p90)} are not in order")
        c = " ".join(r.count.lower().split())
        if c and not COUNT_PATTERN.fullmatch(c):
            add("PT019", r.where, f"count {r.count.strip()!r} must be 0, 1 through 10, or a "
                "whole number of 11 or more with no separators")

    for c in ds.bad_columns:
        add("PT014", "header", f"column {c!r} does not parse to payer, plan and field")
    for r in rows:
        if r.bad:
            add("PT015", r.where, f"price text is not a number in: {', '.join(r.bad)}")

    flags.sort(key=lambda f: (f.rule, f.id))
    return Validation(tuple(flags), frozenset(excluded))


def _method_problems(r: Row) -> list[str]:
    m = norm_method(r.methodology)
    probs: list[str] = []
    if not m:
        if r.has_rate:
            probs.append("a rate is given with no methodology")
        return probs
    if m not in METHODOLOGIES:
        return [f"methodology {r.methodology.strip()!r} is not recognized"]
    dollar_ok = r.dollar is not None or "dollar" in r.bad
    pct_ok = r.pct is not None or "percentage" in r.bad
    if m in DOLLAR_METHODS and not dollar_ok:
        probs.append(f"methodology is {m} but no dollar amount is given")
    if m == PERCENT_METHOD and not pct_ok:
        probs.append("methodology is a percentage but no percentage is given")
    if m == "other" and not r.notes.strip():
        probs.append("methodology is other but the notes do not explain it")
    return probs


def _allowed_problems(r: Row, spec: str) -> list[str]:
    """Allowed-amount data a percentage or algorithm rate needs (V3.0.0 or V2.x)."""
    has_pa = r.pct is not None or bool(r.algo.strip()) or "percentage" in r.bad
    probs: list[str] = []
    if spec == "v2":
        if has_pa and r.dollar is None and r.estimated is None and "dollar" not in r.bad \
                and "estimated" not in r.bad:
            probs.append("a percentage or algorithm rate has no estimated_amount")
        return probs
    c = " ".join(r.count.lower().split())
    if has_pa and not c:
        probs.append("a percentage or algorithm rate has no count of allowed amounts")
    if c == "0":
        if not r.notes.strip():
            probs.append("count is 0 but the notes give no explanation")
    elif c or has_pa:
        missing = [n for n, v, key in (("median_amount", r.median, "median"),
                                       ("10th_percentile", r.p10, "p10"),
                                       ("90th_percentile", r.p90, "p90"))
                   if v is None and key not in r.bad]
        if missing:
            probs.append(f"{', '.join(missing)} missing")
    return probs


def severity_counts(flags: tuple[Flag, ...] | list[Flag]) -> dict[str, int]:
    c = Counter(f.severity for f in flags)
    return {"error": c["error"], "warning": c["warning"]}

