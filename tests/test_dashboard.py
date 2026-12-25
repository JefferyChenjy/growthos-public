"""Synthetic audits with a real loopback HTTP server."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread
from unittest.mock import Mock

import httpx
import pytest
from bs4 import BeautifulSoup

from growthos import cli, dashboard, store
from growthos.config import Config
from growthos.report.build import build


@pytest.fixture
def web(tmp_path, monkeypatch):
    run = Mock()
    monkeypatch.setattr(dashboard, "audit", run)
    config = Config(data_dir=tmp_path)
    config.crawl.respect_robots = False
    with dashboard.Dashboard(0, config) as server:
        assert server.server_address[0] == "127.0.0.1"
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            with httpx.Client(
                base_url="http://" + server.authority, trust_env=False
            ) as client:
                page = BeautifulSoup(client.get("/").text, "html.parser")
                assert not page.select_one("[name=ai]").has_attr("checked")
                yield (
                    client,
                    dict(
                        csrf=page.select_one("[name=csrf]")["value"],
                        url="fixture.test",
                        max_pages="2",
                    ),
                    run,
                )
        finally:
            server.shutdown()
            thread.join()


def test_run(web, site):
    client, form, run = web
    report = build(site({"/": (200, "<title>Synthetic</title>")})[0])
    report.findings[0].evidence[0].observed = "<script>alert(1)</script>"
    report.limitations.append("<img src=x>")
    run.return_value = report
    result = client.post("/audit", data=form)
    assert result.status_code == 303
    url, config = run.call_args.args
    assert url == "https://fixture.test/" and run.call_args.kwargs["disabled"]
    assert config.crawl.max_pages == 2 and config.crawl.respect_robots
    path = result.headers["location"]
    home = client.get("/").text
    assert path in home and url in home and f"<td>{len(report.findings)}</td>" in home
    page = client.get(path).text
    assert "View evidence" in page and "Action plan" in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "<img" not in page and "&lt;img" in page
    assert client.get(path + ".json").json() == report.model_dump(mode="json")
    md = client.get(path + ".md")
    assert "attachment" in md.headers["content-disposition"] and "| Rank" in md.text
    assert client.post("/audit", data=dict(form, ai="on")).status_code == 303
    assert not run.call_args.kwargs["disabled"]


def test_validation(web):
    client, form, run = web
    assert client.get("/", headers={"Host": "foreign.test"}).status_code == 403
    assert (
        client.post(
            "/audit", data=form, headers={"Origin": "https://foreign.test"}
        ).status_code
        == 403
    )
    assert client.post("/audit", data={"url": "fixture.test"}).status_code == 403
    assert client.post("/audit", data=dict(form, csrf="wrong")).status_code == 403
    for changes in (
        dict(url="ftp://fixture.test"),
        dict(url="https://user:secret@fixture.test"),
        dict(max_pages="0"),
        dict(max_pages="501"),
        dict(ai="false"),
    ):
        assert client.post("/audit", data=form | changes).status_code == 400
    run.assert_not_called()
    run.side_effect = dashboard.Unreachable("secret")
    response = client.post("/audit", data=form)
    assert response.status_code == 422 and "secret" not in response.text


def test_routes(web):
    client, _, _ = web
    rules = client.get("/rules").text
    assert (
        rules.count("<details>") == 35 and "TECH-011" in rules and "DATA-004" in rules
    )
    assert client.get("/reports/" + "0" * 32).status_code == 404
    assert client.get("/audit").status_code == 404


def test_command(monkeypatch, capsys):
    monkeypatch.setattr(dashboard.Dashboard, "serve_forever", lambda self: None)
    assert cli.main(["dashboard", "--port", "0"]) == 0
    assert capsys.readouterr().out.startswith("http://127.0.0.1:")


def test_history_limit_and_unreadable_rows(web, site, tmp_path):
    client, _, _ = web
    report = build(site({"/": (200, "<title>Synthetic</title>")})[0])
    keys = [store.save(tmp_path, report) for _ in range(51)]
    page = client.get("/")
    assert page.status_code == 200
    assert page.text.count('href="/reports/') == 50
    assert keys[0] not in page.text and page.text.index(keys[-1]) < page.text.index(
        keys[1]
    )
    with store.database(tmp_path) as db:
        db.execute("UPDATE reports SET data='{' WHERE id=?", (keys[-1],))
        db.execute("UPDATE reports SET meta='{}' WHERE id=?", (keys[-2],))
        db.execute("UPDATE reports SET meta='broken' WHERE id=?", (keys[-3],))
    page = client.get("/")
    assert page.status_code == 200 and keys[-4] in page.text
    assert all(key not in page.text for key in keys[-3:])


@pytest.mark.parametrize("stage", ["crawl", "save"])
def test_overlapping_submit(web, site, monkeypatch, stage):
    client, form, run = web
    report = build(site({"/": (200, "<title>Synthetic</title>")})[0])
    started, resume = Event(), Event()
    save = store.save

    def pause(*args, **kwargs):
        started.set()
        assert resume.wait(5)
        return report if stage == "crawl" else save(*args, **kwargs)

    run.return_value = report
    if stage == "crawl":
        run.side_effect = pause
    else:
        monkeypatch.setattr(store, "save", pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, "/audit", data=form)
        try:
            assert started.wait(5)
            second = client.post("/audit", data=form)
            assert second.status_code == 409 and "already running" in second.text
            run.assert_called_once()
        finally:
            resume.set()
        assert first.result().status_code == 303
    assert client.post("/audit", data=form).status_code == 303
