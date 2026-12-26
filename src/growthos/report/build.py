from collections import Counter
from datetime import datetime, UTC
from ..rules import RULES, observations, evidence, TRUST, CTA, is_contact
from ..crawler.fetcher import Crawl
from .model import Report

CRAWL_ONLY = (
    "No search volume, ranking, backlink, or traffic data is measured in this version."
)
GRADE_GUIDE = "Measured means observed during this crawl. Inference means a judgment that needs review. Relative compares observations. Estimates would require a model."
LIMITS = [
    CRAWL_ONLY,
    "JavaScript is not executed. Content added by scripts may be missed.",
    "GEO readiness is not AI citation or visibility; no official visibility API exists.",
    "AI crawler list v1 is UNVERIFIED against current vendor policies. Check vendor documentation before making changes.",
    "Length and similarity checks are review prompts. Search previews may be rewritten.",
    GRADE_GUIDE,
    "Only HTML weight is checked. Resource totals, field performance and unvisited addresses are UNVERIFIED.",
]
WHY = dict(
    technical="Working links and clear page settings help people and search engines reach your offer.",
    content="Clear descriptions help visitors decide if this page answers their question.",
    conversion="People need enough information and a clear next step before they enquire or buy.",
    geo_readiness="Clear facts and intentional access settings help automated readers interpret your business.",
)
# Instructions target the owner or the person responsible for the site.
STEPS = {
    "TECH-001": "Ask your host to route the old address to its secure equivalent with a permanent redirect.",
    "TECH-002": "Check the expiry date with your host and enable automatic renewal.",
    "TECH-003": "Check the response in a browser. If the page moved, update its incoming links.",
    "TECH-004": "Replace each intermediate address in navigation with the working destination.",
    "TECH-005": "Ask your developer to add a plain text robots.txt file at the site root and list the sitemap.",
    "TECH-006": "Regenerate the XML list from public pages, then check it against the addresses below.",
    "TECH-007": "Check whether consolidation is intentional. Otherwise set one canonical link to the final page URL.",
    "TECH-008": "Ask your developer to compare search settings in the page and server headers. Keep private pages restricted.",
    "TECH-009": "Ask your developer to set the viewport width to device-width in the shared page template.",
    "TECH-010": "Review embedded images and repeated styles with your developer. Measure the downloaded HTML again.",
    "TECH-011": "Open the source page in your editor and replace the affected link or remove it if the destination has closed.",
    "TECH-012": "If visitors should find this page, add a descriptive link from a related section.",
    "TECH-013": "Add a direct link from the main menu or a relevant category.",
    "TECH-014": "Check the business details visitors can see and ask your developer to validate the matching structured data.",
    "CONT-001": "Use the page title field to describe the offer in the words customers use.",
    "CONT-002": "Put the distinguishing product or service first and remove repeated wording.",
    "CONT-003": "Edit the search description field with one benefit and a specific invitation to act.",
    "CONT-004": "Choose a single page heading, then use the next level for each subsection.",
    "CONT-005": "In the image editor, describe the image’s purpose or mark it decorative.",
    "CONT-006": "Read the page on a phone. Add missing answers about price, availability or process only where useful.",
    "CONT-007": "Compare the listed addresses side by side. Keep distinct offers separate and choose a preferred version for copies.",
    "CONV-001": "Choose the next step visitors should take and place a matching button beside the offer.",
    "CONV-002": "Change generic wording to a verb and outcome, such as Request a quote.",
    "CONV-003": "If customers need direct support, make the visible phone number or email tappable.",
    "CONV-004": "Place a link to genuine customer guidance near the decision point.",
    "CONV-005": "Compare the search title with the first paragraph. Revise only if they describe different offers.",
    "GEO-001": "Check the named crawlers with your privacy owner and keep deliberate restrictions in place.",
    "GEO-002": "If useful, add a short heading and links to maintained public resources. This is optional.",
    "GEO-003": "Turn a dense section into a short list with sources for factual statements.",
    "GEO-004": "Check branch names against official business details before correcting inconsistencies.",
    "SAFE-001": "Inspect the flagged source for unexpected instructions and confirm who authored it.",
}

ORDER = ["critical", "high", "medium", "low", "info"]


