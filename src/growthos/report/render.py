from html import escape
import re
from .model import MeasurementEvidence, Report

STYLE = """body{max-width:54rem;margin:auto;padding:1rem;color:#162f3c;font:1rem/1.6 system-ui;overflow-wrap:anywhere}
h1,h2{line-height:1.25}h2{border-top:3px solid #157468;padding-top:1rem;margin-top:2rem}
h3{color:#07584c}summary{cursor:pointer;color:#13548b}article{border-left:4px solid #cededc;padding:0 1rem}
.high,.critical{color:#9e2711}.medium{color:#7a4a04} @media print{details>*{display:block}h2,h3{break-after:avoid}}"""


def md(text: str) -> str:
    return re.sub(
        r"([^\w .,:/])", lambda m: f"&#{ord(m[0])};", " ".join(text.splitlines())
    )


def render(report: Report) -> tuple[str, str]:
    body, markdown = render_body(report)
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GrowthOS audit</title><style>'
        + STYLE
        + "</style><body><main>"
        + body
        + "</main></body></html>",
        markdown,
    )


def render_body(report: Report) -> tuple[str, str]:
    html = []
    lines = []

    def block(text, tag="p"):
        html.append(f"<{tag}>{escape(text)}</{tag}>")
        lines.append(
            ({"h1": "# ", "h2": "## ", "h3": "### "}.get(tag, "")) + md(text) + "\n"
        )

    def table(headers, rows):
        lines.extend(["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)])
        for row in rows:
            lines.append("| " + " | ".join(md(str(x)) for x in row) + " |")
        lines.append("")

    m = report.meta
    mode = m.mode
    o = report.site_overview
    block("Site review · " + str(m.start_url), "h1")
    block(
        f"GrowthOS {m.tool_version} · {m.generated_at.isoformat()} · Final address {m.final_url}"
    )
    if report.records and report.records[0].js_rendering_suspected:
        block(
            "Important limitation. The homepage appears to need JavaScript. This review may miss most of its content."
        )
    block(
        ("AI analysis" if mode.ai_status == "ok" else "Rules only")
        + f" · AI {mode.ai_status} · Model {mode.model or 'none'} · Dropped claims {m.ai_dropped_claims}"
    )
    block(
        f"We checked {m.crawl.pages_crawled} pages. We found {len(report.findings)} groups of issues to review in that sample. Start with the highest ranked actions. "
        + next(iter(report.limitations), "")
    )
    if mode.partial:
        block("Partial audit. " + " · ".join(mode.partial_reasons))
    block("Fix these first", "h2")
    for a in report.action_plan[:5]:
        block(f"{a.priority_rank}. {a.title}")
    if not report.action_plan:
        block("No issues detected in the checks performed.")
    block("Business profile", "h2")
    for key, values in report.business_profile.model_dump(
        mode="json", exclude_none=True
    ).items():
        for item in values if isinstance(values, list) else [values]:
            block(
                key.replace("_", " ")
                + " · "
                + str(item.get("value", item.get("label", item.get("type"))))
                + " · "
                + item["evidence_grade"]
                + " · "
                + item.get("source", "crawler")
                + " · "
                + str(item.get("url") or ", ".join(item.get("source_urls", [])))
                + " · "
                + ", ".join(item["evidence_ids"])
            )
    index = {e.evidence_id: e for f in report.findings for e in f.evidence}

    measurements = {m.measurement_id: m for m in report.measurements}

    def citation(e: MeasurementEvidence) -> str:
        m = measurements[e.measurement_id]
        values = " · ".join(f"{k} = {v}" for k, v in m.rows[e.row_index].items())
        return (
            f"{e.evidence_id} · {m.measurement_id} row {e.row_index + 1} · {m.source.upper()} "
            f"{m.property} · {m.dataset} · {m.start_date} to {m.end_date} · measured · {values}"
        )

    def details(items):
        html.append("<details><summary>View evidence</summary>")
        for e in items:
            if isinstance(e, MeasurementEvidence):
                block(citation(e))
                continue
            block(
                f"{e.evidence_id} · {e.url} · {e.selector} · Observed {e.observed} · Expected {e.expected} · {e.evidence_grade} · {e.fetched_at.isoformat()}"
            )
        html.append("</details>")

    details(report.page_evidence)
    block("Action plan", "h2")
    table(
        ["Rank", "Action", "Effort"],
        [(a.priority_rank, a.title, a.effort) for a in report.action_plan],
    )
    for a in report.action_plan:
        html.append("<article>")
        block(f"{a.priority_rank}. {a.title}", "h3")
        block(
            a.why_it_matters
            + " "
            + a.ranking_rationale
            + " Evidence grade · "
            + a.evidence_grade
        )
        for step in a.steps:
            block(step)
        block("How to check · " + a.verification)
        details(index[i] for i in a.evidence_ids)
        html.append("</article>")
    if report.measurements:
        block("Data findings", "h2")
        block(
            "Thresholds and CTR expectations are heuristics. Opportunity is a ranking aid, not a traffic forecast."
        )
        reasons = {
            fid: a.why_it_matters for a in report.action_plan for fid in a.finding_ids
        }
        for f in report.findings:
            if f.rule_id.startswith("DATA-"):
                block(f"{f.rule_id} · {f.title}", "h3")
                if f.finding_id in reasons:
                    block(reasons[f.finding_id])
                for e in f.evidence:
                    block(citation(e))
    block("Findings by category", "h2")
    for category in ("technical", "content", "conversion", "geo_readiness"):
        block(category.replace("_", " ").title(), "h3")
        group = [
            f
            for f in report.findings
            if f.category == category and not f.rule_id.startswith("DATA-")
        ]
        severity_order = ("critical", "high", "medium", "low", "info")
        group.sort(key=lambda f: severity_order.index(f.severity))
        table(
            ["Rule", "Severity", "Finding"],
            [(f.rule_id, f.severity, f.title) for f in group],
        )
        for f in group:
            html.append(
                f'<strong class="{f.severity}">{f.severity.upper()} · {escape(f.rule_id)} · {escape(f.title)}</strong>'
            )
            lines.append(md(f.rule_id))
            details(f.evidence)
    block("Site overview", "h2")
    for k, v in o.model_dump(mode="json").items():
        if isinstance(v, list):
            for item in v:
                block(
                    k.replace("_", " ")
                    + " · "
                    + (
                        " · ".join(f"{name} {x}" for name, x in item.items())
                        if isinstance(item, dict)
                        else item
                    )
                )
        else:
            block(
                k.replace("_", " ")
                + " · "
                + (
                    ", ".join(
                        f"{name.replace('_', ' ')} = {x}" for name, x in v.items()
                    )
                    if isinstance(v, dict)
                    else str(v)
                )
            )
    block("Method and limits", "h2")
    block(
        f"Robots policy respected · {mode.respect_robots} · Page limit {m.crawl.max_pages} · Depth limit {m.crawl.max_depth}"
    )
    for line in report.limitations:
        block(line)
    for item in report.measurements:
        block(f"{item.source.upper()} · {item.dataset} · measured", "h2")
        block(
            f"{item.property} · {item.start_date} to {item.end_date} · retrieved {item.retrieved_at.isoformat()}"
        )
        if item.source == "ga4":
            block("Conversions are reported as keyEvents.")
        html.append(f"<details><summary>{len(item.rows)} rows</summary>")
        for row in item.rows:
            block(" · ".join(f"{key} = {value}" for key, value in row.items()))
        html.append("</details>")
    block("No evidence for " + ", ".join(report.no_evidence_areas).replace("_", " "))
    return "\n".join(html), "\n".join(lines)
