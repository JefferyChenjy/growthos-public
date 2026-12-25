from urllib.parse import quote
import httpx

SITES = "https://www.googleapis.com/webmasters/v3/sites"
INSPECT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"


def properties(http: httpx.Client) -> list[str]:
    return [
        row["siteUrl"]
        for row in http.get(SITES).raise_for_status().json().get("siteEntry", [])
    ]


def collect(http: httpx.Client, prop: str, dates: dict, add, errors: list[str]) -> None:
    site = SITES + "/" + quote(prop, safe="")
    pages = []
    for dimension in ("page", "query"):
        try:
            response = http.post(
                site + "/searchAnalytics/query",
                json={**dates, "dimensions": [dimension], "rowLimit": 100},
            )
            rows = [
                {
                    dimension: r["keys"][0],
                    **{
                        k: r[k]
                        for k in ("clicks", "impressions", "ctr", "position")
                        if k in r
                    },
                }
                for r in response.raise_for_status().json().get("rows", [])
            ]
            add(dimension, rows)
            if dimension == "page":
                pages = list(dict.fromkeys(r["page"] for r in rows))[:5]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            errors.append(f"GSC {dimension} analytics unavailable")
    try:
        maps = http.get(site + "/sitemaps").raise_for_status().json().get("sitemap", [])
        add(
            "sitemaps",
            [
                {
                    k: r[k]
                    for k in (
                        "path",
                        "lastSubmitted",
                        "lastDownloaded",
                        "isPending",
                        "warnings",
                        "errors",
                    )
                    if k in r
                }
                for r in maps
            ],
            snapshot=True,
        )
    except (httpx.HTTPError, ValueError, TypeError):
        errors.append("GSC sitemaps unavailable")
    inspections = []
    for page in pages:
        try:
            result = (
                http.post(INSPECT, json={"inspectionUrl": page, "siteUrl": prop})
                .raise_for_status()
                .json()
            )
            index = result["inspectionResult"]["indexStatusResult"]
            inspections.append(
                {
                    "page": page,
                    **{
                        k: index[k]
                        for k in (
                            "verdict",
                            "coverageState",
                            "indexingState",
                            "lastCrawlTime",
                        )
                        if k in index
                    },
                }
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            errors.append("GSC inspection unavailable")
            break
    add("inspection", inspections, snapshot=True)
