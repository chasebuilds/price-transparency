"""Seeded generator for three fictional hospital price files with planted defects.

Every hospital, payer, price and address is invented. Nothing here comes from a real file.
"""

from __future__ import annotations

import csv
import io
import json
import math
import random
from pathlib import Path

from price_transparency.model import PERCENT_METHOD

SEED = 20261206

# code, type, description, base price, setting, billing class
CATALOG: tuple[tuple[str, str, str, float, str, str], ...] = (
    ("99213", "CPT", "Office or other outpatient visit, established patient, low complexity",
     140, "outpatient", "facility"),
    ("99214", "CPT", "Office or other outpatient visit, established patient, moderate complexity",
     205, "outpatient", "facility"),
    ("99283", "CPT", "Emergency department visit, moderate severity", 380, "outpatient",
     "facility"),
    ("70450", "CPT", "CT head or brain without contrast", 520, "outpatient", "facility"),
    ("71046", "CPT", "Chest X-ray, 2 views", 95, "outpatient", "facility"),
    ("73721", "CPT", "MRI lower extremity joint without contrast", 980, "outpatient",
     "facility"),
    ("74177", "CPT", "CT abdomen and pelvis with contrast", 1100, "outpatient", "facility"),
    ("76805", "CPT", "Obstetric ultrasound, complete", 260, "outpatient", "facility"),
    ("77067", "CPT", "Screening mammography, bilateral", 210, "outpatient", "facility"),
    ("80053", "CPT", "Comprehensive metabolic panel", 45, "outpatient", "facility"),
    ("85025", "CPT", "Complete blood count with differential", 30, "outpatient", "facility"),
    ("93000", "CPT", "Electrocardiogram, routine, with interpretation", 75, "outpatient",
     "facility"),
    ("45378", "CPT", "Colonoscopy, diagnostic", 1850, "outpatient", "facility"),
    ("43239", "CPT", "Upper GI endoscopy with biopsy", 1650, "outpatient", "facility"),
    ("29881", "CPT", "Knee arthroscopy with meniscectomy", 4800, "outpatient", "facility"),
    ("47562", "CPT", "Laparoscopic cholecystectomy", 6200, "outpatient", "facility"),
    ("66984", "CPT", "Cataract surgery with intraocular lens", 3300, "outpatient", "facility"),
    ("64483", "CPT", "Epidural injection, lumbar, with imaging", 1150, "outpatient",
     "facility"),
    ("97110", "CPT", "Therapeutic exercise, 15 minutes", 70, "outpatient", "facility"),
    ("36415", "CPT", "Collection of venous blood by venipuncture", 12, "outpatient",
     "facility"),
    ("81001", "CPT", "Urinalysis, automated, with microscopy", 18, "outpatient", "facility"),
    ("J1100", "HCPCS", "Injection, dexamethasone sodium phosphate, 1 mg", 6, "outpatient",
     "facility"),
    ("J2250", "HCPCS", "Injection, midazolam, 1 mg", 5, "outpatient", "facility"),
    ("G0008", "HCPCS", "Administration of influenza vaccine", 35, "outpatient", "facility"),
    ("A0425", "HCPCS", "Ground ambulance mileage, per statute mile", 14, "outpatient",
     "facility"),
    ("E0114", "HCPCS", "Crutches, underarm, adjustable", 55, "outpatient", "facility"),
    ("470", "MS-DRG", "Major hip and knee joint replacement without MCC", 24500, "inpatient",
     "facility"),
    ("460", "MS-DRG", "Spinal fusion except cervical without MCC", 38000, "inpatient",
     "facility"),
    ("291", "MS-DRG", "Heart failure and shock with MCC", 12400, "inpatient", "facility"),
    ("292", "MS-DRG", "Heart failure and shock with CC", 8200, "inpatient", "facility"),
    ("871", "MS-DRG", "Septicemia without mechanical ventilation with MCC", 17500, "inpatient",
     "facility"),
    ("775", "MS-DRG", "Vaginal delivery without complicating diagnoses", 7400, "inpatient",
     "facility"),
    ("788", "MS-DRG", "Cesarean section without sterilization without CC or MCC", 11800,
     "inpatient", "facility"),
    ("194", "MS-DRG", "Simple pneumonia and pleurisy with CC", 7900, "inpatient", "facility"),
    ("690", "MS-DRG", "Kidney and urinary tract infections without MCC", 6100, "inpatient",
     "facility"),
    ("392", "MS-DRG", "Esophagitis, gastroenteritis and miscellaneous digestive disorders "
     "without MCC", 5600, "inpatient", "facility"),
)

