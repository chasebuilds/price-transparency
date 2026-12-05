"""Data model: header fields, rows, datasets, policy and flags."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

REQUIRED_HEADER = ("hospital_name", "last_updated_on", "version", "hospital_location",
                   "hospital_address", "license_number")

CODE_TYPES = frozenset({
    "CPT", "HCPCS", "ICD", "DRG", "MS-DRG", "R-DRG", "S-DRG", "APS-DRG", "AP-DRG", "APR-DRG",
    "TRIS-DRG", "APC", "NDC", "HIPPS", "LOCAL", "EAPG", "CDT", "RC", "CDM"})

CODE_FORMATS = {
    "CPT": re.compile(r"\d{4}[\dFTU]"),
    "HCPCS": re.compile(r"[A-V]\d{4}"),
    "MS-DRG": re.compile(r"\d{3}"),
}

PERCENT_METHOD = "percent of total billed charges"
DOLLAR_METHODS = frozenset({"case rate", "fee schedule", "per diem"})
METHODOLOGIES = DOLLAR_METHODS | {PERCENT_METHOD, "other"}

BILLING_CLASSES = ("facility", "professional", "both")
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
    billing_class: str = ""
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


@dataclass(frozen=True)
class Dataset:
    name: str  # file stem
    source_format: str  # csv-tall, csv-wide, json
    header: dict[str, str]
    rows: tuple[Row, ...]
    bad_columns: tuple[str, ...] = ()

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
