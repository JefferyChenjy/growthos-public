"""Server-rendered conversation and matching offline exports."""

import json
from html import escape as h
from pathlib import Path
from . import store, wizard
from .interview import Session, ROUNDS, QUESTIONS, STATES, blocks, sessions
from .report.render import coverage, md, summarize
from .report.model import Report, MeasurementEvidence

CSS = """
body{max-width:78rem;background:#f6f8f7}
.guide{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.5rem;align-items:start}
.guide section,.intro{padding:1.3rem;background:white;border:1px solid #d7e3df;border-radius:16px;margin:1rem 0}
.intro{background:#103e3c;color:white}.intro a{color:#b8f1de}.intro h1{font-size:1.65rem}
.reply,.prompt{padding:.85rem 1rem;max-width:85%;background:#e9f4f1;border-radius:16px 16px 16px 2px}
.reply{margin-left:auto;background:#144f49;color:white;border-radius:16px 16px 2px 16px}
.guide form{display:block;background:white;padding:0}
.guide fieldset{border:0;padding:0;margin:1.25rem 0}.guide legend{font-weight:650;margin-bottom:.4rem}
.guide label{display:inline-block;padding:.4rem .7rem;border:1px solid #c8d9d6;border-radius:9px;margin:.18rem;cursor:pointer}
.guide label:has(:checked){background:#dbf4eb;border-color:#157468}
.guide input[type=radio]{accent-color:#07584c}
.guide h2{margin-top:.4rem;border:0;padding:0;font-size:1.22rem}
.guide aside{border-left:3px solid #157468;padding-left:1rem}
.guide small{display:block;color:#42645e;margin:.35rem 0}
.guide .state{float:right;background:#edf3f2;padding:.15rem .6rem;border-radius:1rem;font-size:.82rem}
.guide .done{background:#d9f5df}.guide .analyzing{background:#fff0bc}
.comparison{display:grid;grid-template-columns:2fr 3fr;gap:.8rem}
.guide details{padding:.55rem 0}.guide summary{font-size:.9rem}
.progress{display:flex;flex-wrap:wrap;gap:.7rem;margin:1rem 0}
@media(max-width:760px){.guide,.comparison{grid-template-columns:1fr}.guide{gap:0}.guide section{padding:1rem}}
"""


def evidence(
    report: Report | None, *, brief: bool = False, zh: bool = False
) -> dict[str, str]:
    if not report:
        return {}
    data = {}
    for m in report.measurements:
        for i, row in enumerate(m.rows):
            if brief:
                row = " · ".join(f"{k} = {v}" for k, v in row.items())
            data[f"{m.measurement_id}[{i}]"] = (
                f"{m.source} · {m.property} · {m.dataset} · {m.start_date} – {m.end_date} · {row}"
            )
    for e in report.page_evidence + [e for f in report.findings for e in f.evidence]:
        if isinstance(e, MeasurementEvidence):
            ref = f"{e.measurement_id}[{e.row_index}]"
            data[e.evidence_id] = ref + " · " + data[ref]
        else:
            observation = summarize(e.observed, zh) if brief else e.observed
            grade = (
                {"inference": "推断", "measured": "实测"}.get(
                    e.evidence_grade, e.evidence_grade
                )
                if zh
                else e.evidence_grade
            )
            data[e.evidence_id] = f"{grade} · {e.url} · {e.selector} · {observation}"
    return data


