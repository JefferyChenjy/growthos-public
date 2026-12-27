import pytest
import json
import jsonschema
from growthos.report.build import build, Report
from growthos.report.render import render
from .test_rules import clean


def test_contract(site):
    r = build(clean(site))
    assert r.business_profile.title.evidence_ids == ["e-0001"]
    assert not r.findings
    r = build(
        site({"/": (200, "<title>&lt;script&gt;alert(1)&lt;/script&gt;</title>")})[0]
    )
    data = r.model_dump(mode="json")
    schema = json.load(open("src/growthos/report/schema.json"))
    assert schema == Report.model_json_schema()
    jsonschema.validate(data, schema)
    html, md = render(r)
    assert "<script>" not in html + md and "<details>" in html and "| Rank" in md
    assert all(a.evidence_ids for a in r.action_plan)
    data["action_plan"][0]["evidence_ids"] = ["e-9999"]
    with pytest.raises(ValueError):
        Report.model_validate(data)


def test_js_and_partial(site):
    c, _ = site(
        {"/": (200, '<script src="app.js"></script><a href="/next">Load</a>')}, limit=1
    )
    r = build(c)
    assert r.meta.mode.partial and r.site_overview.js_rendering_suspected_urls
    assert "homepage appears" in render(r)[0]
    assert not any(f.rule_id == "CONT-006" for f in r.findings)


def test_exact_link_evidence(site):
    from .test_crawl import U
    from hashlib import sha256

    raw = '<a href="/broken">Missing</a>'
    r = build(site({"/": (200, raw), "/broken": (404, "missing")})[0])
    e = next(f.evidence[0] for f in r.findings if f.rule_id == "TECH-011")
    assert (str(e.url), e.status_code, e.observed, e.selector, e.content_hash) == (
        U,
        200,
        '["https://fixture.test/broken", 404, []]',
        "a[href]",
        "sha256:" + sha256(raw.encode()).hexdigest(),
    )
    data = r.model_dump(mode="json")
    data["findings"][0]["affected_urls"] = [U + "other"]
    with pytest.raises(ValueError):
        Report.model_validate(data)


@pytest.mark.parametrize("lang", ["zh", "en"])
def test_readable_export(site, lang):
    from growthos.guide import export
    from growthos.interview import Session
    import httpx

    crawl, _ = site(
        {
            "/": (
                200,
                '<title>茶 &amp;amp; Gifts</title><a href="/slow">Wait</a><a href="/shop">Browse</a><a href="/missing">Order</a>',
            ),
            "/slow": httpx.ReadTimeout("SECRET"),
            "/shop": (429, ""),
            "/missing": (404, ""),
        }
    )
    report = build(crawl)
    session = Session(lang=lang, completed=4, answers={"0": "https://fixture.test/"})
    body = export(session, report, "md")
    full = render(report)[1]
    for text in [body, full]:
        assert "茶 & Gifts" in text
        assert "e-0001" in text and "HTTP 429" in text
        assert "&#" not in text and "&amp;" not in text
        assert '"links":' not in text and '["https://' not in text
        assert "SECRET" not in text
    assert "HTTP 404" in full and "Rate limited" in full and "Page timed out" in full
    assert ("页面超时" if lang == "zh" else "Page timed out") in body
    assert ("证据摘要" if lang == "zh" else "Evidence notes") in body
    assert "Findings by category" not in body
    raw = json.loads(export(session, report, "json"))
    assert raw["audit"] == report.model_dump(mode="json")
    assert '"links":' in raw["evidence"]["e-0001"]


def test_markdown_escapes_after_decoding():
    from growthos.report.render import md, summarize

    assert md("TECH-011 · Merchant&#39;s &amp; 顾客") == "TECH-011 · Merchant's & 顾客"
    assert md("https://example.org/?x=1&notable=2").endswith("&notable=2")
    hostile = md("&lt;script&gt;&#10;[click](javascript:bad) | **text**")
    assert "<script>" not in hostile and "[click](" not in hostile and "\\|" in hostile
    assert "\n" not in hostile
    assert len(summarize(json.dumps(["a" * 500]))) <= 181
