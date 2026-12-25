import httpx


def properties(http: httpx.Client) -> list[str]:
    result = []
    params = {"pageSize": "200"}
    while True:
        data = (
            http.get(
                "https://analyticsadmin.googleapis.com/v1beta/accountSummaries",
                params=params,
            )
            .raise_for_status()
            .json()
        )
        result.extend(
            p["property"]
            for a in data.get("accountSummaries", [])
            for p in a.get("propertySummaries", [])
        )
        if not data.get("nextPageToken"):
            return result
        params["pageToken"] = data["nextPageToken"]


def collect(http: httpx.Client, prop: str, dates: dict, add, errors: list[str]) -> None:
    metrics = ["sessions", "totalUsers", "keyEvents"]
    for dimension in ("sessionDefaultChannelGroup", "landingPage"):
        body = {
            "dateRanges": [dates],
            "dimensions": [{"name": dimension}],
            "metrics": [{"name": m} for m in metrics],
            "limit": "100",
            "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}],
        }
        try:
            data = (
                http.post(
                    f"https://analyticsdata.googleapis.com/v1beta/{prop}:runReport",
                    json=body,
                )
                .raise_for_status()
                .json()
            )
            rows = []
            for row in data.get("rows", []):
                values = {
                    name: value["value"]
                    for name, value in zip(metrics, row.get("metricValues", []))
                    if value.get("value") is not None
                }
                if values:
                    rows.append(
                        {dimension: row["dimensionValues"][0]["value"], **values}
                    )
            add(dimension, rows)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            errors.append(f"GA4 {dimension} unavailable")