def export(s: Session, report: Report | None, ext: str) -> str:
    content = blocks(s, report)
    refs = evidence(report, brief=ext == "md", zh=s.lang == "zh" and ext == "md")
    if ext == "json":
        return json.dumps(
            dict(
                language=s.lang,
                blocks=content,
                evidence=refs,
                audit=report.model_dump(mode="json") if report else None,
            ),
            ensure_ascii=False,
            indent=2,
        )
    t = s.t
    lines = ["# GrowthOS · " + t("Store review|商店分析"), md(s.answer(0))]
    if report:
        lines.append(report.meta.generated_at.isoformat())
        if report.meta.mode.partial:
            lines.append("## " + t("Partial review|本次检查不完整"))
            lines.append(
                t(
                    "A timeout or rate limit does not prove a link is broken. Recheck later.|超时或限流不能证明链接失效，请稍后复查。"
                )
            )
            lines.extend(
                "- " + md(coverage(reason, s.lang == "zh"))
                for reason in report.meta.mode.partial_reasons[:3]
            )
            if len(report.meta.mode.partial_reasons) > 3:
                lines.append(t("See additional limits below.|更多检查限制见文末。"))
    cited = {}
    # Lead with the merchant's next steps. Keep each supporting observation once.
    for b in [content[-1], *content[:-1]]:
        lines.append("## " + b["title"] + " · " + t(STATES[b["state"]]))
        if b["answers"]:
            lines.append("**" + t("You said|您的自述") + "**")
            lines.extend("- " + md(x) for x in b["answers"])
        if b["rows"]:
            lines.append("**" + t("Evidence and guidance|证据与建议") + "**")
        for row in b["rows"]:
            lines.append("### " + md(row["text"]))
            if "why" in row:
                lines.append(md(row["why"]))
            for i, step in enumerate(row.get("steps", []), 1):
                lines.append(f"{i}. " + md(step))
            if "verification" in row:
                lines.append(
                    "**" + t("Verify|验证") + "** · " + md(row["verification"])
                )
            if "followup" in row:
                lines.append(md(row["followup"]))
            ids = row["ids"]
            lines.append(t("Evidence|证据") + " · " + md(", ".join(ids)))
            for key in ids:
                cited[key] = refs[key]
        if b["note"]:
            lines.append(md(b["note"]))
    if report and len(report.meta.mode.partial_reasons) > 3:
        lines.append("## " + t("Additional limits|其他检查限制"))
        lines.extend(
            "- " + md(coverage(reason, s.lang == "zh"))
            for reason in report.meta.mode.partial_reasons[3:]
        )
    if cited:
        lines.append("## " + t("Evidence notes|证据摘要"))
        lines.extend("- " + md(key) + " · " + md(value) for key, value in cited.items())
    lines.append(
        t(
            "For full observations and audit limits, download JSON.|完整观察记录与检查限制请下载 JSON。"
        )
    )
    return "\n\n".join(lines)


def panel(s: Session, report: Report | None) -> str:
    t = s.t
    refs = evidence(report)
    out = '<div id="report"><h2>' + t("Live report|实时报告") + "</h2>"
    if s.key and s.revision:
        url = "/guide/" + s.key + "/" + s.lang
        out += f'<a href="{url}.md">Markdown</a> · <a href="{url}.json">JSON</a>'
    if s.report:
        out += f' · <a href="/reports/{s.report}">' + t("Full audit|完整报告") + "</a>"
    if report and report.meta.mode.partial:
        out += (
            "<details><summary>"
            + t("Partial review · Check coverage|本次检查不完整 · 查看原因")
            + "</summary>"
        )
        out += "".join(
            "<small>" + h(coverage(reason, s.lang == "zh")) + "</small>"
            for reason in report.meta.mode.partial_reasons
        )
        out += "</details>"
    for index, b in enumerate(blocks(s, report)):
        status = b["state"]
        out += f'<section id="block-{index}"><span class="state {status}">{t(STATES[status])}</span><h2>{b["title"]}</h2>'
        if b["answers"]:
            out += '<div class="comparison"><div><b>' + t("You said|您的自述") + "</b>"
            out += "".join("<small>" + h(x) + "</small>" for x in b["answers"])
            out += "</div><div><b>" + t("Evidence & guidance|证据与建议") + "</b>"
        for row in b["rows"]:
            out += "<p><strong>" + h(row["text"]) + "</strong></p>"
            if "steps" in row:
                out += "<p>" + h(row["why"]) + "</p>"
                out += (
                    "<ol>"
                    + "".join("<li>" + h(x) + "</li>" for x in row["steps"])
                    + "</ol>"
                )
                out += "<b>" + t("Verify|验证") + "</b> " + h(row["verification"])
                out += "<p>" + h(row.get("followup", "")) + "</p>"
            out += (
                "<details><summary>"
                + t("Evidence|证据")
                + " · "
                + h(row["ids"][0])
                + "</summary>"
            )
            out += (
                "".join(
                    "<small>" + h(k + " · " + refs[k]) + "</small>" for k in row["ids"]
                )
                + "</details>"
            )
        out += "<small>" + h(b["note"]) + "</small>"
        if b["answers"]:
            out += "</div></div>"
        out += "</section>"
    return out + "</div>"


