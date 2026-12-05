"""Read hospital standard-charge files (CSV tall, CSV wide, JSON) and the policy file.

The layouts are modeled on the CMS Hospital Price Transparency template (v2.x). Field names
were written from memory of that template; they were not checked against the CMS repository.
"""

from __future__ import annotations

import csv
import io
import json
import re
import tomllib
from pathlib import Path

from price_transparency.model import DEFAULT_SHOPPABLE, Dataset, Policy, Row

SUFFIXES = (".csv", ".json")
KINDS = {"negotiated_dollar": "dollar", "negotiated_percentage": "pct",
         "negotiated_algorithm": "algo", "methodology": "methodology"}
STD_FIELDS = {"standard_charge|gross", "standard_charge|discounted_cash",
              "standard_charge|min", "standard_charge|max", "standard_charge|methodology",
              "standard_charge|negotiated_dollar", "standard_charge|negotiated_percentage",
              "standard_charge|negotiated_algorithm"}
CODE_COL = re.compile(r"code\|(\d+)$")


class InputError(Exception):
    """Bad input file or option; the CLI prints it and exits 2."""


def parse_money(text: object) -> tuple[float | None, bool]:
    """Return (value, bad). Blank gives (None, False); text that is not a number gives bad."""
    if text is None or isinstance(text, bool):
        return None, text is not None
    s = str(text).strip()
    if not s:
        return None, False
    try:
        v = float(s.replace("$", "").replace(",", ""))
    except ValueError:
        return None, True
    if v != v or v in (float("inf"), float("-inf")):
        return None, True
    return v, False


def _header_key(name: str) -> str:
    n = " ".join(name.strip().lower().split())
    if n.startswith("license_number"):
        return "license_number"
    if n.startswith("to the best of its knowledge"):
        return "affirmation"
    return n


def _prices(raw: dict[str, object]) -> tuple[dict[str, float | None], tuple[str, ...]]:
    vals: dict[str, float | None] = {}
    bad: list[str] = []
    for key, text in raw.items():
        v, is_bad = parse_money(text)
        vals[key] = v
        if is_bad:
            bad.append(key)
    return vals, tuple(bad)


def _read_csv_records(path: Path) -> list[tuple[int, list[str]]]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"{path.name}: cannot read file ({exc})") from exc
    reader = csv.reader(io.StringIO(text, newline=""))
    return [(reader.line_num, r) for r in reader]