def plan(findings: list, profile: dict) -> list:
    actions = []
    next_steps = profile["conversion_actions"]
    context = next(
        (x["type"] for x in next_steps if x["type"] in ("call", "email")), None
    )
    reason = {
        "call": " A phone link was detected, so check the path to calling from these pages.",
        "email": " An email link was detected, so check the path to contacting you.",
    }.get(context, "")

    def factors(f):
        confidence = (
            "high" if f["evidence"][0]["evidence_grade"] == "measured" else "low"
        )
        effort = (
            "medium"
            if f["rule_id"]
            in ("TECH-010", "CONT-007", "CONT-006", "TECH-014", "TECH-006")
            else "low"
        )
        # Even mixed H1/order groups follow discovery and search-preview work.
        tier = "low" if f["rule_id"] == "CONT-004" else f["severity"]
        if f["rule_id"] in ("TECH-006", "TECH-007", "CONT-003") and tier == "low":
            tier = "medium"
        return ORDER.index(tier), confidence, effort

    for i, f in enumerate(sorted(findings, key=factors), 1):
        rank, conf, eff = factors(f)
        tier = ORDER[rank]
        impact = (
            "high"
            if tier in ("critical", "high")
            else "low"
            if tier in ("low", "info")
            else "medium"
        )
        ev = f["evidence"]
        actions.append(
            dict(
                action_id=f"a-{i:03}",
                priority_rank=i,
                title=f["title"],
                category=f["category"],
                why_it_matters=WHY[f["category"]]
                + (reason if f["category"] == "conversion" else ""),
                impact=impact,
                effort=eff,
                confidence=conf,
                evidence_grade=ev[0]["evidence_grade"],
                ranking_rationale=f"{f['severity'].capitalize()} severity. {tier.capitalize()} action priority before tie breakers of {conf} confidence and {eff} effort. Expected impact is {impact}.",
                finding_ids=[f["finding_id"]],
                evidence_ids=[e["evidence_id"] for e in ev],
                steps=[
                    "Check the affected addresses below and confirm the intended behavior.",
                    STEPS[f["rule_id"]],
                ],
                verification=f"Repeat the audit and review {f['rule_id']} for {ev[0]['expected']}.",
            )
        )
    return actions