def questions(s: Session, n: int, token: str) -> str:
    t = s.t
    path = f"/guide/{s.key}" if s.revision else "/guide"
    out = f'<form method="post" action="{path}/{s.lang}/{n}"><input type="hidden" name="csrf" value="{token}"><input type="hidden" name="revision" value="{s.revision}">'
    prompts = [
        "Tell me about your shop. I’ll start with a public page check.|先说说您的商店，我会从公开页面开始检查。",
        "Where do you think visitors come from? I can compare that with Google data if you connect it.|您认为访客来自哪里？连接 Google 后，我可以对照实测数据。",
        "Let’s look at the path from interest to purchase. What do you want me to check first?|从感兴趣到下单，您最想检查哪个环节？",
        "What could you realistically change this week? I’ll use that to prioritize the evidence.|这周能做哪些改动？我会根据您的条件排列有证据支持的行动。",
    ]
    out += f"<h2>{n} / 4 · {t(ROUNDS[n - 1])}</h2>"
    if n > 1:
        previous = [
            t(QUESTIONS[j][int(s.answer(j))]) if j else s.answer(0)
            for j in range(n * 5 - 10, n * 5 - 5)
            if s.answer(j)
        ]
        if previous:
            out += '<p class="reply">' + h(" · ".join(previous)) + "</p>"
    out += '<p class="prompt">' + t(prompts[n - 1]) + "</p>"
    out += (
        "<small>"
        + t(
            "Only the URL is required. Skip anything you’re unsure of.|只需网址，不确定的可以跳过。"
        )
        + "</small>"
    )
    if n <= s.completed:
        out += (
            "<small>"
            + t(
                "Saving reopens later rounds with your choices retained.|保存后需重新确认后续轮次，原选项会保留。"
            )
            + "</small>"
        )
    for i in range(5 * n - 5, 5 * n):
        q = QUESTIONS[i]
        out += "<fieldset><legend>" + t(q[0]) + "</legend>"
        if i == 0:
            if not s.revision:
                out += (
                    f'<small><a href="/guide/{s.lang}/sample">'
                    + t(
                        "Fill in an example|填入示例"
                    )
                    + "</a></small>"
                )
            out += f'<input name="q0" required maxlength="2048" aria-label="{t(q[0])}" placeholder="https://example.com" value="{h(s.answer(0))}">'
            out += (
                "<small>"
                + t(
                    "Public pages only. Leave out private links, credentials and query strings.|仅填写公开页面，不含登录信息、查询参数或私密链接。"
                )
                + "</small>"
            )
        else:
            for j, opt in enumerate(q):
                value = str(j) if j else ""
                check = " checked" if s.answer(i) == value else ""
                label = t(opt) if j else t("Skip|跳过")
                out += f'<label><input type="radio" name="q{i}" value="{value}"{check}> {label}</label>'
        out += "</fieldset>"
    if n == 2:
        saved = wizard.settings()
        out += (
            '<aside><a href="/google" target="_blank" rel="noopener">'
            + t("Connect Google or edit defaults|连接 Google 或修改默认设置")
            + "</a><p>"
            + t(
                "Optional. Return here and reload before choosing answers. Without matching data, traffic may remain unknown.|可选。连接后返回本页，刷新后再作答。缺少匹配数据时无法判断流量。"
            )
            + "</p>"
        )
        if (
            saved
            and saved.defaults.queries()
            and not saved.defaults.matches(s.answer(0))
        ):
            out += (
                "<p>"
                + t(
                    "Your default properties do not all match this site. Google data is off.|默认资源与网站不完全匹配，已关闭 Google 数据。"
                )
                + "</p>"
            )
        if saved and saved.defaults.queries() and saved.defaults.matches(s.answer(0)):
            props = h(", ".join(q.property for q in saved.defaults.queries()))
            out += (
                f'<label><input type="checkbox" name="google" value="{h(saved.revision)}">'
                + t("Include Google data|包含 Google 数据")
                + " · "
                + props
                + "</label>"
            )
        out += "</aside>"
    if n == 4:
        out += (
            '<label><input name="ai" type="checkbox">'
            + t(
                "Optional AI follow-up · send rule and evidence IDs to your configured provider. Fees may apply.|可选 AI 追问 · 仅向已配置的服务商发送规则与证据编号，可能收费。"
            )
            + "</label>"
        )
    labels = [
        "Check my site|检查网站",
        "Review traffic|分析流量",
        "Review conversion|分析转化",
        "Build my plan|生成行动计划",
    ]
    return out + "<p><button>" + t(labels[n - 1]) + "</button></p></form>"