def load_csv(path: Path) -> Dataset:
    recs = _read_csv_records(path)
    if len(recs) < 3:
        raise InputError(f"{path.name}: needs a header-name row, a header-value row and a "
                         "column-name row (3 rows at least)")
    names, values = recs[0][1], recs[1][1]
    header = {_header_key(n): (values[i].strip() if i < len(values) else "")
              for i, n in enumerate(names) if n.strip()}
    cols = [c.strip() for c in recs[2][1]]
    lc = [c.lower() for c in cols]
    if "description" not in lc:
        raise InputError(f"{path.name} line {recs[2][0]}: no description column")
    pos: dict[str, int] = {}
    for i, name in enumerate(lc):
        pos.setdefault(name, i)
    code_slots = sorted(int(m.group(1)) for c in lc if (m := CODE_COL.fullmatch(c)))
    wide = "payer_name" not in pos
    groups: dict[tuple[str, str], dict[str, int]] = {}
    bad_cols: list[str] = []
    if wide:
        for i, c in enumerate(cols):
            parts = [p.strip() for p in c.split("|")]
            low = c.lower()
            if low.startswith("standard_charge|") and low not in STD_FIELDS:
                if len(parts) == 4 and parts[3].lower() in KINDS and parts[1] and parts[2]:
                    groups.setdefault((parts[1], parts[2]), {})[KINDS[parts[3].lower()]] = i
                else:
                    bad_cols.append(c)
            elif low.startswith(("estimated_amount|", "additional_payer_notes|")):
                if len(parts) != 3 or not parts[1] or not parts[2]:
                    bad_cols.append(c)

    def cell(r: list[str], name: str) -> str:
        i = pos.get(name)
        return r[i].strip() if i is not None and i < len(r) else ""

    rows: list[Row] = []
    for line, r in recs[3:]:
        if not any(x.strip() for x in r):
            continue
        codes = tuple(
            (cell(r, f"code|{n}"), cell(r, f"code|{n}|type")) for n in code_slots
            if cell(r, f"code|{n}"))
        base = {"gross": cell(r, "standard_charge|gross"),
                "cash": cell(r, "standard_charge|discounted_cash"),
                "minimum": cell(r, "standard_charge|min"),
                "maximum": cell(r, "standard_charge|max")}
        sig = tuple(x.strip() for x in r)
        common = dict(where=f"line {line}", description=cell(r, "description"), codes=codes,
                      billing_class=cell(r, "billing_class"), setting=cell(r, "setting"),
                      modifiers=cell(r, "modifiers"), sig=sig)
        if not wide:
            raw = dict(base, dollar=cell(r, "standard_charge|negotiated_dollar"),
                       percentage=cell(r, "standard_charge|negotiated_percentage"))
            v, bad = _prices(raw)
            rows.append(Row(
                **common, gross=v["gross"], cash=v["cash"], minimum=v["minimum"],
                maximum=v["maximum"], payer=cell(r, "payer_name"), plan=cell(r, "plan_name"),
                dollar=v["dollar"], pct=v["percentage"],
                algo=cell(r, "standard_charge|negotiated_algorithm"),
                methodology=cell(r, "standard_charge|methodology"), bad=bad))
            continue
        made = False
        for (payer, plan), idx in groups.items():
            def g(kind: str, idx: dict[str, int] = idx, r: list[str] = r) -> str:
                return r[idx[kind]].strip() if kind in idx and idx[kind] < len(r) else ""
            if not any(g(k) for k in ("dollar", "pct", "algo", "methodology")):
                continue
            raw = dict(base, dollar=g("dollar"), percentage=g("pct"))
            v, bad = _prices(raw)
            rows.append(Row(
                **common, gross=v["gross"], cash=v["cash"], minimum=v["minimum"],
                maximum=v["maximum"], payer=payer, plan=plan, dollar=v["dollar"],
                pct=v["percentage"], algo=g("algo"), methodology=g("methodology"), bad=bad))
            made = True
        if not made:
            v, bad = _prices(base)
            rows.append(Row(**common, gross=v["gross"], cash=v["cash"], minimum=v["minimum"],
                            maximum=v["maximum"], bad=bad))
    return Dataset(path.stem, "csv-wide" if wide else "csv-tall", header, tuple(rows),
                   tuple(bad_cols))


def _text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, list):
        return "; ".join(_text(x) for x in v)
    return str(v).strip()


def load_json(path: Path) -> Dataset:
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        raise InputError(f"{path.name}: cannot read file ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"{path.name}: invalid JSON ({exc.msg} at line {exc.lineno})") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("standard_charge_information"),
                                                   list):
        raise InputError(f"{path.name}: expected an object with a standard_charge_information "
                         "list")
    lic = doc.get("license_information")
    aff = doc.get("affirmation")
    header = {
        "hospital_name": _text(doc.get("hospital_name")),
        "last_updated_on": _text(doc.get("last_updated_on")),
        "version": _text(doc.get("version")),
        "hospital_location": _text(doc.get("hospital_location")),
        "hospital_address": _text(doc.get("hospital_address")),
        "license_number": _text(lic.get("license_number")) if isinstance(lic, dict) else "",
        "affirmation": _text(aff.get("affirmation")) if isinstance(aff, dict) else "",
    }
    rows: list[Row] = []
    for i, item in enumerate(doc["standard_charge_information"], 1):
        if not isinstance(item, dict):
            continue
        codes = tuple(
            (_text(c.get("code")), _text(c.get("type")))
            for c in item.get("code_information") or [] if isinstance(c, dict)
            and _text(c.get("code")))
        charges = [c for c in item.get("standard_charges") or [] if isinstance(c, dict)]
        for j, ch in enumerate(charges, 1):
            base = {"gross": ch.get("gross_charge"), "cash": ch.get("discounted_cash"),
                    "minimum": ch.get("minimum"), "maximum": ch.get("maximum")}
            payers = [p for p in ch.get("payers_information") or [] if isinstance(p, dict)]
            for k, p in enumerate(payers or [{}], 1):
                raw = dict(base, dollar=p.get("standard_charge_dollar"),
                           percentage=p.get("standard_charge_percentage"))
                v, bad = _prices(raw)
                where = f"item {i} charge {j}" + (f" payer {k}" if payers else "")
                sig = (_text(item.get("description")), codes, _text(ch.get("setting")),
                       _text(ch.get("billing_class")),
                       *(_text(x) for x in raw.values()),
                       _text(p.get("payer_name")), _text(p.get("plan_name")),
                       _text(p.get("standard_charge_algorithm")), _text(p.get("methodology")))
                rows.append(Row(
                    where=where, description=_text(item.get("description")), codes=codes,
                    billing_class=_text(ch.get("billing_class")), setting=_text(ch.get("setting")),
                    gross=v["gross"], cash=v["cash"], minimum=v["minimum"], maximum=v["maximum"],
                    payer=_text(p.get("payer_name")), plan=_text(p.get("plan_name")),
                    dollar=v["dollar"], pct=v["percentage"],
                    algo=_text(p.get("standard_charge_algorithm")),
                    methodology=_text(p.get("methodology")), bad=bad, sig=sig))
    return Dataset(path.stem, "json", header, tuple(rows))