def build(c: Crawl, business: dict | None = None, disabled: bool = False) -> Report:
    pages = list(c.pages.values())
    home = pages[0]
    records = pages + c.resources
    profile = dict(languages=[], conversion_actions=[], trust_signals=[])
    base = []
    for i, p in enumerate(pages, 1):
        summary = {k: p.fields.get(k) for k in ("title", "lang")}
        summary["links"] = [
            a
            for a in p.links
            if is_contact(a) or CTA.search(a["anchor"]) or TRUST.search(a["anchor"])
        ]
        e = evidence(p, i, summary, "title, html[lang], links", "page snapshot")
        base.append(e)
        ref = dict(
            evidence_ids=[e["evidence_id"]],
            source_urls=[p.url],
            evidence_grade="measured",
        )
        if p == home and summary["title"]:
            profile["title"] = dict(value=summary["title"], **ref)
        if summary["lang"] and not any(
            x["value"] == summary["lang"] for x in profile["languages"]
        ):
            profile["languages"].append(dict(value=summary["lang"], **ref))
        for a in summary["links"]:
            href = a["href"]
            if not href.startswith(("https://", "http://", "mailto:", "tel:")):
                continue
            common = dict(
                url=href if href.startswith("http") else p.url,
                evidence_ids=ref["evidence_ids"],
                evidence_grade="inference",
            )
            if TRUST.search(a["anchor"]):
                profile["trust_signals"].append(
                    dict(type="other", present=True, **common)
                )
            elif CTA.search(a["anchor"]) or is_contact(a):
                kind = (
                    "call"
                    if href.startswith("tel:")
                    else "email"
                    if href.startswith("mailto:") or a.get("protected_email")
                    else "other"
                )
                profile["conversion_actions"].append(
                    dict(type=kind, label=a["anchor"] or href, **common)
                )
    for key, value in (business or {}).items():
        e = evidence(
            home, len(base) + 1, value, "business." + key, "owner override", "inference"
        )
        e["provenance"] = "user_config"
        base.append(e)
        profile[key] = dict(
            value=value,
            source="user",
            evidence_grade="inference",
            source_urls=[home.url],
            evidence_ids=[e["evidence_id"]],
        )
    groups = {}
    for i, (key, p, value) in enumerate(observations(c), len(base) + 1):
        r = RULES[key]
        grade = (
            "inference"
            if key.startswith("CONV")
            or key
            in ("TECH-012", "CONT-006", "CONT-007", "GEO-003", "GEO-004", "SAFE-001")
            else "measured"
        )
        severity = r["severity"]
        if key == "TECH-007" and (
            (value[1] is not None and value[1] >= 400)
            or any("noindex" in (tag or "").lower() for tag in value[2:4])
        ):
            severity = "high"
        if key == "TECH-003" and not value[1] and p.status == 404:
            severity = "low"
        if key == "TECH-006" and "invalid XML" in value:
            severity = "high"
        if key == "TECH-009" and value != "absent":
            severity = "medium"
        if key == "CONT-004" and sum(tag == "h1" for tag, _ in value) == 1:
            severity = "low"
        if key == "CONT-003" and value[0]:
            severity = "low"
        if key == "CONT-002" and value[-1]:
            severity = "medium"
        if key == "TECH-001" and p.depth:
            severity = "high"
        if key == "TECH-008" and any(
            segment in p.final for segment in ("/login", "/search", "/checkout")
        ):
            severity = "info"
        elif key == "TECH-008" and not p.depth and "noindex" in " ".join(value).lower():
            severity = "critical"
        if key == "TECH-004" and p.fields.get("loop"):
            severity = "critical"
        if key == "TECH-014" and not p.fields["schema_errors"]:
            severity = "low"
        if key == "TECH-003" and p.status >= 500 and not p.depth:
            severity = "critical"
        # One crawl is one audit scope. Keep all observations and the worst severity.
        g = groups.setdefault(
            key,
            dict(
                finding_id=f"f-{len(groups) + 1:04}",
                rule_id=key,
                category=r["category"],
                severity=severity,
                title=r["title"],
                affected_urls=[],
                evidence=[],
            ),
        )
        if ORDER.index(severity) < ORDER.index(g["severity"]):
            g["severity"] = severity
        if p.url not in g["affected_urls"]:
            g["affected_urls"].append(p.url)
        g["evidence"].append(evidence(p, i, value, r["selector"], r["expected"], grade))
    findings = list(groups.values())
    partial = sorted(c.limits) + c.issues
    mode = dict(
        ai_enabled=False,
        ai_status="disabled" if disabled else "not_configured",
        respect_robots=c.respect,
        partial=bool(partial),
        partial_reasons=partial,
    )
    crawl = dict(
        pages_crawled=len(pages),
        pages_discovered=c.discovered,
        max_pages=c.limit,
        max_depth=c.depth,
        limits_hit=sorted(c.limits),
        robots_txt_found=any(
            p.fields.get("kind") == "robots" and p.status == 200 for p in c.resources
        ),
        sitemaps_found=c.maps,
        duration_seconds=c.duration,
    )
    meta = dict(
        tool_version="0.4.0",
        generated_at=datetime.now(UTC),
        start_url=home.url,
        final_url=home.final,
        mode=mode,
        crawl=crawl,
        ai_dropped_claims=0,
    )
    covered = len(c.entries.keys() & c.pages.keys())
    overview = dict(
        status_distribution=Counter(str(p.status) for p in pages),
        depth_distribution=Counter(str(p.depth) for p in pages),
        sitemap_url_count=len(c.entries),
        sitemap_coverage=dict(
            in_sitemap_crawled=covered, in_sitemap_not_crawled=len(c.entries) - covered
        ),
        slowest_pages=[
            dict(url=p.url, response_ms=p.response_ms)
            for p in sorted(pages, key=lambda p: -p.response_ms)[:5]
        ],
        largest_pages=[
            dict(url=p.url, bytes=p.size)
            for p in sorted(pages, key=lambda p: -p.size)[:5]
        ],
        js_rendering_suspected_urls=[p.url for p in pages if p.js_rendering_suspected],
    )
    limitations = LIMITS + partial
    shell_count = len(overview["js_rendering_suspected_urls"])
    if shell_count:
        noun = "shell" if shell_count == 1 else "shells"
        limitations.append(
            f"Skipped content and conversion checks for {shell_count} suspected JavaScript {noun}. "
            "Review the rendered pages before assessing duplicates."
        )
    return Report(
        schema_version="1.0",
        records=records,
        sitemap_pages=sorted(c.entries),
        meta=meta,
        business_profile=profile,
        site_overview=overview,
        page_evidence=base,
        findings=findings,
        action_plan=plan(findings, profile),
        limitations=limitations,
        no_evidence_areas=["keyword_demand", "backlink_profile", "traffic", "rankings"],
    )
