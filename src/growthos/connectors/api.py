from ..config import DataRules
from ..data_rules import apply_data_rules
from datetime import date, datetime, timedelta, timezone
import re
from typing import Literal

import httpx
from pydantic import BaseModel, Field, model_validator

from ..report.build import CRAWL_ONLY, GRADE_GUIDE
from ..report.model import Measurement, Report
from . import auth, gsc, ga4

Source = Literal["gsc", "ga4"]


class Query(BaseModel):
    source: Source
    property: str = Field(min_length=1)
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def validate_request(self):
        if self.source == "ga4":
            if not re.fullmatch(r"(properties/)?[0-9]+", self.property):
                raise ValueError("Invalid GA4 property")
            self.property = "properties/" + self.property.split("/")[-1]
        elif not re.fullmatch(r"(sc-domain:|https?://)[^\s?#@]+", self.property):
            raise ValueError("Invalid GSC property")
        self.end = self.end or datetime.now(timezone.utc).date() - timedelta(days=3)
        self.start = self.start or self.end - timedelta(days=27)
        if self.start > self.end:
            raise ValueError("Invalid range")
        return self


class Result(BaseModel):
    measurements: list[Measurement] = []
    limitations: list[str] = []
    properties: list[str] = []


def fetch(source: Source, query: Query | None = None) -> Result:
    adapter = gsc if source == "gsc" else ga4
    result = Result()
    try:
        with httpx.Client(timeout=15, trust_env=False) as http:
            http.headers["Authorization"] = "Bearer " + auth.access(http)
            if query is None:
                result.properties = adapter.properties(http)
                return result
            start, end = query.start.isoformat(), query.end.isoformat()

            def add(dataset, rows, snapshot=False):
                if not rows:
                    result.limitations.append(f"{source} {dataset}: no rows returned")
                    return
                now = datetime.now(timezone.utc)
                today = now.date().isoformat()
                result.measurements.append(
                    Measurement(
                        source=source,
                        property=query.property,
                        dataset=dataset,
                        rows=rows,
                        retrieved_at=now,
                        start_date=today if snapshot else start,
                        end_date=today if snapshot else end,
                    )
                )

            adapter.collect(
                http,
                query.property,
                {"startDate": start, "endDate": end},
                add,
                result.limitations,
            )
    except Exception:
        # Provider exceptions can contain request headers, credentials or response bodies.
        result.limitations.append(
            f"{source} unavailable. Check Google login, permissions and property."
        )
    return result


def enrich(
    report: Report, queries: list[Query], thresholds: DataRules | None = None
) -> None:
    for query in queries:
        result = fetch(query.source, query)
        report.measurements.extend(result.measurements)
        report.limitations.extend(result.limitations)
        for item in result.measurements:
            area = "traffic" if item.source == "ga4" else "rankings"
            metric = "sessions" if item.source == "ga4" else "position"
            if area in report.no_evidence_areas and any(
                metric in row for row in item.rows
            ):
                report.no_evidence_areas.remove(area)
    if report.measurements:
        replacements = {
            CRAWL_ONLY: "Google analytics lists show up to 100 rows per dimension. No search volume or backlink data is measured.",
            GRADE_GUIDE: GRADE_GUIDE.replace(
                "during this crawl",
                "during this crawl or reported by the named Google source",
            ),
        }
        report.limitations = [
            replacements.get(line, line) for line in report.limitations
        ]
        apply_data_rules(report, thresholds or DataRules())
