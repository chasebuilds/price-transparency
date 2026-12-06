"""Read hospital standard-charge files (CSV tall, CSV wide, JSON) and the policy file.

The layouts follow the CMS Hospital Price Transparency templates V3.0.0 (the default) and V2.x
as published in github.com/CMSgov/hospital-price-transparency (checked 2026-12-05). The version
is read from the `version` cell (CSV) or field (JSON); a blank or unrecognized version falls
back to the column or field names, then to V3.0.0. Names from the older V2.x layout
(`hospital_location`, `affirmation`, `estimated_amount`) are read when the file is V2.x. The
optional `billing_class` CSV column is read when present.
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
# wide-layout columns of the form NAME|PAYER|PLAN
PLAN_FIELDS = {"median_amount": "median", "10th_percentile": "p10", "90th_percentile": "p90",
               "count": "count", "estimated_amount": "estimated",
               "additional_payer_notes": "notes"}
ROW_MAKERS = ("dollar", "pct", "algo", "methodology", "median", "p10", "p90", "count",
              "estimated")
STD_FIELDS = {"standard_charge|gross", "standard_charge|discounted_cash",
              "standard_charge|min", "standard_charge|max", "standard_charge|methodology",
              "standard_charge|negotiated_dollar", "standard_charge|negotiated_percentage",
              "standard_charge|negotiated_algorithm"}
CODE_COL = re.compile(r"code\|(\d+)$")
V2_HINTS = {"hospital_location", "affirmation", "estimated_amount"}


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


def detect_spec(version: str, names: set[str]) -> str:
    """"v2" for template V2.x, else "v3". The version text wins; names break a tie."""
    v = version.strip().lower().lstrip("v")
    if v.startswith("2"):
        return "v2"
    if v.startswith("3"):
        return "v3"
    if names & V2_HINTS and not names & {"location_name", "type_2_npi", "attester_name"}:
        return "v2"
    return "v3"


def _header_key(name: str) -> str:
    n = " ".join(name.strip().lower().split())
    if n.startswith("license_number"):
        return "license_number"
    if n.startswith("to the best of its knowledge") or n == "affirmation":
        return "attestation"
    if n == "hospital_location":
        return "location_name"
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


def _join(*parts: str) -> str:
    return "; ".join(p for p in (x.strip() for x in parts) if p)


def load_csv(path: Path) -> Dataset:
    recs = _read_csv_records(path)
    if len(recs) < 3:
        raise InputError(f"{path.name}: needs a header-name row, a header-value row and a "
                         "column-name row (3 rows at least)")
    names, values = recs[0][1], recs[1][1]
    header = {_header_key(n): (values[i].strip() if i < len(values) else "")
              for i, n in enumerate(names) if n.strip()}
    for n in names:
        if n.strip().lower().startswith("license_number|"):
            header["license_state"] = n.split("|", 1)[1].strip().upper()
    raw_names = {" ".join(n.strip().lower().split()) for n in names}
    cols = [c.strip() for c in recs[2][1]]
    lc = [c.lower() for c in cols]
    if "description" not in lc:
        raise InputError(f"{path.name} line {recs[2][0]}: no description column")
    spec = detect_spec(header.get("version", ""), raw_names | set(lc))
    pos: dict[str, int] = {}
    for i, name in enumerate(lc):
        pos.setdefault(name, i)
    code_slots = sorted({int(m.group(1)) for c in lc if (m := CODE_COL.match(c))
                         or (m := re.fullmatch(r"code\|(\d+)\|type", c))})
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
            elif parts[0].lower() in PLAN_FIELDS and len(parts) > 1:
                if len(parts) == 3 and parts[1] and parts[2]:
                    groups.setdefault((parts[1], parts[2]), {})[
                        PLAN_FIELDS[parts[0].lower()]] = i
                else:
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
            if cell(r, f"code|{n}") or cell(r, f"code|{n}|type"))
        base = {"gross": cell(r, "standard_charge|gross"),
                "cash": cell(r, "standard_charge|discounted_cash"),
                "minimum": cell(r, "standard_charge|min"),
                "maximum": cell(r, "standard_charge|max"),
                "drug_unit": cell(r, "drug_unit_of_measurement")}
        sig = tuple(x.strip() for x in r)
        common = dict(where=f"line {line}", description=cell(r, "description"), codes=codes,
                      billing_class=cell(r, "billing_class"), setting=cell(r, "setting"),
                      modifiers=cell(r, "modifiers"), sig=sig,
                      drug_type=cell(r, "drug_type_of_measurement"))
        generic = cell(r, "additional_generic_notes")

        def mk(payer: str, plan: str, g, generic: str = generic, common: dict = common,
               base: dict = base) -> Row:
            raw = dict(base, dollar=g("dollar"), percentage=g("pct"), median=g("median"),
                       p10=g("p10"), p90=g("p90"), estimated=g("estimated"))
            v, bad = _prices(raw)
            return Row(
                **common, gross=v["gross"], cash=v["cash"], minimum=v["minimum"],
                maximum=v["maximum"], payer=payer, plan=plan, dollar=v["dollar"],
                pct=v["percentage"], algo=g("algo"), methodology=g("methodology"),
                drug_unit=v["drug_unit"], median=v["median"], p10=v["p10"], p90=v["p90"],
                count=g("count"), estimated=v["estimated"],
                notes=_join(g("notes"), generic), bad=bad)

        if not wide:
            tall = {"dollar": "standard_charge|negotiated_dollar",
                    "pct": "standard_charge|negotiated_percentage",
                    "algo": "standard_charge|negotiated_algorithm",
                    "methodology": "standard_charge|methodology", "median": "median_amount",
                    "p10": "10th_percentile", "p90": "90th_percentile", "count": "count",
                    "estimated": "estimated_amount", "notes": "additional_payer_notes"}
            rows.append(mk(cell(r, "payer_name"), cell(r, "plan_name"),
                           lambda k, r=r, tall=tall: cell(r, tall[k])))
            continue
        made = False
        for (payer, plan), idx in groups.items():
            def g(kind: str, idx: dict[str, int] = idx, r: list[str] = r) -> str:
                return r[idx[kind]].strip() if kind in idx and idx[kind] < len(r) else ""
            if not any(g(k) for k in ROW_MAKERS):
                continue
            rows.append(mk(payer, plan, g))
            made = True
        if not made:
            rows.append(mk("", "", lambda k: ""))
    return Dataset(path.stem, "csv-wide" if wide else "csv-tall", header, tuple(rows),
                   tuple(bad_cols), spec)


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
    att = doc.get("attestation") if isinstance(doc.get("attestation"), dict) else None
    if att is None and isinstance(doc.get("affirmation"), dict):
        att = doc["affirmation"]  # V2.x name
    att = att or {}
    confirm = att.get("confirm_attestation", att.get("confirm_affirmation"))
    names = set(doc)
    spec = detect_spec(_text(doc.get("version")), names)
    header = {
        "hospital_name": _text(doc.get("hospital_name")),
        "last_updated_on": _text(doc.get("last_updated_on")),
        "version": _text(doc.get("version")),
        "location_name": _text(doc.get("location_name", doc.get("hospital_location"))),
        "hospital_address": _text(doc.get("hospital_address")),
        "type_2_npi": "|".join(_text(x) for x in doc["type_2_npi"])
        if isinstance(doc.get("type_2_npi"), list) else _text(doc.get("type_2_npi")),
        "license_number": _text(lic.get("license_number")) if isinstance(lic, dict) else "",
        "license_state": _text(lic.get("state")).upper() if isinstance(lic, dict) else "",
        "attestation": _text(confirm),
        "attester_name": _text(att.get("attester_name")),
    }
    rows: list[Row] = []
    for i, item in enumerate(doc["standard_charge_information"], 1):
        if not isinstance(item, dict):
            continue
        codes = tuple(
            (_text(c.get("code")), _text(c.get("type")))
            for c in item.get("code_information") or [] if isinstance(c, dict)
            and (_text(c.get("code")) or _text(c.get("type"))))
        drug = item.get("drug_information") if isinstance(item.get("drug_information"),
                                                          dict) else {}
        charges = [c for c in item.get("standard_charges") or [] if isinstance(c, dict)]
        for j, ch in enumerate(charges, 1):
            base = {"gross": ch.get("gross_charge"), "cash": ch.get("discounted_cash"),
                    "minimum": ch.get("minimum"), "maximum": ch.get("maximum"),
                    "drug_unit": drug.get("unit")}
            payers = [p for p in ch.get("payers_information") or [] if isinstance(p, dict)]
            for k, p in enumerate(payers or [{}], 1):
                raw = dict(base, dollar=p.get("standard_charge_dollar"),
                           percentage=p.get("standard_charge_percentage"),
                           median=p.get("median_amount"), p10=p.get("10th_percentile"),
                           p90=p.get("90th_percentile"), estimated=p.get("estimated_amount"))
                v, bad = _prices(raw)
                where = f"item {i} charge {j}" + (f" payer {k}" if payers else "")
                notes = _join(_text(p.get("additional_payer_notes")),
                              _text(ch.get("additional_generic_notes")))
                mods = _text(ch.get("modifier_code"))
                sig = (_text(item.get("description")), codes, _text(ch.get("setting")),
                       mods, *(_text(x) for x in raw.values()), _text(drug.get("type")),
                       _text(p.get("payer_name")), _text(p.get("plan_name")),
                       _text(p.get("standard_charge_algorithm")), _text(p.get("methodology")),
                       _text(p.get("count")), notes)
                rows.append(Row(
                    where=where, description=_text(item.get("description")), codes=codes,
                    setting=_text(ch.get("setting")), modifiers=mods,
                    gross=v["gross"], cash=v["cash"], minimum=v["minimum"], maximum=v["maximum"],
                    payer=_text(p.get("payer_name")), plan=_text(p.get("plan_name")),
                    dollar=v["dollar"], pct=v["percentage"],
                    algo=_text(p.get("standard_charge_algorithm")),
                    methodology=_text(p.get("methodology")),
                    drug_unit=v["drug_unit"], drug_type=_text(drug.get("type")),
                    median=v["median"], p10=v["p10"], p90=v["p90"],
                    count=_text(p.get("count")), estimated=v["estimated"], notes=notes,
                    bad=bad, sig=sig))
    return Dataset(path.stem, "json", header, tuple(rows), (), spec)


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
