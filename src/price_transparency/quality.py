"""Validation flags PT001 to PT015. A flag says "review this", not "this is wrong"."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from price_transparency.model import (
    CODE_FORMATS,
    CODE_TYPES,
    DOLLAR_METHODS,
    METHODOLOGIES,
    PERCENT_METHOD,
    REQUIRED_HEADER,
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
}
TOL = 0.005


@dataclass(frozen=True)
class Validation:
    flags: tuple[Flag, ...]
    excluded: frozenset[int]  # row indexes left out of every price statistic


def _fmt(x: float) -> str:
    return f"{x:,.2f}"


def valid_code(code: str, ctype: str) -> str | None:
    """Return a problem text, or None when the pair is acceptable."""
    t = ctype.strip().upper()
    if t not in CODE_TYPES:
        return f"code type {ctype.strip() or '(blank)'!r} is not a recognized type"
    fmt = CODE_FORMATS.get(t)
    if fmt and not fmt.fullmatch(code.strip().upper()):
        return f"code {code.strip()!r} does not look like a {t} code"
    return None


def _first(vals: list[float | None]) -> float | None:
    return next((v for v in vals if v is not None), None)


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
    for f in REQUIRED_HEADER:
        if not ds.header.get(f, "").strip():
            add("PT001", "header", f"required header field {f} is missing or empty")
    if ds.header.get("affirmation", "").strip().lower() not in {"true", "yes", "y", "1", "x"}:
        add("PT002", "header", "attestation is missing or not affirmed")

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
        if not r0.codes:
            add("PT004", r0.where, f"no code for {r0.description or '(no description)'!r}")
            code_bad.add(key)
            continue
        probs = [p for c, t in r0.codes if (p := valid_code(c, t))]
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

    bad_rate: set[int] = set()
    for i, r in enumerate(rows):
        if i in excluded:
            continue
        if (r.dollar is not None or r.pct is not None or r.algo) and (
                not r.payer.strip() or not r.plan.strip()):
            add("PT008", r.where, "negotiated rate has no payer or plan name")
            bad_rate.add(i)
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
    if m == "other" and not (r.algo or dollar_ok or pct_ok):
        probs.append("methodology is other but no algorithm is described")
    return probs


def severity_counts(flags: tuple[Flag, ...] | list[Flag]) -> dict[str, int]:
    c = Counter(f.severity for f in flags)
    return {"error": c["error"], "warning": c["warning"]}

