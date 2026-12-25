"""Synthetic measurement fixtures only. No Google requests."""

from html import unescape

import pytest

from growthos.config import DataRules
from growthos.connectors import api
from growthos.data_rules import apply_data_rules
from growthos.report.build import build
from growthos.report.model import Measurement, Report
from growthos.report.render import render
from .test_rules import clean, GOOD


def synthetic(dataset, *rows):
    ga = dataset == "landingPage"
    return Measurement(
        source="ga4" if ga else "gsc",
        property="properties/123" if ga else "sc-domain:fixture.test",
        dataset=dataset,
        start_date="2025-01-01",
        end_date="2025-01-28",
        retrieved_at="2025-02-01T00:00:00Z",
        rows=list(rows),
    )


@pytest.fixture
def measurements():
    return [
        synthetic(
            "query",
            dict(query="synthetic <bike>", position=5, impressions=100, ctr=0.01),
            dict(query="synthetic tire", position=15, impressions=100, ctr=0.01),
        ),
        synthetic(
            "page",
            dict(page="https://fixture.test/top", position=1, impressions=200, ctr=0.1),
            dict(page="https://fixture.test/hidden", impressions=0),
        ),
        synthetic(
            "inspection", dict(page="https://fixture.test/hidden", verdict="PASS")
        ),
        synthetic(
            "landingPage",
            dict(landingPage="/offer", sessions="100", keyEvents="0"),
            dict(landingPage="/other", sessions="100", keyEvents="1"),
        ),
    ]


def test_enrich_rank_and_cite(site, measurements, monkeypatch):
    crawl = site({"/": (200, GOOD)})[0]

    def run():
        r = build(crawl)

        def fetch(source, query):
            return api.Result(
                measurements=[m for m in measurements if m.source == source]
            )

        monkeypatch.setattr(api, "fetch", fetch)
        api.enrich(
            r,
            [
                api.Query(source=m.source, property=m.property)
                for m in (measurements[0], measurements[-1])
            ],
        )
        return Report.model_validate_json(r.model_dump_json())

    r = run()
    data = [f for f in r.findings if f.rule_id.startswith("DATA")]
    assert [f.rule_id for f in data] == [
        "DATA-001",
        "DATA-001",
        "DATA-002",
        "DATA-002",
        "DATA-003",
        "DATA-003",
        "DATA-004",
    ]
    assert "/top" in data[0].title and len(data[-1].evidence) == 2
    ranks = {a.finding_ids[0]: a.priority_rank for a in r.action_plan}
    assert ranks[data[-1].finding_id] < min(
        ranks[f.finding_id]
        for f in r.findings
        if f.category == "technical" and f.severity == "low"
    )
    assert (
        "30."
        in next(
            a for a in r.action_plan if a.finding_ids == [data[0].finding_id]
        ).ranking_rationale
    )
    for output in render(r):
        assert "<bike>" not in output
        assert (
            "DATA-"
            not in unescape(output)
            .split("Findings by category")[1]
            .split("Site overview")[0]
        )
        section = (
            unescape(output).split("Data findings")[1].split("Findings by category")[0]
        )
        for value in (
            "GSC sc-domain:fixture.test",
            "GA4 properties/123",
            "2025-01-01 to 2025-01-28",
            "keyEvents = 0",
            "impressions = 200",
            data[0].evidence[0].evidence_id,
        ):
            assert value in section
    measurements[0].rows.reverse()
    assert r.action_plan == run().action_plan
    data[0].evidence[0].row_index = 999
    with pytest.raises(ValueError, match="measurement reference"):
        Report.model_validate_json(r.model_dump_json())


def test_missing_tiny_and_boundaries(site, monkeypatch):
    r = build(clean(site))
    monkeypatch.setattr(
        api, "fetch", lambda *args: api.Result(limitations=["no rows returned"])
    )
    api.enrich(r, [api.Query(source="gsc", property="sc-domain:fixture.test")])
    assert not r.findings and "no rows returned" in r.limitations
    r.measurements = [
        synthetic(
            "query",
            dict(query="tiny", position=7, impressions=99, ctr=0),
            dict(query="outside", position=15.01, impressions=100, ctr=0.01),
            dict(query="below", position=4.99, impressions=100, ctr=0.06),
        ),
        synthetic(
            "page",
            dict(
                page="https://fixture.test/", position=3.01, impressions=100, ctr=0.06
            ),
            dict(page="https://fixture.test/unknown", impressions=0),
        ),
        synthetic(
            "landingPage",
            dict(landingPage="/missing", sessions="300"),
            dict(landingPage="/tiny", sessions="99", keyEvents="0"),
            dict(landingPage="/good", sessions="100", keyEvents="2"),
        ),
    ]
    apply_data_rules(r, DataRules())
    assert not r.findings and any("key events missing" in x for x in r.limitations)


def test_custom_thresholds_and_sitemap_without_ga4(site):
    crawl = clean(site)
    crawl.entries["https://fixture.test/"] = "https://fixture.test/sitemap.xml"
    r = build(crawl)
    r.measurements = [
        synthetic("page", dict(page="https://fixture.test/", impressions=0)),
        synthetic("query", dict(query="custom", position=4, impressions=20, clicks=2)),
    ]
    apply_data_rules(
        r,
        DataRules(
            min_impressions=20, min_position=4, ctr_bounds=[], expected_ctr=[0.11]
        ),
    )
    assert [f.rule_id for f in r.findings] == ["DATA-001", "DATA-002", "DATA-004"]
    with pytest.raises(ValueError):
        DataRules(ctr_bounds=[3, 1])
