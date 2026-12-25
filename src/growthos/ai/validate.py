import re

from pydantic import Field

from ..crawler.page import INJECTION
from ..report.model import Action, Claim, Model, Report


class Candidate(Action):
    evidence_ids: list[str] = Field(default_factory=list)


class Proposal(Claim):
    evidence_ids: list[str] = Field(default_factory=list)


class Draft(Model):
    offering: Proposal | None = None
    target_audience: Proposal | None = None
    geography: Proposal | None = None
    opportunities: list[Proposal] = []
    business_type: Proposal | None
    action_plan: list[Candidate]


def numeric(text: str) -> bool:
    return bool(
        re.search(
            r"\d|[%$]|\b(one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion|double|triple)\b",
            text,
            re.IGNORECASE,
        )
        and re.search(
            r"rank|traffic|volume|revenue|search|backlink|visits|difficulty|sessions|conversion rate|sales|impressions|clicks|visitors|流量|排名",
            text,
            re.IGNORECASE,
        )
    )


def acceptable(item: Candidate | Proposal, ids: set[str], urls: set[str]) -> bool:
    data = item.model_dump_json()
    text = " ".join(
        str(v)
        for v in item.model_dump(
            exclude={
                "priority_rank",
                "action_id",
                "finding_ids",
                "evidence_ids",
                "source_urls",
            }
        ).values()
    )
    text = re.sub(r"\b(?:TECH|CONV|CONT|GEO|SAFE)-[0-9]{3}\b", "", text)
    text = re.sub(r"https?:\/\/\S+", "", text)
    return (
        item.evidence_grade == "inference"
        and bool(item.evidence_ids)
        and set(item.evidence_ids) <= ids
        and not numeric(text)
        and not INJECTION.search(text)
        and all(u.rstrip("/") in urls for u in re.findall(r'https?://[^"\s]+', data))
    )


def checked(draft: Draft, baseline: Report) -> tuple[Draft, int]:
    evidence = baseline.page_evidence + [
        e for f in baseline.findings for e in f.evidence
    ]
    ids = {e.evidence_id for e in evidence}
    urls = {str(e.url).rstrip("/") for e in evidence}
    dropped = 0
    updates = {}
    for key in (
        "business_type",
        "offering",
        "target_audience",
        "geography",
        "opportunities",
    ):
        values = getattr(draft, key)
        accepted = []
        for claim in values if isinstance(values, list) else [values]:
            if not claim:
                continue
            if not acceptable(claim, ids, urls) or set(claim.source_urls) - {
                e.url for e in evidence if e.evidence_id in claim.evidence_ids
            }:
                dropped += 1
                continue
            accepted.append(claim.model_copy(update={"source": "ai"}))
        updates[key] = (
            accepted if isinstance(values, list) else next(iter(accepted), None)
        )
    actions = []
    for action in draft.action_plan:
        if acceptable(action, ids, urls):
            candidate = action.model_copy(update={"priority_rank": len(actions) + 1})
            try:
                Report.model_validate(
                    {**baseline.model_dump(), "action_plan": [*actions, candidate]}
                )
            except ValueError:
                pass
            else:
                actions.append(candidate)
                continue
        dropped += 1
    return Draft(action_plan=actions, **updates), dropped


def apply_result(baseline: Report, draft: Draft | None) -> Report:
    result = baseline.model_dump()
    accepted, drops = checked(draft, baseline) if draft else (None, 0)
    mode = result["meta"]["mode"]
    mode.update(ai_enabled=True, ai_status="failed")
    result["meta"]["ai_dropped_claims"] = drops
    if accepted and (accepted.action_plan or not baseline.action_plan):
        mode["ai_status"] = "ok"
        covered = {i for a in accepted.action_plan for i in a.finding_ids}
        actions = accepted.action_plan + [
            a for a in baseline.action_plan if not covered.intersection(a.finding_ids)
        ]
        result["action_plan"] = [
            dict(a.model_dump(), priority_rank=i, action_id=f"a-{i:03}")
            for i, a in enumerate(actions, 1)
        ]
        for key, value in accepted.model_dump(
            exclude={"action_plan"}, exclude_none=True
        ).items():
            if not result["business_profile"].get(key):
                result["business_profile"][key] = value
    else:
        result["limitations"].append(
            "AI failed or returned no validated plan. Showing rule-derived actions."
        )
    return Report.model_validate(result)
