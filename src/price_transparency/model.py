"""Data model: header fields, rows, datasets, policy and flags."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Header fields the CMS templates do not allow to be blank (license number may be blank, but the
# state must be encoded in the header). The location field is `hospital_location` in V2.x and
# `location_name` in V3.0.0; both are stored under `location_name`.
REQUIRED_HEADER_V3 = ("hospital_name", "last_updated_on", "version", "location_name",
                      "hospital_address", "type_2_npi")
REQUIRED_HEADER_V2 = ("hospital_name", "last_updated_on", "version", "location_name",
                      "hospital_address")
REQUIRED_HEADER = REQUIRED_HEADER_V3
HEADER_LABELS_V2 = {"location_name": "hospital_location"}

STATES = frozenset((
    "AL AK AS AZ AR CA CO CT DE DC FM FL GA GU HI ID IL IN IA KS KY LA ME MH MD MA MI MN MS MO "
    "MT NE NV NH NJ NM NY NC ND MP OH OK OR PW PA PR RI SC SD TN TX UT VT VI VA WA WV WI WY"
).split())

CODE_TYPES_V2 = frozenset({
    "CPT", "HCPCS", "ICD", "DRG", "MS-DRG", "R-DRG", "S-DRG", "APS-DRG", "AP-DRG", "APR-DRG",
    "TRIS-DRG", "APC", "NDC", "HIPPS", "LOCAL", "EAPG", "CDT", "RC", "CDM"})
CODE_TYPES = CODE_TYPES_V2 | {"CMG", "MS-LTC-DRG"}  # V3.0.0 added CMG and MS-LTC-DRG

DRUG_TYPES = frozenset({"GR", "ME", "ML", "UN", "F2", "GM", "EA"})
COUNT_PATTERN = re.compile(r"0|1 through 10|1[1-9]|[2-9]\d+|[1-9]\d{2,}")

CODE_FORMATS = {
    "CPT": re.compile(r"\d{4}[\dFTU]"),
    "HCPCS": re.compile(r"[A-V]\d{4}"),
    "MS-DRG": re.compile(r"\d{3}"),
}

PERCENT_METHOD = "percent of total billed charges"
DOLLAR_METHODS = frozenset({"case rate", "fee schedule", "per diem"})
METHODOLOGIES = DOLLAR_METHODS | {PERCENT_METHOD, "other"}

SETTINGS = ("inpatient", "outpatient", "both")

DEFAULT_SHOPPABLE: tuple[tuple[str, str], ...] = tuple(
    (t, c) for t, c in (
        ("CPT", "99213"), ("CPT", "99214"), ("CPT", "99283"), ("CPT", "70450"),
        ("CPT", "71046"), ("CPT", "73721"), ("CPT", "74177"), ("CPT", "76805"),
        ("CPT", "77067"), ("CPT", "80053"), ("CPT", "85025"), ("CPT", "93000"),
        ("CPT", "45378"), ("CPT", "29881"), ("CPT", "47562"), ("CPT", "66984"),
        ("CPT", "27447"), ("MS-DRG", "470"), ("MS-DRG", "775"), ("MS-DRG", "788")))


def norm_method(text: str) -> str:
    return " ".join(text.lower().split())


@dataclass(frozen=True)
class Row:
    """One payer-specific line (tall layout) or one expanded payer column set (wide layout)."""

    where: str
    description: str = ""
    codes: tuple[tuple[str, str], ...] = ()  # (code, type)
    billing_class: str = ""  # optional CSV column in V3.0.0; not in the JSON schemas
    setting: str = ""
    modifiers: str = ""
    gross: float | None = None
    cash: float | None = None
    minimum: float | None = None
    maximum: float | None = None
    payer: str = ""
    plan: str = ""
    dollar: float | None = None
    pct: float | None = None
    algo: str = ""
    methodology: str = ""
    drug_unit: float | None = None
    drug_type: str = ""
    median: float | None = None  # V3.0.0 median allowed amount
    p10: float | None = None  # V3.0.0 10th percentile allowed amount
    p90: float | None = None  # V3.0.0 90th percentile allowed amount
    count: str = ""  # V3.0.0 count of allowed amounts, kept as text ("0", "1 through 10", "25")
    estimated: float | None = None  # V2.x estimated_amount
    notes: str = ""  # additional payer-specific and generic notes
    bad: tuple[str, ...] = ()  # price fields whose text was not a number
    sig: tuple = field(default=(), compare=False)

    @property
    def group_key(self) -> tuple:
        return (self.description, self.codes, self.setting, self.billing_class, self.modifiers)

    @property
    def has_rate(self) -> bool:
        return (self.dollar is not None or self.pct is not None or bool(self.algo)
                or any(b in self.bad for b in ("dollar", "percentage")))

    @property
    def primary(self) -> tuple[str, str] | None:
        """(TYPE, code) of the first code, or None."""
        if not self.codes:
            return None
        code, ctype = self.codes[0]
        return ctype.strip().upper(), code.strip().upper()

    @property
    def price_key(self) -> tuple[str, str, str, str, str] | None:
        """(TYPE, code, setting, modifiers, billing class): rates are only compared within one key.

        Inpatient and outpatient rates, or a modifier such as 26 (professional component), price
        a different service under the same code, so pooling them would mix unlike prices.
        """
        if not self.primary:
            return None
        mods = "|".join(sorted({m.upper() for m in re.split(r"[|,;\s]+", self.modifiers) if m}))
        return (*self.primary, " ".join(self.setting.lower().split()), mods,
                " ".join(self.billing_class.lower().split()))


def variant_text(setting: str, modifiers: str, billing_class: str) -> str:
    """Readable setting / modifier / billing class qualifier for a price key."""
    parts = [setting or "setting blank"]
    if modifiers:
        parts.append("modifiers " + modifiers.replace("|", ", "))
    if billing_class:
        parts.append(billing_class)
    return ", ".join(parts)


@dataclass(frozen=True)
class Dataset:
    name: str  # file stem
    source_format: str  # csv-tall, csv-wide, json
    header: dict[str, str]
    rows: tuple[Row, ...]
    bad_columns: tuple[str, ...] = ()
    spec: str = "v3"  # "v3" for template V3.0.0, "v2" for V2.x

    @property
    def label(self) -> str:
        return self.header.get("hospital_name", "").strip() or self.name


@dataclass(frozen=True)
class Policy:
    org_name: str = ""
    outlier_z: float = 3.5
    outlier_min_n: int = 5
    shoppable: tuple[tuple[str, str], ...] = DEFAULT_SHOPPABLE


@dataclass(frozen=True)
class Flag:
    rule: str
    id: str
    severity: str
    file: str
    where: str
    message: str