PAYERS: tuple[tuple[str, float], ...] = (
    ("Northwind Health Plans", 1.00), ("Summit Mutual", 1.12), ("Harborlight Insurance", 0.92),
    ("Prairie Health Alliance", 0.85), ("Evergreen Care", 1.20), ("Keystone Union", 1.00))
PLANS: tuple[tuple[str, float], ...] = (("PPO", 1.0), ("HMO", 0.93))
PERCENT_PAYER = "Keystone Union"
OTHER_PAYER_PLAN = ("Harborlight Insurance", "HMO")
OTHER_ALGO = "Contract formula: 118 percent of the fictional reference fee schedule"

# name, file, factor, number of payers, codes dropped (by catalog index)
HOSPITALS = (
    ("alder_valley", "Alder Valley Medical Center (fictional)", 1.00, 6, ()),
    ("birchwood", "Birchwood Regional Hospital (fictional)", 1.18, 5, (3, 14)),
    ("cedar_point", "Cedar Point Community Hospital (fictional)", 0.86, 4, (7, 18, 24, 33)),
)

# rule -> planted count per hospital (alder_valley, birchwood, cedar_point)
PLAN: dict[str, tuple[int, int, int]] = {
    "PT001": (1, 0, 1), "PT002": (0, 1, 0), "PT003": (1, 1, 1), "PT004": (1, 1, 1),
    "PT005": (2, 1, 1), "PT006": (1, 1, 1), "PT007": (1, 1, 1), "PT008": (2, 0, 2),
    "PT009": (2, 2, 2), "PT010": (2, 1, 1), "PT011": (2, 1, 2), "PT012": (2, 1, 1),
    "PT013": (2, 2, 2), "PT014": (0, 2, 0), "PT015": (1, 1, 1),
}
PLANTED = {rule: sum(v) for rule, v in PLAN.items()}
LINE_RULES = ("PT003", "PT004", "PT005", "PT006", "PT007", "PT008", "PT009", "PT010", "PT011",
              "PT012", "PT013", "PT015")

POLICY_TOML = """org_name = "Synthetic hospital price files (fictional)"

[outliers]
z_threshold = 3.5      # PT013 flags a rate whose robust z on log price is beyond this
min_rates = 5          # a code needs at least this many payer rates to be tested

[shoppable]
# Illustrative list only. It is not the CMS list of shoppable services.
codes = [
  "CPT:99213", "CPT:99214", "CPT:99283", "CPT:70450", "CPT:71046", "CPT:73721",
  "CPT:74177", "CPT:76805", "CPT:77067", "CPT:80053", "CPT:85025", "CPT:93000",
  "CPT:45378", "CPT:29881", "CPT:47562", "CPT:66984", "CPT:27447",
  "MS-DRG:470", "MS-DRG:775", "MS-DRG:788",
]
"""

FILES = ("alder_valley.csv", "birchwood.csv", "cedar_point.json", "policy.toml")
WIDE_BAD = ("standard_charge|Summit Mutual|negotiated_dollar",
            "standard_charge|Evergreen Care|PPO|negotiated_rate")


def _price(x: float) -> float:
    return round(x, 2)


def _build_lines(rng: random.Random, factor: float, n_payers: int, dropped: tuple[int, ...]):
    lines = []
    for k, (code, ctype, desc, base, setting, cls) in enumerate(CATALOG):
        if k in dropped:
            continue
        hb = base * factor
        gross = _price(hb * 2.0 * math.exp(rng.gauss(0, 0.02)))
        cash = _price(hb * 0.8 * math.exp(rng.gauss(0, 0.05)))
        method = "case rate" if ctype == "MS-DRG" else "fee schedule"
        rates = []
        for payer, pf in PAYERS[:n_payers]:
            for plan, plf in PLANS:
                dollar = _price(hb * pf * plf * math.exp(rng.gauss(0, 0.05)))
                r = {"payer": payer, "plan": plan, "dollar": dollar, "pct": None, "algo": "",
                     "method": method, "bad": False, "kind": "plain"}
                if payer == PERCENT_PAYER:
                    pct = round(0.45 + 0.1 * rng.random(), 2)
                    r.update(pct=pct, dollar=_price(gross * pct), method=PERCENT_METHOD,
                             kind="pct")
                elif (payer, plan) == OTHER_PAYER_PLAN:
                    r.update(algo=OTHER_ALGO, method="other", kind="other")
                rates.append(r)
        lines.append({"code": code, "ctype": ctype, "desc": desc, "setting": setting,
                      "cls": cls, "gross": gross, "cash": cash, "rates": rates, "dup": None,
                      "min_off": None})
    return lines


