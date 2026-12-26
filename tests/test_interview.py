"""Synthetic merchant sessions over loopback. No external services."""

import json
import time
from threading import Event
from unittest.mock import Mock

import httpx
import pytest
from bs4 import BeautifulSoup

from growthos import dashboard, wizard
from growthos.ai.provider import select_followup
from growthos.config import AI
from growthos.interview import Session, sessions, QUESTIONS, ZH
from growthos.report.build import build


def submit(client, form, n, path="/guide/en", revision=None, **answers):
    response = client.post(
        path + "/" + str(n),
        headers={"Origin": "null"},
        data=dict(
            csrf=form["csrf"],
            revision=str(n - 1 if revision is None else revision),
            **answers,
        ),
    )
    assert response.status_code == 303, response.text
    return response.headers["location"]


def ready(client, path):
    for _ in range(150):
        response = client.get(path)
        assert response.status_code == 200
        if 'http-equiv="refresh"' not in response.text:
            return response.text
        time.sleep(0.02)
    pytest.fail("Session did not finish")


def test_merchant(web, site, tmp_path, monkeypatch):
    client, form, run = web
    monkeypatch.setattr(
        dashboard, "select_followup", Mock(side_effect=AssertionError())
    )
    report = build(site({"/": (200, "<title>Gift shop</title>")})[0])
    report.page_evidence[0].observed = "<script>untrusted()</script>"
    run.return_value = report
    assert len(QUESTIONS) == 20 and len(ZH) == 35
    assert "Run audit" in client.get("/advanced").text
    assert "我的商店" in client.get("/guide/zh").text
    path = submit(client, form, 1, q0="fixture.test", q1="1")
    assert path in client.get("/").text
    page = ready(client, path)
    assert (
        run.call_args.kwargs["disabled"] and run.call_args.args[1].crawl.respect_robots
    )
    assert "Products" in page and "Connect Google or edit" in page
    assert "&lt;script&gt;" in page and "<script>" not in page
    assert sessions(tmp_path)[0].completed == 1
    for n in [2, 3, 4]:
        assert len(BeautifulSoup(page, "html.parser").select("fieldset")) == 5
        submit(client, form, n, path, **({"q15": "1", "q16": "1"} if n == 4 else {}))
        page = ready(client, path)
    assert "Insufficient data" in page and "Your review is ready" in page
    data = client.get(path + ".json").json()
    assert len(data["blocks"]) == 5
    assert data["blocks"][2]["state"] == "insufficient-data"
    plan = data["blocks"][-1]["rows"]
    assert len(plan) == 3
    assert all(row["steps"] and row["verification"] for row in plan)
    assert all(
        key in data["evidence"]
        for b in data["blocks"]
        for row in b["rows"]
        for key in row["ids"]
    )
    assert "CONV-" in plan[0]["text"]
    assert "行动计划" in client.get(path[:-2] + "zh").text
    md = client.get(path + ".md").text
    assert "Products" in md and "<script>" not in md and plan[0]["ids"][0] in md
    assert "checked" in client.get(path + "/1").text
    submit(client, form, 4, path, revision=4, q15="4")
    ready(client, path)
    assert client.get(path + ".json").json()["blocks"][-1]["rows"] != plan
    assert (
        client.post(path + "/4", data=dict(csrf=form["csrf"], revision="4")).status_code
        == 400
    )
    submit(client, form, 1, path, revision=5, q0="other.test")
    ready(client, path)
    assert client.get(path + ".json").json()["blocks"][-1]["state"] == "locked"
    assert run.call_count == 2
    dashboard.select_followup.assert_not_called()


def test_pending_and_restart(web, tmp_path):
    client, form, run = web
    gate = Event()

    def blocked(*args, **kwargs):
        gate.wait(3)
        raise dashboard.Unreachable("SECRET")

    run.side_effect = blocked
    path = submit(client, form, 1, q0="fixture.test")
    try:
        assert "Analyzing" in client.get(path).text
        assert client.post("/audit", data=form).status_code == 409
    finally:
        gate.set()
    page = ready(client, path)
    assert "retry" in page and "SECRET" not in page
    s = Session(pending=1, revision=1)
    s.save(tmp_path)
    assert "interrupted" in ready(client, "/guide/" + s.key + "/en")


