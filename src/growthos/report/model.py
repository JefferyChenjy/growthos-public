from ..crawler.page import Page
from typing import Annotated, Literal

from pydantic import (
    AnyHttpUrl,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    model_validator,
)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


Text = Annotated[str, Field(min_length=1)]
Grade = Literal["measured", "inference", "relative", "estimate"]
Level = Literal["low", "medium", "high"]
Category = Literal["content", "conversion", "technical", "geo_readiness"]
EID = Annotated[str, Field(pattern=r"^e-[0-9]{4,}$")]
FID = Annotated[str, Field(pattern=r"^f-[0-9]{4,}$")]


class Mode(Model):
    ai_enabled: bool
    ai_status: Literal["ok", "failed", "disabled", "not_configured"]
    provider: str | None = None
    model: str | None = None
    lighthouse_enabled: bool = False
    respect_robots: bool = True
    partial: bool
    partial_reasons: list[str]


class Crawl(Model):
    pages_crawled: NonNegativeInt
    pages_discovered: NonNegativeInt
    max_pages: int = Field(gt=0)
    max_depth: NonNegativeInt
    limits_hit: list[str]
    robots_txt_found: bool
    sitemaps_found: list[AnyHttpUrl]
    duration_seconds: float = Field(ge=0)


class Meta(Model):
    token_usage: dict[str, NonNegativeInt] = {}
    tool: Literal["growthos"] = "growthos"
    tool_version: Text
    generated_at: AwareDatetime
    start_url: AnyHttpUrl
    final_url: AnyHttpUrl
    mode: Mode
    crawl: Crawl
    ai_dropped_claims: NonNegativeInt


class Claim(Model):
    source: Literal["user", "crawler", "ai"] = "crawler"
    value: Text
    evidence_grade: Grade
    source_urls: list[AnyHttpUrl] = Field(min_length=1)
    evidence_ids: list[EID] = Field(min_length=1)


class Conversion(Model):
    evidence_ids: list[EID] = Field(min_length=1)
    type: Literal[
        "quote_form", "call", "whatsapp", "email", "buy", "book", "visit", "other"
    ]
    label: Text
    url: AnyHttpUrl
    evidence_grade: Grade


class Trust(Model):
    evidence_ids: list[EID] = Field(min_length=1)
    type: Literal[
        "about_page", "reviews", "policies", "address", "certifications", "other"
    ]
    present: bool
    url: AnyHttpUrl
    evidence_grade: Grade


class Profile(Model):
    title: Claim | None = None
    opportunities: list[Claim] = []
    business_type: Claim | None = None
    offering: Claim | None = None
    target_audience: Claim | None = None
    geography: Claim | None = None
    languages: list[Claim] = []
    conversion_actions: list[Conversion] = []
    trust_signals: list[Trust] = []


class Coverage(Model):
    in_sitemap_crawled: NonNegativeInt
    in_sitemap_not_crawled: NonNegativeInt


class Slow(Model):
    url: AnyHttpUrl
    response_ms: NonNegativeInt


class Large(Model):
    url: AnyHttpUrl
    bytes: NonNegativeInt


class Overview(Model):
    status_distribution: dict[str, NonNegativeInt]
    sitemap_url_count: NonNegativeInt
    sitemap_coverage: Coverage
    depth_distribution: dict[str, NonNegativeInt]
    slowest_pages: list[Slow]
    largest_pages: list[Large]
    js_rendering_suspected_urls: list[AnyHttpUrl]


class Evidence(Model):
    evidence_id: EID
    url: AnyHttpUrl
    observed: Text
    expected: Text
    selector: Text
    fetched_at: AwareDatetime
    status_code: int = Field(ge=100, le=599)
    content_hash: str = Field(pattern="^sha256:[a-f0-9]{64}$")
    evidence_grade: Grade
    provenance: Literal[
        "crawler", "lighthouse", "user_config", "ai_inference", "gsc", "ga4"
    ]


class MeasurementEvidence(Model):
    evidence_id: EID
    measurement_id: Text
    row_index: NonNegativeInt
    provenance: Literal["gsc", "ga4"]
    evidence_grade: Literal["measured"] = "measured"
    url: AnyHttpUrl | None = None


