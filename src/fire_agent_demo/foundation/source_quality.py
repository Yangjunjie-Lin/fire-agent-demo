from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse


ALLOWED_CATEGORIES = {"regulation", "sop", "case"}
ALLOWED_PRIORITIES = {"high", "medium", "low"}
CATEGORY_TARGET_ROOTS = {
    "regulation": "data/raw/regulations/",
    "sop": "data/raw/sop/",
    "case": "data/raw/cases/",
}
REVIEW_REQUIRED_CATEGORIES = {"regulation", "sop", "case"}

REQUIRED_FIELDS = {
    "source_id",
    "title",
    "category",
    "source_url",
    "spider_name",
    "target_folder",
    "sample_frequency",
    "priority",
    "requires_human_review",
}


@dataclass
class SourceQualityIssue:
    source_id: str
    severity: str
    field: str
    message: str


@dataclass
class SourceQualityReport:
    stage: str = "static_source_quality_report_v1"
    source_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    category_counts: dict[str, int] = field(default_factory=dict)
    priority_counts: dict[str, int] = field(default_factory=dict)
    spider_counts: dict[str, int] = field(default_factory=dict)
    issues: list[dict[str, str]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "source_count": self.source_count,
            "passed": self.passed,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "category_counts": self.category_counts,
            "priority_counts": self.priority_counts,
            "spider_counts": self.spider_counts,
            "issues": self.issues,
        }


def _source_id(record: dict[str, Any]) -> str:
    return str(record.get("source_id") or "<missing_source_id>")


def _issue(record: dict[str, Any], severity: str, field: str, message: str) -> SourceQualityIssue:
    return SourceQualityIssue(
        source_id=_source_id(record),
        severity=severity,
        field=field,
        message=message,
    )


def _is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def validate_static_source_record(record: dict[str, Any]) -> list[SourceQualityIssue]:
    issues: list[SourceQualityIssue] = []

    missing = sorted(REQUIRED_FIELDS - set(record))
    for field_name in missing:
        issues.append(_issue(record, "error", field_name, "missing required field"))

    category = str(record.get("category") or "")
    priority = str(record.get("priority") or "")
    source_url = str(record.get("source_url") or "")
    target_folder = str(record.get("target_folder") or "")

    if category and category not in ALLOWED_CATEGORIES:
        issues.append(
            _issue(
                record,
                "error",
                "category",
                f"unsupported category {category!r}; expected one of {sorted(ALLOWED_CATEGORIES)}",
            )
        )

    if priority and priority not in ALLOWED_PRIORITIES:
        issues.append(
            _issue(
                record,
                "error",
                "priority",
                f"unsupported priority {priority!r}; expected one of {sorted(ALLOWED_PRIORITIES)}",
            )
        )

    if source_url and not _is_http_url(source_url):
        issues.append(_issue(record, "error", "source_url", "source_url must be an absolute http(s) URL"))

    expected_root = CATEGORY_TARGET_ROOTS.get(category)
    if expected_root and target_folder and not target_folder.startswith(expected_root):
        issues.append(
            _issue(
                record,
                "error",
                "target_folder",
                f"target_folder should start with {expected_root!r} for category {category!r}",
            )
        )

    if category in REVIEW_REQUIRED_CATEGORIES and record.get("requires_human_review") is not True:
        issues.append(
            _issue(
                record,
                "error",
                "requires_human_review",
                "safety-critical source categories must require human review",
            )
        )

    if record.get("follow_links") is True:
        max_child_links = record.get("max_child_links")
        if max_child_links is not None:
            try:
                if int(max_child_links) <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                issues.append(
                    _issue(record, "error", "max_child_links", "max_child_links must be a positive integer when provided")
                )
        else:
            issues.append(
                _issue(record, "warning", "max_child_links", "follow_links=True without max_child_links may crawl too broadly")
            )

    for field_name in ("include_keywords", "exclude_keywords", "allowed_child_domains"):
        if field_name in record and not isinstance(record.get(field_name), list):
            issues.append(_issue(record, "error", field_name, f"{field_name} must be a list when provided"))

    if record.get("follow_links") is True and record.get("allowed_child_domains"):
        for domain in _as_list(record.get("allowed_child_domains")):
            if not isinstance(domain, str) or "/" in domain or not domain.strip():
                issues.append(
                    _issue(record, "error", "allowed_child_domains", "allowed child domains should be bare host names")
                )
                break

    if priority == "high" and category == "regulation" and not record.get("source_url"):
        issues.append(_issue(record, "error", "source_url", "high-priority regulations must keep a source URL"))

    return issues


def summarize_static_watchlist_quality(records: list[dict[str, Any]]) -> dict[str, Any]:
    issues: list[SourceQualityIssue] = []
    source_ids: list[str] = []

    for record in records:
        if not isinstance(record, dict):
            issues.append(
                SourceQualityIssue(
                    source_id="<non_dict_record>",
                    severity="error",
                    field="record",
                    message="watchlist item must be a JSON object",
                )
            )
            continue

        source_id = record.get("source_id")
        if source_id:
            source_ids.append(str(source_id))
        issues.extend(validate_static_source_record(record))

    duplicate_ids = sorted(source_id for source_id, count in Counter(source_ids).items() if count > 1)
    for source_id in duplicate_ids:
        issues.append(
            SourceQualityIssue(
                source_id=source_id,
                severity="error",
                field="source_id",
                message="duplicate source_id",
            )
        )

    category_counts = Counter(str(record.get("category")) for record in records if isinstance(record, dict) and record.get("category"))
    priority_counts = Counter(str(record.get("priority")) for record in records if isinstance(record, dict) and record.get("priority"))
    spider_counts = Counter(str(record.get("spider_name")) for record in records if isinstance(record, dict) and record.get("spider_name"))

    report = SourceQualityReport(
        source_count=len(records),
        error_count=sum(issue.severity == "error" for issue in issues),
        warning_count=sum(issue.severity == "warning" for issue in issues),
        category_counts=dict(sorted(category_counts.items())),
        priority_counts=dict(sorted(priority_counts.items())),
        spider_counts=dict(sorted(spider_counts.items())),
        issues=[issue.__dict__ for issue in issues],
    )
    return report.to_dict()