def _plant(rng: random.Random, lines: list[dict], counts: dict[str, int]) -> None:
    order = rng.sample(range(len(lines)), sum(counts.values()))
    it = iter(order)
    for rule in LINE_RULES:
        for n in range(counts.get(rule, 0)):
            ln = lines[next(it)]
            plain = [r for r in ln["rates"] if r["kind"] == "plain"]
            if rule == "PT003":
                ln["desc"] = ""
            elif rule == "PT004":
                ln["code"], ln["ctype"] = "", ""
            elif rule == "PT005":
                if n % 2 == 0:
                    ln["ctype"] += "X"
                else:
                    ln["code"] = ln["code"][:-1] + "Z"
            elif rule == "PT006":
                ln["gross"] = None
            elif rule == "PT007":
                ln["cash"] = None
            elif rule == "PT008":
                r = rng.choice(plain)
                r.update(payer="", plan="", bad=True)
            elif rule == "PT009":
                r = rng.choice(plain)
                r["method"] = "" if n % 2 == 0 else PERCENT_METHOD
            elif rule == "PT010":
                ln["min_off"] = "min" if n % 2 == 0 else "max"
            elif rule == "PT011":
                r = rng.choice(plain)
                r.update(dollar=0.0 if n % 2 == 0 else -r["dollar"], bad=True)
            elif rule == "PT012":
                ln["dup"] = rng.randrange(len(ln["rates"]))
            elif rule == "PT013":
                r = rng.choice(plain)
                r["dollar"] = _price(r["dollar"] * 15)
            elif rule == "PT015":
                r = rng.choice(plain)
                r.update(dollar="N/A", bad=True)
    for ln in lines:
        good = [r["dollar"] for r in ln["rates"] if not r["bad"]]
        lo, hi = min(good), max(good)
        ln["minimum"], ln["maximum"] = lo, hi
        if ln["min_off"] == "min":
            ln["minimum"] = _price(lo * 0.5)
        elif ln["min_off"] == "max":
            ln["maximum"] = _price(hi * 0.5)


def _f(x: object) -> str:
    if x is None:
        return ""
    return x if isinstance(x, str) else f"{x:.2f}"


def _header(label: str, version: str, lic: str, affirm: str) -> tuple[list[str], list[str]]:
    names = ["hospital_name", "last_updated_on", "version", "hospital_location",
             "hospital_address", "license_number|XX", "affirmation"]
    vals = [label, "2026-11-02", version, label.split(" (")[0],
            "100 Example Way, Exampletown, XX 00000", lic, affirm]
    return names, vals