class Finding(Model):
    finding_id: FID
    rule_id: Text
    category: Category
    severity: Literal["critical", "high", "medium", "low", "info"]
    title: Text
    affected_urls: list[AnyHttpUrl]
    evidence: list[Evidence | MeasurementEvidence] = Field(min_length=1)


class Action(Model):
    action_id: str = Field(pattern="^a-[0-9]{3,}$")
    priority_rank: int = Field(gt=0)
    title: Text
    why_it_matters: Text
    category: Category
    impact: Level
    effort: Level
    confidence: Level
    evidence_grade: Grade
    ranking_rationale: Text
    finding_ids: list[FID] = Field(min_length=1)
    evidence_ids: list[EID] = Field(min_length=1)
    steps: list[Text] = Field(min_length=1)
    verification: Text


class Measurement(Model):
    measurement_id: Text | None = Field(None, exclude_if=lambda v: v is None)
    source: Literal["gsc", "ga4"]
    property: Text
    dataset: Text
    evidence_grade: Literal["measured"] = "measured"
    start_date: Text
    end_date: Text
    retrieved_at: AwareDatetime
    rows: list[dict[str, str | int | float | bool]] = Field(min_length=1)


class Report(Model):
    measurements: list[Measurement] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    sitemap_pages: list[str] = Field(default_factory=list, exclude_if=lambda v: not v)
    records: list[Page] = []
    schema_version: Literal["1.0"]
    meta: Meta
    business_profile: Profile
    site_overview: Overview
    page_evidence: list[Evidence] = []
    findings: list[Finding]
    action_plan: list[Action]
    limitations: list[Text]
    no_evidence_areas: list[Text]

    @model_validator(mode="after")
    def links(self):
        index = {
            f.finding_id: {e.evidence_id for e in f.evidence} for f in self.findings
        }
        evidence = self.page_evidence + [e for f in self.findings for e in f.evidence]
        ids = [e.evidence_id for e in evidence]
        if (
            len(index) != len(self.findings)
            or len(set(ids)) != len(ids)
            or len({a.action_id for a in self.action_plan}) != len(self.action_plan)
        ):
            raise ValueError("duplicate ID")
        measurements = {
            m.measurement_id: m for m in self.measurements if m.measurement_id
        }
        if len(measurements) != sum(bool(m.measurement_id) for m in self.measurements):
            raise ValueError("duplicate measurement ID")
        for f in self.findings:
            for e in f.evidence:
                if f.rule_id.startswith("DATA-") != isinstance(e, MeasurementEvidence):
                    raise ValueError("invalid evidence type for rule")
                if isinstance(e, MeasurementEvidence):
                    m = measurements.get(e.measurement_id)
                    if (
                        not m
                        or m.source != e.provenance
                        or e.row_index >= len(m.rows)
                        or (
                            m.dataset in ("page", "inspection")
                            and e.url != AnyHttpUrl(m.rows[e.row_index].get("page"))
                        )
                    ):
                        raise ValueError("invalid measurement reference")
            if set(f.affected_urls) != {e.url for e in f.evidence if e.url}:
                raise ValueError("affected URLs do not match evidence")
        for rank, a in enumerate(self.action_plan, 1):
            if (
                a.priority_rank != rank
                or set(a.finding_ids) - index.keys()
                or set(a.evidence_ids) - set.union(*(index[i] for i in a.finding_ids))
                or any(not index[i].intersection(a.evidence_ids) for i in a.finding_ids)
            ):
                raise ValueError("invalid action references")
        p = self.business_profile
        for item in [*p.conversion_actions, *p.trust_signals]:
            if set(item.evidence_ids) - set(ids):
                raise ValueError("invalid profile evidence")
        for c in [
            p.title,
            *p.opportunities,
            p.business_type,
            p.offering,
            p.target_audience,
            p.geography,
            *p.languages,
        ]:
            if c and (
                set(c.evidence_ids) - set(ids)
                or set(c.source_urls)
                - {e.url for e in evidence if e.evidence_id in c.evidence_ids}
            ):
                raise ValueError("invalid profile references")
        if self.meta.mode.partial != bool(self.meta.mode.partial_reasons):
            raise ValueError("partial mismatch")
        return self


if __name__ == "__main__":
    import json

    print(json.dumps(Report.model_json_schema(), indent=2))
