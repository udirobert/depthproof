"""Core data model for DepthProof."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .rules import RULES


@dataclass(slots=True)
class Finding:
    rule: str
    severity: str
    code: str
    title: str
    message: str
    line: int | None = None
    column: int | None = None

    def asdict(self):
        out = {
            "rule": self.rule,
            "severity": self.severity,
            "code": self.code,
            "title": self.title,
            "message": self.message,
        }
        if self.line is not None:
            out["line"] = self.line
        if self.column is not None:
            out["column"] = self.column
        return out


@dataclass(slots=True)
class FindingCollector:
    findings: list[Finding] = field(default_factory=list)
    per_rule_limit: int = 20
    suppressed: dict[str, int] = field(default_factory=dict)
    seen_counts: dict[str, int] = field(default_factory=dict)

    def add(self, rule: str, message: str, line=None, column=None, severity=None):
        meta = RULES[rule]
        existing = self.seen_counts.get(rule, 0)
        if existing >= self.per_rule_limit:
            self.suppressed[rule] = self.suppressed.get(rule, 0) + 1
            return
        self.seen_counts[rule] = existing + 1
        self.findings.append(
            Finding(
                rule=rule,
                severity=severity or meta.severity,
                code=meta.code,
                title=meta.title,
                message=message,
                line=line,
                column=column,
            )
        )

    def extend(self, other):
        for finding in other.findings:
            self.findings.append(finding)
        for key, count in other.suppressed.items():
            self.suppressed[key] = self.suppressed.get(key, 0) + count
        for key, count in other.seen_counts.items():
            self.seen_counts[key] = self.seen_counts.get(key, 0) + count

    def counts(self):
        result = {"fatal": 0, "error": 0, "warning": 0, "info": 0}
        for finding in self.findings:
            result[finding.severity] = result.get(finding.severity, 0) + 1
        return result

    def worst(self):
        order = {"fatal": 4, "error": 3, "warning": 2, "info": 1}
        if not self.findings:
            return "clean"
        return max(
            (finding.severity for finding in self.findings),
            key=lambda x: order.get(x, 0),
        )

    def aslist(self):
        return [finding.asdict() for finding in self.findings]


@dataclass(slots=True)
class HeaderItem:
    mnemonic: str
    unit: str
    value: str
    description: str
    line: int
    raw: str

    def asdict(self):
        return {
            "mnemonic": self.mnemonic,
            "unit": self.unit,
            "value": self.value,
            "description": self.description,
            "line": self.line,
        }


@dataclass(slots=True)
class Section:
    key: str
    title: str
    line: int
    items: list[HeaderItem] = field(default_factory=list)
    opaque_lines: list[str] = field(default_factory=list)

    def get(self, mnemonic):
        wanted = mnemonic.upper()
        for item in self.items:
            if item.mnemonic.upper() == wanted:
                return item
        return None


@dataclass(slots=True)
class DataRow:
    values: tuple[Decimal | None, ...]
    line: int


@dataclass(slots=True)
class LasDocument:
    source: str
    sha256: str
    byte_count: int
    sections: list[Section]
    rows: list[DataRow]
    findings: FindingCollector
    line_count: int
    line_endings: dict[str, int]

    def section(self, key):
        wanted = key.upper()
        for section in self.sections:
            if section.key.upper() == wanted:
                return section
        return None

    def header_value(self, section_key, mnemonic):
        section = self.section(section_key)
        if section is None:
            return None
        item = section.get(mnemonic)
        return item if item else None

    @property
    def curves(self):
        section = self.section("C")
        return section.items if section else []

    @property
    def version(self):
        item = self.header_value("V", "VERS")
        return item.value.strip() if item else ""

    @property
    def wrap(self):
        item = self.header_value("V", "WRAP")
        return item.value.strip().upper() if item else ""
