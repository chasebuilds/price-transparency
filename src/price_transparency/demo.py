"""Seeded generator for four fictional hospital price files with planted defects.

Three files use the CMS template V3.0.0 layout (tall CSV, wide CSV, JSON) and one uses the V2.0.0
tall CSV layout. Every hospital, payer, price, address and NPI is invented. Nothing here is
taken from a real file. The fictional NPIs start with 9, which no real type 2 NPI does.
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
    ("Larkspan Health Plan (fictional)", 1.00), ("Quillmere Mutual (fictional)", 1.12),
    ("Brindlewick Assurance (fictional)", 0.92), ("Tessaloom Health (fictional)", 0.85),
    ("Ovenbirch Care (fictional)", 1.20), ("Marrowgate Union (fictional)", 1.00))
PLANS: tuple[tuple[str, float], ...] = (("PPO", 1.0), ("HMO", 0.93))
PERCENT_PAYER = "Marrowgate Union (fictional)"
OTHER_PAYER_PLAN = ("Brindlewick Assurance (fictional)", "HMO")
OTHER_ALGO = "Contract formula: 118 percent of the fictional reference fee schedule"
OTHER_NOTE = "Rate is 118 percent of a fictional reference fee schedule; see the algorithm column."

# Drug items: catalog code -> (fictional NDC, unit, type of measurement)
DRUGS = {"J1100": ("99999-0001-01", 1, "ME"), "J2250": ("99999-0002-01", 1, "ME")}

# stem, file, label, spec, factor, number of payers, codes dropped (by catalog index)
HOSPITALS = (
    ("alder_valley", "alder_valley.csv", "Alder Valley Medical Center (fictional)", "v3", 1.00,
     6, ()),
    ("birchwood", "birchwood.csv", "Birchwood Regional Hospital (fictional)", "v3", 1.18, 5,
     (3, 14)),
    ("cedar_point", "cedar_point.json", "Cedar Point Community Hospital (fictional)", "v3",
     0.86, 4, (7, 18, 24, 33)),
    ("dogwood_hollow", "dogwood_hollow.csv", "Dogwood Hollow Hospital (fictional)", "v2", 1.05,
     3, (5, 11, 20, 30)),
)
FICTIONAL_NPIS = ("9990000001", "9990000002", "9990000003", "9990000004")
ATTESTER = "Alex Example (fictional)"

# rule -> planted count per hospital (alder_valley, birchwood, cedar_point, dogwood_hollow)
PLAN: dict[str, tuple[int, int, int, int]] = {
    "PT001": (1, 0, 1, 0), "PT002": (0, 1, 1, 0), "PT003": (1, 1, 1, 1), "PT004": (1, 1, 1, 0),
    "PT005": (2, 1, 1, 1), "PT006": (1, 1, 1, 1), "PT007": (1, 1, 1, 1), "PT008": (2, 0, 2, 0),
    "PT009": (2, 2, 2, 1), "PT010": (2, 1, 1, 1), "PT011": (2, 1, 2, 1), "PT012": (2, 1, 1, 1),
    "PT013": (2, 2, 2, 1), "PT014": (0, 2, 0, 0), "PT015": (1, 1, 1, 1), "PT016": (1, 0, 1, 1),
    "PT017": (1, 1, 1, 1), "PT018": (1, 1, 0, 0), "PT019": (0, 1, 1, 0), "PT020": (0, 1, 0, 0),
    "PT021": (0, 0, 0, 1), "PT022": (1, 0, 1, 1),
}
PLANTED = {rule: sum(v) for rule, v in PLAN.items()}
LINE_RULES = ("PT003", "PT004", "PT005", "PT006", "PT007", "PT008", "PT009", "PT010", "PT011",
              "PT012", "PT013", "PT015", "PT017", "PT018", "PT019", "PT022")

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

FILES = ("alder_valley.csv", "birchwood.csv", "cedar_point.json", "dogwood_hollow.csv",
         "policy.toml")
WIDE_BAD = ("standard_charge|Quillmere Mutual (fictional)|negotiated_dollar",
            "standard_charge|Ovenbirch Care (fictional)|PPO|negotiated_rate")

ATTEST_V3 = (
    "To the best of its knowledge and belief, this hospital has included all applicable "
    "standard charge information in accordance with the requirements of 45 CFR 180.50, and "
    "the information encoded is true, accurate, and complete as of the date in the file. This "
    "hospital has included all payer-specific negotiated charges in dollars that can be "
    "expressed as a dollar amount. For payer-specific negotiated charges that cannot be "
    "expressed as a dollar amount in the machine-readable file or not knowable in advance, "
    "the hospital attests that the payer-specific negotiated charge is based on a contractual "
    "algorithm, percentage or formula that precludes the provision of a dollar amount and has "
    "provided all necessary information available to the hospital for the public to be able "
    "to derive the dollar amount, including, but not limited to, the specific fee schedule or "
    "components referenced in such percentage, algorithm or formula."
)
ATTEST_V2 = (
    "To the best of its knowledge and belief, the hospital has included all applicable "
    "standard charge information in accordance with the requirements of 45 CFR 180.50, and "
    "the information encoded is true, accurate, and complete as of the date indicated."
)
STATE = "OH"
ADDRESS = "100 Example Way, Exampletown, OH 00000"

DATE = "2026-11-02"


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
                     "method": method, "bad": False, "kind": "plain", "med": None,
                     "p10": None, "p90": None, "count": "", "notes": ""}
                if payer == PERCENT_PAYER:
                    pct = round(0.45 + 0.1 * rng.random(), 2)
                    r.update(pct=pct, dollar=_price(gross * pct), method=PERCENT_METHOD,
                             kind="pct")
                elif (payer, plan) == OTHER_PAYER_PLAN:
                    r.update(algo=OTHER_ALGO, method="other", kind="other", notes=OTHER_NOTE)
                if r["kind"] != "plain":
                    med = _price(r["dollar"] * math.exp(rng.gauss(0, 0.03)))
                    r.update(med=med, p10=_price(med * 0.85), p90=_price(med * 1.2),
                             count=str(rng.randint(12, 400)))
                rates.append(r)
        lines.append({"code": code, "ctype": ctype, "desc": desc, "setting": setting,
                      "cls": cls, "gross": gross, "cash": cash, "rates": rates, "dup": None,
                      "min_off": None, "drug": DRUGS.get(code)})
    return lines


def _plant(rng: random.Random, lines: list[dict], counts: dict[str, int], spec: str,
           drug_plants: int) -> None:
    pool = [i for i, ln in enumerate(lines) if not ln["drug"]]
    order = rng.sample(pool, sum(counts.values()))
    it = iter(order)
    for n, i in enumerate(rng.sample([i for i, ln in enumerate(lines) if ln["drug"]],
                                     drug_plants)):
        ndc, unit, dtype = lines[i]["drug"]
        lines[i]["drug"] = (ndc, unit, "") if n % 2 == 0 else (ndc, None, dtype)
    for rule in LINE_RULES:
        for n in range(counts.get(rule, 0)):
            ln = lines[next(it)]
            plain = [r for r in ln["rates"] if r["kind"] == "plain"]
            allowed = [r for r in ln["rates"] if r["kind"] in ("pct", "other")]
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
            elif rule == "PT017":
                # a percentage rate with no allowed amounts (V3) or no estimated_amount (V2)
                r = rng.choice(plain)
                r.update(pct=0.55, method=PERCENT_METHOD, kind="noallowed")
                if spec == "v2":
                    r["dollar"] = None
            elif rule == "PT018":
                r = rng.choice(allowed)
                r["p10"], r["p90"] = r["p90"], r["p10"]
            elif rule == "PT019":
                rng.choice(allowed)["count"] = "1,250"
            elif rule == "PT022":
                ln["min_off"] = "blank_min" if n % 2 == 0 else "blank_max"
    for ln in lines:
        good = [r["dollar"] for r in ln["rates"] if not r["bad"] and r["dollar"] is not None]
        lo, hi = min(good), max(good)
        ln["minimum"], ln["maximum"] = lo, hi
        off = ln["min_off"]
        if off == "min":
            ln["minimum"] = _price(lo * 0.5)
        elif off == "max":
            ln["maximum"] = _price(hi * 0.5)
        elif off == "blank_min":
            ln["minimum"] = None
        elif off == "blank_max":
            ln["maximum"] = None


def _f(x: object) -> str:
    if x is None:
        return ""
    return x if isinstance(x, str) else f"{x:.2f}"


def _est(r: dict) -> float | None:
    return r["dollar"] if isinstance(r["dollar"], float) and not r["bad"] else None


def _drug_cells(ln: dict) -> list[str]:
    """code|2, code|2|type, drug unit, drug type."""
    if not ln["drug"]:
        return ["", "", "", ""]
    ndc, unit, dtype = ln["drug"]
    return [ndc, "NDC", "" if unit is None else str(unit), dtype]


def _header(h: dict) -> tuple[list[str], list[str]]:
    if h["spec"] == "v2":
        names = ["hospital_name", "last_updated_on", "version", "hospital_location",
                 "hospital_address", f"license_number|{h['state']}", ATTEST_V2]
        vals = [h["label"], h["date"], h["version"], h["label"].split(" (")[0], ADDRESS,
                h["lic"], h["affirm"]]
    else:
        names = ["hospital_name", "last_updated_on", "version", "location_name",
                 "hospital_address", f"license_number|{h['state']}", "type_2_npi", ATTEST_V3,
                 "attester_name"]
        vals = [h["label"], h["date"], h["version"], h["label"].split(" (")[0], ADDRESS,
                h["lic"], h["npi"], h["affirm"], h["attester"]]
    return names, vals


def _tall(h: dict, lines: list[dict]) -> str:
    v2 = h["spec"] == "v2"
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    names, vals = _header(h)
    w.writerow(names)
    w.writerow(vals)
    codes = ["description", "code|1", "code|1|type", "code|2", "code|2|type"]
    drug = ["drug_unit_of_measurement", "drug_type_of_measurement"]
    gross = ["standard_charge|gross", "standard_charge|discounted_cash"]
    rate = ["standard_charge|negotiated_dollar", "standard_charge|negotiated_percentage",
            "standard_charge|negotiated_algorithm"]
    if v2:  # V2.0.0 tall template column order
        w.writerow(codes + ["setting"] + drug + gross + ["payer_name", "plan_name", "modifiers"]
                   + rate + ["estimated_amount", "standard_charge|min", "standard_charge|max",
                             "standard_charge|methodology", "additional_generic_notes"])
    else:  # V3.0.0 tall template column order
        w.writerow(codes + ["modifiers", "setting"] + drug + gross + ["payer_name", "plan_name"]
                   + rate + ["median_amount", "10th_percentile", "90th_percentile", "count",
                             "standard_charge|methodology", "standard_charge|min",
                             "standard_charge|max", "additional_generic_notes"])
    for ln in lines:
        c2, c2t, unit, dtype = _drug_cells(ln)
        for k, r in enumerate(ln["rates"]):
            head = [ln["desc"], ln["code"], ln["ctype"], c2, c2t]
            money = [_f(ln["gross"]), _f(ln["cash"])]
            core = [r["payer"], r["plan"]]
            rt = [_f(r["dollar"]), _f(r["pct"]), r["algo"]]
            if v2:
                row = (head + [ln["setting"], unit, dtype] + money + core + [""] + rt
                       + [_f(_est(r)), _f(ln["minimum"]), _f(ln["maximum"]), r["method"],
                          r["notes"]])
            else:
                row = (head + ["", ln["setting"], unit, dtype] + money + core + rt
                       + [_f(r["med"]), _f(r["p10"]), _f(r["p90"]), r["count"], r["method"],
                          _f(ln["minimum"]), _f(ln["maximum"]), r["notes"]])
            w.writerow(row)
            if ln["dup"] == k:
                w.writerow(row)
    return buf.getvalue()


def _wide(h: dict, lines: list[dict], payers: tuple[tuple[str, float], ...]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    names, vals = _header(h)
    w.writerow(names)
    w.writerow(vals)
    pairs = [(p, pl) for p, _ in payers for pl, _ in PLANS]
    cols = ["description", "code|1", "code|1|type", "code|2", "code|2|type", "modifiers",
            "setting", "drug_unit_of_measurement", "drug_type_of_measurement",
            "standard_charge|gross", "standard_charge|discounted_cash"]
    for p, pl in pairs:
        cols += [f"standard_charge|{p}|{pl}|negotiated_dollar",
                 f"standard_charge|{p}|{pl}|negotiated_percentage",
                 f"standard_charge|{p}|{pl}|negotiated_algorithm",
                 f"median_amount|{p}|{pl}", f"10th_percentile|{p}|{pl}",
                 f"90th_percentile|{p}|{pl}", f"count|{p}|{pl}",
                 f"standard_charge|{p}|{pl}|methodology", f"additional_payer_notes|{p}|{pl}"]
    w.writerow(cols + list(WIDE_BAD) + ["standard_charge|min", "standard_charge|max",
                                        "additional_generic_notes"])
    for ln in lines:
        by = {(r["payer"], r["plan"]): r for r in ln["rates"]}
        c2, c2t, unit, dtype = _drug_cells(ln)
        cells = [ln["desc"], ln["code"], ln["ctype"], c2, c2t, "", ln["setting"], unit, dtype,
                 _f(ln["gross"]), _f(ln["cash"])]
        for pair in pairs:
            r = by.get(pair)
            if r is None:
                cells += [""] * 9
                continue
            cells += [_f(r["dollar"]), _f(r["pct"]), r["algo"], _f(r["med"]), _f(r["p10"]),
                      _f(r["p90"]), r["count"], r["method"], r["notes"]]
        cells += ["", "", _f(ln["minimum"]), _f(ln["maximum"]), ""]
        w.writerow(cells)
        if ln["dup"] is not None:
            w.writerow(cells)
    return buf.getvalue()


def _compact(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None and v != ""}


def _json(h: dict, lines: list[dict]) -> str:
    def num(x: object) -> object:
        return x if isinstance(x, str) or x is None else round(x, 2)

    items = []
    for ln in lines:
        payers = []
        for k, r in enumerate(ln["rates"]):
            p = _compact({
                "payer_name": r["payer"], "plan_name": r["plan"], "methodology": r["method"],
                "standard_charge_dollar": num(r["dollar"]),
                "standard_charge_percentage": num(r["pct"]),
                "standard_charge_algorithm": r["algo"], "median_amount": num(r["med"]),
                "10th_percentile": num(r["p10"]), "90th_percentile": num(r["p90"]),
                "count": r["count"], "additional_payer_notes": r["notes"]})
            payers.append(p)
            if ln["dup"] == k:
                payers.append(dict(p))
        item = {
            "description": ln["desc"],
            "code_information": [_compact({"code": ln["code"], "type": ln["ctype"]})]
            if ln["code"] or ln["ctype"] else [],
            "standard_charges": [_compact({
                "setting": ln["setting"], "gross_charge": num(ln["gross"]),
                "discounted_cash": num(ln["cash"]), "minimum": num(ln["minimum"]),
                "maximum": num(ln["maximum"]), "payers_information": payers})]}
        if ln["drug"]:
            ndc, unit, dtype = ln["drug"]
            item["code_information"].append({"code": ndc, "type": "NDC"})
            item["drug_information"] = _compact({"unit": unit, "type": dtype})
        items.append(item)
    doc = {"hospital_name": h["label"], "last_updated_on": h["date"], "version": h["version"],
           "location_name": [h["label"].split(" (")[0]], "hospital_address": [ADDRESS],
           "type_2_npi": h["npi"].split("|"),
           "license_information": {"license_number": h["lic"], "state": h["state"]},
           "attestation": {"attestation": ATTEST_V3, "confirm_attestation": h["affirm"] == "true",
                           "attester_name": h["attester"]},
           "standard_charge_information": items}
    return json.dumps(doc, indent=1) + "\n"


def generate(seed: int = SEED) -> dict[str, str]:
    """Return {file name: text} for the four price files and policy.toml."""
    rng = random.Random(seed)
    files: dict[str, str] = {}
    for i, (_stem, fname, label, spec, factor, n_payers, dropped) in enumerate(HOSPITALS):
        lines = _build_lines(rng, factor, n_payers, dropped)
        counts = {r: v[i] for r, v in PLAN.items() if r in LINE_RULES}
        _plant(rng, lines, counts, spec, PLAN["PT016"][i])
        h = {
            "spec": spec, "label": label, "date": DATE,
            "version": "3.0.0" if spec == "v3" else "2.0.0", "state": STATE,
            "lic": "FAKE-LIC-" + str(1000 + i),
            "npi": "|".join(FICTIONAL_NPIS[i:i + (2 if i == 2 else 1)]) if i < 3 else "",
            "affirm": "false" if PLAN["PT002"][i] and i == 1 else "true",
            "attester": "" if PLAN["PT002"][i] and i == 2 else ATTESTER}
        if PLAN["PT001"][i]:
            if i == 0:
                h["version"] = ""
            else:
                h["state"] = ""
        if PLAN["PT020"][i]:
            h["npi"] = "99900001"  # 8 digits
        if PLAN["PT021"][i]:
            h["date"] = "2026-13-02"  # month 13
        if fname.endswith(".json"):
            files[fname] = _json(h, lines)
        elif fname == "birchwood.csv":
            files[fname] = _wide(h, lines, PAYERS[:n_payers])
        else:
            files[fname] = _tall(h, lines)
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
