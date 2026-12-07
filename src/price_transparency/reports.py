"""Text, JSON and CSV reports."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter

from price_transparency.analysis import Analysis, CodeSpread
from price_transparency.model import Flag
from price_transparency.quality import RULES

NOTE = ("Synthetic data only. Flags are for review. Layouts follow the CMS hospital price "
        "transparency templates V3.0.0 and V2.x; this tool does not certify CMS compliance.")
SHOP_NOTE = ("Illustrative list of commonly shoppable codes, set in policy.toml. It is not the "
             "CMS list of 300 shoppable services.")
CASH_NOTE = "Cash vs median: discounted cash price divided by the median negotiated dollar rate."


def money(x: float | None) -> str:
    return "-" if x is None else f"{x:,.2f}"


def ratio(x: float | None) -> str:
    return "-" if x is None else f"{x:.2f}x"


def _csv(rows: list[list[object]], header: list[str]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


SPREAD_HEADER = ["hospital", "code_type", "code", "setting", "modifiers", "billing_class",
                 "description", "rates", "payer_plans", "min",
                 "q1", "median", "q3", "max", "iqr", "max_over_min", "gross", "discounted_cash",
                 "cash_vs_median"]


def _r(x: float | None, nd: int = 2) -> object:
    return "" if x is None else round(x, nd)


def spread_row(s: CodeSpread) -> list[object]:
    return [s.hospital, s.ctype, s.code, s.setting, s.modifiers, s.billing_class,
            s.description, s.n, s.payers, _r(s.minimum),
            _r(s.q1), _r(s.median), _r(s.q3), _r(s.maximum), _r(s.iqr), _r(s.ratio, 3),
            _r(s.gross), _r(s.cash), _r(s.cash_vs_median, 3)]


def spread_csv(an: Analysis) -> str:
    return _csv([spread_row(s) for n in an.names for s in an.spreads[n]], SPREAD_HEADER)


def compare_csv(an: Analysis) -> str:
    rows = []
    for c in an.compare:
        for n in an.names:
            if n in c.medians:
                rows.append([c.ctype, c.code, c.setting, c.modifiers, c.billing_class,
                             c.description, n, _r(c.medians[n]), _r(c.cash[n]),
                             round(c.ratio, 3), c.low, c.high])
    return _csv(rows, ["code_type", "code", "setting", "modifiers", "billing_class",
                       "description", "hospital", "median_negotiated",
                       "discounted_cash", "high_over_low", "lowest_hospital",
                       "highest_hospital"])


def shoppable_csv(an: Analysis) -> str:
    rows = []
    for s in an.shoppable:
        for n in an.names:
            sp = s.spreads.get(n)
            rows.append([s.ctype, s.code, s.setting, s.modifiers, s.billing_class,
                         s.description, n, "yes" if sp else "no",
                         sp.n if sp else "", _r(sp.minimum) if sp else "",
                         _r(sp.median) if sp else "", _r(sp.maximum) if sp else "",
                         _r(sp.cash) if sp else ""])
    return _csv(rows, ["code_type", "code", "setting", "modifiers", "billing_class",
                       "description", "hospital", "found", "rates", "min",
                       "median", "max", "discounted_cash"])


def flag_dict(f: Flag) -> dict[str, str]:
    return {"id": f.id, "rule": f.rule, "severity": f.severity, "file": f.file,
            "where": f.where, "message": f.message}


def flags_csv(flags: list[Flag] | tuple[Flag, ...]) -> str:
    return _csv([[f.file, f.id, f.rule, f.severity, f.where, f.message] for f in flags],
                ["file", "flag_id", "rule", "severity", "where", "message"])


def flags_text(flags: list[Flag] | tuple[Flag, ...]) -> str:
    if not flags:
        return "No flags.\n"
    return "".join(f"{f.file}  {f.id}  {f.severity:<7}  {f.where}: {f.message}\n"
                   for f in flags)


def rule_counts(an: Analysis) -> Counter[str]:
    return Counter(f.rule for f in an.flags)


def to_json(an: Analysis) -> str:
    doc = {
        "note": NOTE,
        "shoppable_note": SHOP_NOTE,
        "hospitals": [
            {"file": s.name, "name": s.label, "format": s.source_format, "template": s.spec,
             "rows_read": s.rows_read,
             "rows_used": s.rows_used, "codes_priced": s.codes, "flags": s.flags,
             "errors": s.errors, "warnings": s.warnings} for s in an.summaries],
        "rules": {r: {"title": t, "severity": sv, "effect": e}
                  for r, (t, sv, e) in RULES.items()},
        "flag_counts": dict(sorted(rule_counts(an).items())),
        "flags": [flag_dict(f) for f in an.flags],
        "spread": [dict(zip(SPREAD_HEADER, spread_row(s), strict=True))
                   for n in an.names for s in an.spreads[n]],
        "compare": [{"code_type": c.ctype, "code": c.code, "setting": c.setting,
                     "modifiers": c.modifiers, "billing_class": c.billing_class,
                     "description": c.description,
                     "median_negotiated": {k: _r(v) for k, v in c.medians.items()},
                     "discounted_cash": {k: _r(v) for k, v in c.cash.items()},
                     "lowest_hospital": c.low, "highest_hospital": c.high,
                     "high_over_low": round(c.ratio, 3)} for c in an.compare],
        "shoppable": [{"code_type": s.ctype, "code": s.code, "setting": s.setting,
                       "modifiers": s.modifiers, "billing_class": s.billing_class,
                       "description": s.description,
                       "hospitals": {n: (None if sp is None else {
                           "rates": sp.n, "min": _r(sp.minimum), "median": _r(sp.median),
                           "max": _r(sp.maximum), "discounted_cash": _r(sp.cash)})
                           for n, sp in s.spreads.items()}} for s in an.shoppable],
    }
    return json.dumps(doc, indent=2) + "\n"


def to_text(an: Analysis, limit: int | None = 12) -> str:
    o = [f"price-transparency report: {an.policy.org_name or 'hospital price files'}", NOTE, ""]
    o.append("Files")
    o.append(f"  {'File':<16}{'Format':<10}{'Spec':<6}{'Rows':>7}{'Used':>7}{'Codes':>7}{'Err':>5}"
             f"{'Warn':>6}  Name")
    for s in an.summaries:
        o.append(f"  {s.name:<16}{s.source_format:<10}{s.spec:<6}{s.rows_read:>7,}{s.rows_used:>7,}"
                 f"{s.codes:>7,}{s.errors:>5}{s.warnings:>6}  {s.label}")
    o += ["", "Flags by rule"]
    counts = rule_counts(an)
    for r, (title, sev, _eff) in RULES.items():
        o.append(f"  {r}  {counts[r]:>4}  {sev:<7}  {title}")
    o += ["", "Widest price spread within a code (max / min of negotiated dollar rates)"]
    o.append(f"  {'File':<16}{'Code':<14}{'Setting':<12}{'Rates':>6}{'Min':>11}{'Median':>11}"
             f"{'Max':>11}{'Ratio':>8}{'Cash/med':>10}")
    allsp = sorted((s for n in an.names for s in an.spreads[n]), key=lambda s: -s.ratio)
    for s in allsp[:limit or None]:
        o.append(f"  {s.hospital:<16}{s.ctype + ' ' + s.code:<14}{s.variant:<12}{s.n:>6}"
                 f"{money(s.minimum):>11}{money(s.median):>11}{money(s.maximum):>11}{ratio(s.ratio):>8}"
                 f"{ratio(s.cash_vs_median):>10}")
    o.append(f"  {CASH_NOTE}")
    if len(an.names) > 1:
        o += ["", f"Hospital comparison on shared codes ({len(an.compare)} codes, widest first)"]
        o.append(f"  {'Code':<14}{'Setting':<12}{'Low':<16}{'High':<16}{'High/low':>9}")
        for c in an.compare[:limit or None]:
            o.append(f"  {c.ctype + ' ' + c.code:<14}{c.variant:<12}{c.low:<16}{c.high:<16}"
                     f"{ratio(c.ratio):>9}")
    o += ["", "Shoppable services (illustrative)", f"  {SHOP_NOTE}"]
    o.append("  " + f"{'Code':<14}{'Setting':<12}" + "".join(f"{n:>16}" for n in an.names))
    for s in an.shoppable:
        cells = "".join(f"{money(sp.median if sp else None):>16}" for sp in s.spreads.values())
        v = s.variant if s.description else "-"
        o.append("  " + f"{s.ctype + ' ' + s.code:<14}{v:<12}" + cells)
    o.append("  (median negotiated dollar rate; - means the code was not found)")
    shown = an.flags[:limit] if limit else an.flags
    o += ["", f"Flags ({len(an.flags)}; showing {len(shown)})"]
    o += [f"  {f.file}  {f.id}  {f.severity:<7}  {f.where}: {f.message}" for f in shown]
    return "\n".join(o) + "\n"