def load_file(path: Path) -> Dataset:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return load_csv(path)
    if suffix == ".json":
        return load_json(path)
    raise InputError(f"{path.name}: unsupported file type (use .csv or .json)")


def find_files(path: Path) -> list[Path]:
    if not path.exists():
        raise InputError(f"{path.name}: no such file or folder")
    if path.is_file():
        return [path]
    files = sorted(p for p in path.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES)
    if not files:
        raise InputError(f"{path.name}: no .csv or .json files found")
    return files


def load_datasets(path: str | Path) -> list[Dataset]:
    return [load_file(p) for p in find_files(Path(path))]


def parse_code_ref(text: str) -> tuple[str, str]:
    t, sep, c = str(text).partition(":")
    if not sep or not t.strip() or not c.strip():
        raise InputError(f"shoppable code {text!r} must look like TYPE:CODE, e.g. CPT:99213")
    return t.strip().upper(), c.strip().upper()


_POLICY_KEYS = {"org_name", "outliers", "shoppable"}


def parse_policy(text: str, source: str = "policy") -> Policy:
    try:
        doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise InputError(f"{source}: invalid TOML ({exc})") from exc
    unknown = set(doc) - _POLICY_KEYS
    if unknown:
        raise InputError(f"{source}: unknown key {sorted(unknown)[0]!r}")
    out = doc.get("outliers", {})
    sh = doc.get("shoppable", {})
    for sec, allowed in ((out, {"z_threshold", "min_rates"}), (sh, {"codes"})):
        bad = set(sec) - allowed
        if bad:
            raise InputError(f"{source}: unknown key {sorted(bad)[0]!r}")
    z = out.get("z_threshold", 3.5)
    n = out.get("min_rates", 5)
    if isinstance(z, bool) or not isinstance(z, (int, float)) or z <= 0:
        raise InputError(f"{source}: z_threshold must be a number above 0")
    if isinstance(n, bool) or not isinstance(n, int) or n < 3:
        raise InputError(f"{source}: min_rates must be a whole number of at least 3")
    codes = sh.get("codes")
    if codes is None:
        shop = DEFAULT_SHOPPABLE
    elif isinstance(codes, list):
        shop = tuple(parse_code_ref(c) for c in codes)
    else:
        raise InputError(f"{source}: shoppable codes must be a list")
    return Policy(org_name=str(doc.get("org_name", "")), outlier_z=float(z), outlier_min_n=n,
                  shoppable=shop)


def load_policy(data_path: str | Path, policy_path: str | None = None) -> Policy:
    p = Path(policy_path) if policy_path else None
    if p is None:
        base = Path(data_path)
        cand = (base if base.is_dir() else base.parent) / "policy.toml"
        if not cand.is_file():
            return Policy()
        p = cand
    elif not p.is_file():
        raise InputError(f"{p.name}: policy file not found")
    try:
        return parse_policy(p.read_text(encoding="utf-8-sig"), p.name)
    except OSError as exc:
        raise InputError(f"{p.name}: cannot read file ({exc})") from exc