def _tall(label: str, lines: list[dict], version: str, lic: str,
          affirm: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    names, vals = _header(label, version, lic, affirm)
    w.writerow(names)
    w.writerow(vals)
    w.writerow(["description", "code|1", "code|1|type", "billing_class", "setting", "modifiers",
                "standard_charge|gross", "standard_charge|discounted_cash", "payer_name",
                "plan_name", "standard_charge|negotiated_dollar",
                "standard_charge|negotiated_percentage", "standard_charge|negotiated_algorithm",
                "standard_charge|methodology", "estimated_amount", "standard_charge|min",
                "standard_charge|max", "additional_generic_notes"])
    for ln in lines:
        for k, r in enumerate(ln["rates"]):
            est = r["dollar"] if isinstance(r["dollar"], float) and not r["bad"] else None
            row = [ln["desc"], ln["code"], ln["ctype"], ln["cls"], ln["setting"], "",
                   _f(ln["gross"]), _f(ln["cash"]), r["payer"], r["plan"], _f(r["dollar"]),
                   _f(r["pct"]), r["algo"], r["method"], _f(est), _f(ln["minimum"]),
                   _f(ln["maximum"]), ""]
            w.writerow(row)
            if ln["dup"] == k:
                w.writerow(row)
    return buf.getvalue()


def _wide(label: str, lines: list[dict], payers: tuple[tuple[str, float], ...], version: str,
          lic: str, affirm: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    names, vals = _header(label, version, lic, affirm)
    w.writerow(names)
    w.writerow(vals)
    pairs = [(p, pl) for p, _ in payers for pl, _ in PLANS]
    cols = ["description", "code|1", "code|1|type", "billing_class", "setting",
            "standard_charge|gross", "standard_charge|discounted_cash", "standard_charge|min",
            "standard_charge|max"]
    for p, pl in pairs:
        cols += [f"standard_charge|{p}|{pl}|negotiated_dollar",
                 f"standard_charge|{p}|{pl}|negotiated_percentage",
                 f"standard_charge|{p}|{pl}|negotiated_algorithm",
                 f"standard_charge|{p}|{pl}|methodology", f"estimated_amount|{p}|{pl}"]
    w.writerow(cols + list(WIDE_BAD) + ["additional_generic_notes"])
    for ln in lines:
        by = {(r["payer"], r["plan"]): r for r in ln["rates"]}
        cells = [ln["desc"], ln["code"], ln["ctype"], ln["cls"], ln["setting"], _f(ln["gross"]),
                 _f(ln["cash"]), _f(ln["minimum"]), _f(ln["maximum"])]
        for pair in pairs:
            r = by.get(pair)
            if r is None:
                cells += [""] * 5
                continue
            est = r["dollar"] if isinstance(r["dollar"], float) and not r["bad"] else None
            cells += [_f(r["dollar"]), _f(r["pct"]), r["algo"], r["method"], _f(est)]
        cells += ["", "", ""]
        w.writerow(cells)
        if ln["dup"] is not None:
            w.writerow(cells)
    return buf.getvalue()


def _json(label: str, lines: list[dict], version: str, lic: str, affirm: bool) -> str:
    def num(x: object) -> object:
        return x if isinstance(x, str) or x is None else round(x, 2)

    items = []
    for ln in lines:
        payers = []
        for k, r in enumerate(ln["rates"]):
            p = {"payer_name": r["payer"], "plan_name": r["plan"],
                 "estimated_amount": None if r["bad"] else num(r["dollar"]),
                 "methodology": r["method"], "standard_charge_dollar": num(r["dollar"]),
                 "standard_charge_percentage": num(r["pct"]),
                 "standard_charge_algorithm": r["algo"]}
            payers.append(p)
            if ln["dup"] == k:
                payers.append(dict(p))
        items.append({
            "description": ln["desc"],
            "code_information": [{"code": ln["code"], "type": ln["ctype"]}] if ln["code"] else [],
            "standard_charges": [{
                "setting": ln["setting"], "billing_class": ln["cls"],
                "gross_charge": num(ln["gross"]), "discounted_cash": num(ln["cash"]),
                "minimum": num(ln["minimum"]), "maximum": num(ln["maximum"]),
                "payers_information": payers}]})
    doc = {"hospital_name": label, "last_updated_on": "2026-11-02", "version": version,
           "hospital_location": [label.split(" (")[0]],
           "hospital_address": ["100 Example Way, Exampletown, XX 00000"],
           "license_information": {"license_number": lic, "state": "XX"},
           "affirmation": {"affirmation": affirm, "confirm_affirmation": affirm},
           "standard_charge_information": items}
    return json.dumps(doc, indent=1) + "\n"


def generate(seed: int = SEED) -> dict[str, str]:
    """Return {file name: text} for the three price files and policy.toml."""
    rng = random.Random(seed)
    files: dict[str, str] = {}
    for h, (stem, label, factor, n_payers, dropped) in enumerate(HOSPITALS):
        lines = _build_lines(rng, factor, n_payers, dropped)
        counts = {r: v[h] for r, v in PLAN.items() if r in LINE_RULES}
        _plant(rng, lines, counts)
        version = "" if PLAN["PT001"][h] and h == 0 else "2.0.0"
        lic = "" if PLAN["PT001"][h] and h == 2 else "FAKE-LIC-" + str(1000 + h)
        affirm = "false" if PLAN["PT002"][h] else "true"
        if h == 0:
            files[f"{stem}.csv"] = _tall(label, lines, version, lic, affirm)
        elif h == 1:
            files[f"{stem}.csv"] = _wide(label, lines, PAYERS[:n_payers], version, lic, affirm)
        else:
            files[f"{stem}.json"] = _json(label, lines, version, lic, affirm == "true")
    files["policy.toml"] = POLICY_TOML
    return files


def write_demo(out_dir: Path, seed: int = SEED) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in generate(seed).items():
        p = out_dir / name
        p.write_bytes(text.encode("utf-8"))
        paths.append(p)
    return paths