def test_invalid_guide(web):
    client, form, run = web
    url = "/guide/en/1"
    data = dict(revision="0", q0="example.org")
    assert client.post(url, data=data).status_code == 403
    data["csrf"] = form["csrf"]
    assert (
        client.post(
            url, data=data, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    for change in [
        dict(q0=""),
        dict(q0="https://user:SECRET@fixture.test"),
        dict(q0="fixture.test/?key=SECRET"),
        dict(q1="SECRET"),
    ]:
        result = client.post(url, data=data | change)
        assert result.status_code == 400 and "SECRET" not in result.text
    run.assert_not_called()


@pytest.mark.usefixtures("saved_token")
def test_google_review(web, site, google):
    client, form, run = web
    run.return_value = build(site({"/": (200, "<title>Test shop</title>")})[0])
    path = submit(client, form, 1, q0="example.org")
    page = ready(client, path)
    assert "Include Google data" in page
    assert not google
    submit(client, form, 2, path, google=wizard.settings().revision)
    ready(client, path)
    data = client.get(path + ".json")
    assert "SECRET" not in data.text
    report = data.json()
    assert report["blocks"][2]["state"] == "done"
    assert any(k.startswith("m-") for k in report["evidence"])
    submit(client, form, 2, path, revision=2)
    ready(client, path)
    assert "measurements" not in client.get(path + ".json").json()["audit"]


@pytest.mark.parametrize(
    "choice,expected",
    [
        ({"evidence_id": "e-0001"}, "e-0001"),
        ({"evidence_id": "e-0002"}, ""),
        ({"claim": "unverified"}, ""),
        ({"evidence_id": "e-0001", "claim": "unverified"}, ""),
    ],
)
def test_followup(monkeypatch, choice, expected):
    def fake(self, url, **kwargs):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": json.dumps(choice)}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", fake)
    assert (
        select_followup(
            AI(model="mock", base_url="https://example.org"), {"e-0001": "TECH-001"}
        )
        == expected
    )


def test_opt_in_uses_only_ids(web, site, monkeypatch):
    client, form, run = web
    run.return_value = build(site({"/": (200, "<title>Synthetic store</title>")})[0])

    def pick(ai, candidates):
        assert candidates and set(candidates.values()) <= ZH.keys()
        return next(iter(candidates))

    selection = Mock(side_effect=pick)
    monkeypatch.setattr(dashboard, "select_followup", selection)
    path = submit(client, form, 1, q0="fixture.test")
    ready(client, path)
    for n in (2, 3):
        submit(client, form, n, path)
        ready(client, path)
    submit(client, form, 4, path, ai="on")
    assert "AI-selected follow-up" in ready(client, path)
    selection.assert_called_once()
    submit(client, form, 4, path, revision=4)
    assert "AI-selected follow-up" not in ready(client, path)


@pytest.mark.usefixtures("saved_token")
def test_mismatched_google_properties(web, site, monkeypatch):
    client, form, run = web
    run.return_value = build(site({"/": (200, "<title>Shop</title>")})[0])
    enrich = Mock()
    monkeypatch.setattr(dashboard.api, "enrich", enrich)
    path = submit(client, form, 1, q0="other.test")
    assert "Include Google data" not in ready(client, path)
    submit(client, form, 2, path, google=wizard.settings().revision)
    assert "Could not finish" in ready(client, path)
    enrich.assert_not_called()


def test_sample_and_chinese_form(web, site):
    client, form, run = web
    page = BeautifulSoup(client.get("/guide/zh/sample").text, "html.parser")
    assert page.html["lang"] == "zh"
    assert (
        page.select_one("[name=q0]")["value"] == "https://example.com/"
    )
    assert page.select_one("[name=q1][checked]")["value"] == "1"
    run.assert_not_called()
    run.return_value = build(site({"/": (200, "<title>礼品店</title>")})[0])
    for n in range(1, 5):
        fields = {
            node["name"]: node.get("value", "")
            for node in page.select("form input[type=hidden],form input[checked]")
        }
        if n == 1:
            fields["q0"] = "fixture.test"
        response = client.post(page.form["action"], data=fields)
        assert response.status_code == 303
        path = response.headers["location"]
        page = BeautifulSoup(ready(client, path), "html.parser")
    assert "分析已完成" in page.text and "礼品店" in page.text
    assert "行动计划" in client.get(path + ".md").text
