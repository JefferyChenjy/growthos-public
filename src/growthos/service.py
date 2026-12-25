from .connectors.api import Source, Query, fetch
from typing import Annotated, Any


from mcp.server.fastmcp import FastMCP
from pydantic import Field

from .pipeline import audit
from .config import load
from . import store

from .rules import RULES
from .data_rules import DATA_RULES


class StrictServer(FastMCP):
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        tool = next((t for t in await self.list_tools() if t.name == name), None)
        if not tool or arguments.keys() - tool.inputSchema["properties"].keys():
            raise ValueError("unknown tool or argument")
        return await super().call_tool(name, arguments)


server = StrictServer("GrowthOS")


@server.tool()
def audit_site(
    url: str, max_pages: Annotated[int, Field(ge=1, le=50)] = 50, use_ai: bool = False
) -> dict[str, Any]:
    """Audit public pages. Enabling AI may incur API cost with a configured paid provider."""
    config = load()
    config.crawl.respect_robots = True
    config.crawl.max_pages = min(max_pages, config.crawl.max_pages)
    report = audit(url, config, disabled=not use_ai)
    key = store.save(config.data_dir, report)
    return {
        "report_id": key,
        "summary": report.meta.model_dump(mode="json"),
        "top_actions": report.model_dump(mode="json")["action_plan"][:5],
    }


@server.tool()
def get_report(report_id: str, section: str | None = None) -> dict[str, Any]:
    data = store.read(load().data_dir, report_id)
    return data if section is None else {section: data[section]}


@server.tool()
def list_reports(host: str | None = None) -> dict[str, Any]:
    return {"reports": store.listing(load().data_dir, host)}


@server.tool()
def list_rules(category: str | None = None) -> dict[str, Any]:
    return {
        "rules": [
            r
            for r in (RULES | DATA_RULES).values()
            if category is None or r["category"] == category
        ]
    }


@server.tool()
def explain_finding(report_id: str, finding_id: str) -> dict[str, Any]:
    r = get_report(report_id)
    for f in r["findings"]:
        if f["finding_id"] == finding_id:
            return {
                "finding": f,
                "actions": [
                    a for a in r["action_plan"] if finding_id in a["finding_ids"]
                ],
            }
    raise ValueError("unknown finding")


@server.tool()
def google_properties(source: Source) -> dict[str, Any]:
    """List accessible GSC or GA4 properties using local credentials."""
    return fetch(source).model_dump(mode="json")


@server.tool()
def google_evidence(
    source: Source,
    property: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Read analytics for inclusive ISO dates. GSC includes sitemaps and up to five inspections."""
    query = Query(source=source, property=property, start=start_date, end=end_date)
    return fetch(source, query).model_dump(mode="json")