def page(directory: Path, token: str, s: Session, edit: int = 0) -> str:
    t = s.t
    path = "/guide/" + s.key if s.revision else "/guide"
    alt = "zh" if s.lang == "en" else "en"
    out = (
        f'<div class="intro"><a style="float:right" href="{path}/{alt}">'
        + t("中文|English")
        + "</a><h1>"
        + t("What should I fix in my shop first?|我的商店应该先改什么？")
        + "</h1>"
    )
    out += (
        t(
            "I’ll check your public pages, compare your answers with evidence and suggest up to three actions. Reports stay local. Google and AI are optional. I won’t change your site or promise rankings.|我会检查公开网页，对照您的回答和证据，最多建议三项行动。报告保存在本机，Google 和 AI 可选。我不会修改网站，也不保证排名。"
        )
        + "</div>"
    )
    if s.pending:
        out += (
            '<p role="status">'
            + t(
                "Analyzing. This page updates automatically.|正在分析，页面将自动更新。"
            )
            + "</p>"
        )
    out += '<div class="guide"><div><section>'
    if s.revision:
        out += "<small>" + h(s.answer(0)) + "</small>"
        out += (
            f'<a href="/guide/{s.lang}">'
            + t("New review|新建分析")
            + '</a> · <a href="#report">'
            + t("View report|查看报告")
            + '</a><div class="progress">'
        )
        if not s.pending:
            for i in range(1, s.completed + 1):
                out += f'<a href="{path}/{s.lang}/{i}">' + t("Edit|编辑") + f" {i}</a>"
        out += "</div>"
    if s.error:
        out += "<aside>" + h(t(s.error)) + "</aside>"
    if not s.pending:
        n = edit or s.completed + 1
        if n <= 4:
            out += questions(s, n, token)
        else:
            out += (
                '<a href="#block-4">'
                + t("Jump to my action plan|查看行动计划")
                + "</a>"
            )
            out += (
                "<h2>"
                + t("Your review is ready|分析已完成")
                + "</h2>"
                + t(
                    "Open the evidence for each action and check the affected page before making changes.|展开每项行动的证据，修改前请核实对应页面。"
                )
            )
    out += "</section>"
    if not s.revision:
        recent = sessions(directory)
        if recent:
            out += "<section><h2>" + t("Resume a review|继续分析") + "</h2>"
            for item in recent:
                out += f'<p><a href="/guide/{item.key}/{s.lang}">{h(item.answer(0))}</a> · {item.completed}/4</p>'
            out += "</section>"
    report = store.read_report(directory, s.report) if s.report else None
    return out + "</div>" + panel(s, report) + "</div>"
