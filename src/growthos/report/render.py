import json
from html import escape, unescape
import re
from .model import MeasurementEvidence, Report

STYLE = """body{max-width:54rem;margin:auto;padding:1rem;color:#162f3c;font:1rem/1.6 system-ui;overflow-wrap:anywhere}
h1,h2{line-height:1.25}h2{border-top:3px solid #157468;padding-top:1rem;margin-top:2rem}
h3{color:#07584c}summary{cursor:pointer;color:#13548b}article{border-left:4px solid #cededc;padding:0 1rem}
.high,.critical{color:#9e2711}.medium{color:#7a4a04} @media print{details>*{display:block}h2,h3{break-after:avoid}}"""


def md(text: str) -> str:
    """Decode complete entities only, then escape untrusted Markdown syntax."""
    text = re.sub(
        r"&(?:#[0-9]+|#[xX][a-fA-F0-9]+|[A-Za-z][A-Za-z0-9]*);",
        lambda m: unescape(m[0]),
        text,
    )
    text = " ".join(text.splitlines()).strip()
    text = re.sub(r"([\\`*\[\]<>|~])", r"\\\1", text)
    return re.sub(r"^([#+=-])", r"\\\1", text)


def summarize(observed: str, zh: bool = False) -> str:
    """Produce a bounded excerpt without changing the stored observation."""

    def describe(value, depth=0):
        if value is None or value == "":
            return ""
        if isinstance(value, (list, dict)) and depth >= 3:
            return "…"
        if isinstance(value, dict):
            if "links" in value and "title" in value:
                title = value["title"] or ("无标题" if zh else "No title")
                return str(title) + (
                    " · " + str(value["lang"]) if value.get("lang") else ""
                )
            parts = [
                f"{k} · {describe(v, depth + 1)}" for k, v in list(value.items())[:3]
            ]
        elif isinstance(value, list):
            if (
                len(value) == 3
                and isinstance(value[0], str)
                and isinstance(value[1], int)
                and isinstance(value[2], list)
            ):
                return f"{value[0]} · HTTP {value[1]}"
            if (
                len(value) == 4
                and isinstance(value[0], str)
                and isinstance(value[1], int)
                and isinstance(value[2], list)
                and len(value[2]) == 2
                and isinstance(value[3], list)
            ):
                low, high = value[2]
                length = (
                    f"{value[1]} 字符，参考范围 {low}–{high}"
                    if zh
                    else f"{value[1]} characters, suggested range {low}–{high}"
                )
                if value[3]:
                    length += (" · 重复页面 " if zh else " · Duplicate on ") + str(
                        value[3][0]
                    )
                return length + (" · " + value[0] if value[0] else "")
            parts = [describe(v, depth + 1) for v in value[:3]]
        else:
            return str(value)
        if len(value) > 3:
            parts.append("…")
        return " · ".join(x for x in parts if x)

    try:
        value = json.loads(observed) if observed.startswith(("[", "{")) else observed
        text = describe(value)
    except (ValueError, RecursionError):
        text = observed
    text = " ".join(text.split()) or ("未检测到" if zh else "Not detected")
    return text[:180] + "…" if len(text) > 180 else text


def coverage(reason: str, zh: bool = False) -> str:
    """Translate common crawl limitations while retaining the affected URL."""
    labels = {
        "HTTP 429 rate-limited": ("Rate limited (HTTP 429)", "访问受限（HTTP 429）"),
        "HTTP 503 temporarily unavailable": (
            "Temporarily unavailable (HTTP 503)",
            "服务暂不可用（HTTP 503）",
        ),
        "HTTP 408 request timeout": (
            "Request timeout (HTTP 408)",
            "请求超时（HTTP 408）",
        ),
        "HTTP 504 gateway timeout": (
            "Gateway timeout (HTTP 504)",
            "网关超时（HTTP 504）",
        ),
        "page timeout": ("Page timed out", "页面超时"),
        "audit budget": ("Audit time exhausted", "检查时间用尽"),
        "host stopped after HTTP 429/503 backoff": (
            "Host paused after repeated HTTP 429/503",
            "多次收到 HTTP 429/503，已暂停访问",
        ),
        "deferred by HTTP 429/503 backoff": (
            "Deferred during HTTP 429/503 backoff",
            "等待 HTTP 429/503 冷却，未访问",
        ),
    }
    for suffix, pair in labels.items():
        if reason.endswith(" " + suffix):
            return pair[zh] + " · " + reason.removesuffix(" " + suffix)
    if zh:
        return {
            "timeout": "检查时间用尽",
            "max_pages": "达到页面上限",
            "max_depth": "达到深度上限",
        }.get(reason, reason)
    return reason.replace("_", " ") if " " not in reason else reason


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
        block("Partial audit. Review coverage before acting.", "h2")
        block(
            "Timeouts and rate limits do not establish broken links. Check those URLs again later."
        )
        for reason in mode.partial_reasons[:3]:
            block(coverage(reason))
        if len(mode.partial_reasons) > 3:
            block("Additional coverage limits are listed under Method and limits.")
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

    def details(items, *, references=False):
        html.append("<details><summary>View evidence</summary>")
        ids = []
        for e in items:
            ids.append(e.evidence_id)
            if isinstance(e, MeasurementEvidence):
                full = citation(e)
            else:
                full = f"{e.evidence_id} · {e.url} · {e.selector} · Observed {e.observed} · Expected {e.expected} · {e.evidence_grade} · {e.fetched_at.isoformat()}"
                if not references:
                    lines.append(
                        "- "
                        + md(
                            f"{e.evidence_id} · {e.url} · {e.evidence_grade} · {summarize(e.observed)}"
                        )
                    )
            html.append(f"<p>{escape(full)}</p>")
        if references:
            lines.append("Evidence · " + md(", ".join(ids)))
        lines.append("")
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
        details((index[i] for i in a.evidence_ids), references=True)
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
    for reason in mode.partial_reasons[3:]:
        block(coverage(reason))
    partial = set(mode.partial_reasons)
    for line in report.limitations:
        if line not in partial:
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
