"""Deterministic heuristics over Google measurement rows."""

from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass
from math import isfinite

from pydantic import AnyHttpUrl, ValidationError

from .config import DataRules
from .report.model import Action, Finding, Measurement, MeasurementEvidence, Report

DATA_RULES = {
    key: dict(
        id=key,
        category=category,
        severity="medium",
        selector=selector,
        expected=expected,
        title=title,
    )
    for key, category, selector, expected, title in [
        (
            "DATA-001",
            "content",
            "GSC page/query",
            "CTR meets the heuristic position band",
            "Rewrite the title and meta description for search intent",
        ),
        (
            "DATA-002",
            "content",
            "GSC query",
            "Position within striking distance",
            "Strengthen content and internal links for this query",
        ),
        (
            "DATA-003",
            "conversion",
            "GA4 landingPage",
            "Key events per session above the heuristic threshold",
            "Review the call to action and offer",
        ),
        (
            "DATA-004",
            "technical",
            "GSC page",
            "Search impressions recorded",
            "Check search intent and indexing",
        ),
    ]
}


def number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return n if isfinite(n) and n >= 0 else None


@dataclass
class Match:
    rule: str
    subject: str
    reason: str
    refs: list[tuple[Measurement, int]]
    opportunity: float | None = None


def matches(report: Report, cfg: DataRules) -> Iterator[Match]:
    indexed = {
        (m.property, row.get("page")): (m, i)
        for m in report.measurements
        if m.source == "gsc" and m.dataset == "inspection"
        for i, row in enumerate(m.rows)
        if row.get("verdict") == "PASS"
    }
    sitemap = set(report.sitemap_pages)
    for m in report.measurements:
        for i, row in enumerate(m.rows):
            subject = row.get(m.dataset)
            if (
                not isinstance(subject, str)
                or not subject.strip()
                or subject == "(not set)"
            ):
                continue
            refs = [(m, i)]
            if m.source == "ga4" and m.dataset == "landingPage":
                sessions = number(row.get("sessions"))
                events = number(row.get("keyEvents"))
                if events is None:
                    message = "GA4 key events missing or invalid for some landing pages. Conversion checks skipped for those rows."
                    if message not in report.limitations:
                        report.limitations.append(message)
                elif (
                    sessions is not None
                    and sessions >= cfg.min_sessions
                    and events / sessions <= cfg.max_events_per_session
                ):
                    yield Match(
                        "DATA-003",
                        subject,
                        f"{events / sessions:.4g} key events per session meets the low-event heuristic (≤ {cfg.max_events_per_session:g}). Verify event tracking first.",
                        refs,
                    )
                continue
            if m.source != "gsc" or m.dataset not in ("page", "query"):
                continue
            impressions = number(row.get("impressions"))
            if impressions == 0 and m.dataset == "page":
                inspection = indexed.get((m.property, subject))
                if inspection or subject in sitemap:
                    basis = (
                        "Passed a separate index inspection"
                        if inspection
                        else "Listed in the crawl sitemap"
                    )
                    yield Match(
                        "DATA-004",
                        subject,
                        basis
                        + ". Explicit zero impressions in this range alone cannot establish index status or lack of demand.",
                        refs + ([inspection] if inspection else []),
                    )
            pos = number(row.get("position"))
            if (
                impressions is None
                or impressions < cfg.min_impressions
                or pos is None
                or pos < 1
            ):
                continue
            expected = cfg.expected_ctr[bisect_left(cfg.ctr_bounds, pos)]
            ctr = number(row.get("ctr"))
            if "ctr" not in row:
                clicks = number(row.get("clicks"))
                if clicks is not None:
                    ctr = clicks / impressions
            score = None
            if ctr is not None and ctr <= 1:
                score = impressions * max(0, expected - ctr)
                if score > 0:
                    yield Match(
                        "DATA-001",
                        subject,
                        f"CTR {ctr:.3%} falls below the position heuristic of {expected:.3%}. Check the page-query match before editing.",
                        refs,
                        score,
                    )
            if m.dataset == "query" and cfg.min_position <= pos <= cfg.max_position:
                yield Match(
                    "DATA-002",
                    subject,
                    f"Average position falls in the heuristic range {cfg.min_position:g}–{cfg.max_position:g}. Identify the matching page first.",
                    refs,
                    score,
                )


def apply_data_rules(report: Report, cfg: DataRules) -> None:
    for i, m in enumerate(report.measurements, 1):
        m.measurement_id = f"m-{i:04}"
    if any(m.source == "gsc" for m in report.measurements):
        report.limitations.append(
            "Missing GSC rows cannot establish zero impressions. Query totals do not identify a landing page."
        )
    evidence = report.page_evidence + [e for f in report.findings for e in f.evidence]
    eid = max((int(e.evidence_id[2:]) for e in evidence), default=0)
    severity = {f.finding_id: f.severity for f in report.findings}
    insert = next(
        (
            i
            for i, a in enumerate(report.action_plan)
            if all(severity[f] in ("low", "info") for f in a.finding_ids)
        ),
        len(report.action_plan),
    )
    actions = []
    for match in sorted(
        matches(report, cfg),
        key=lambda x: (
            -(x.opportunity or 0),
            x.rule,
            x.subject,
            x.refs[0][0].property,
            x.refs[0][0].start_date,
            x.refs[0][0].end_date,
            x.refs[0][0].dataset,
        ),
    ):
        rule = DATA_RULES[match.rule]
        url = None
        if match.refs[0][0].dataset == "page":
            try:
                url = AnyHttpUrl(match.subject)
            except ValidationError:
                continue
        citations = []
        for m, index in match.refs:
            eid += 1
            citations.append(
                MeasurementEvidence(
                    evidence_id=f"e-{eid:04}",
                    measurement_id=m.measurement_id,
                    row_index=index,
                    provenance=m.source,
                    url=url,
                )
            )
        finding = Finding(
            finding_id=f"f-{len(report.findings) + 1:04}",
            rule_id=match.rule,
            category=rule["category"],
            severity=rule["severity"],
            title=f"{rule['title']} · {match.subject}",
            affected_urls=[url] if url else [],
            evidence=citations,
        )
        report.findings.append(finding)
        rank = len(report.action_plan) + len(actions) + 1
        rationale = "Measured signal with no comparable CTR gap."
        if match.opportunity is not None:
            rationale = f"Heuristic opportunity (impressions × positive CTR gap) = {match.opportunity:.5g}."
        actions.append(
            Action(
                action_id=f"a-{rank:03}",
                priority_rank=rank,
                title=finding.title,
                why_it_matters=match.reason,
                category=finding.category,
                impact="medium",
                effort="medium",
                confidence="medium",
                evidence_grade="inference",
                ranking_rationale=rationale,
                finding_ids=[finding.finding_id],
                evidence_ids=[e.evidence_id for e in citations],
                steps=[finding.title],
                verification=f"Compare the same {match.refs[0][0].source.upper()} metrics over an equal period after the change.",
            )
        )
    report.action_plan[insert:insert] = actions
    for rank, action in enumerate(report.action_plan, 1):
        action.priority_rank = rank
