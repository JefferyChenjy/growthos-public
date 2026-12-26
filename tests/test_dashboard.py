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
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT", raising=False)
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


def test_wizard(web, google, site, capsys, caplog):
    from urllib.parse import urlsplit, parse_qs
    from growthos import wizard
    from growthos.connectors import auth

    client, form, run = web
    csrf = dict(csrf=form["csrf"])
    assert "Not connected" in client.get("/google").text
    for action in ("client", "start", "defaults", "disconnect"):
        assert client.post("/google/" + action, data={"csrf": "bad"}).status_code == 403
    response = client.post(
        "/google/client",
        data=dict(csrf, client_id="SECRET_ID", client_secret="SECRET_CLIENT"),
    )
    assert "Client saved" in response.text and "SECRET" not in response.text
    assert wizard.client_path().stat().st_mode & 0o777 == 0o600
    assert auth.cache().parent.stat().st_mode & 0o777 == 0o700

    def start():
        result = client.post("/google/start", data=csrf)
        assert result.status_code == 303
        params = parse_qs(urlsplit(result.headers["location"]).query)
        assert params["scope"] == [auth.SCOPES]
        assert params["code_challenge_method"] == ["S256"]
        assert "SECRET_CLIENT" not in result.headers["location"]
        assert params["redirect_uri"] == [str(client.base_url) + "/google/callback"]
        return "/google/callback?state=" + params["state"][0]

    denied = start()
    assert client.get(denied + "&error=access_denied").status_code == 400
    assert client.get(denied + "&code=replay").status_code == 400
    callback = start() + "&code=SECRET_CODE"
    assert client.get("/google/callback?state=bad&code=bad").status_code == 400
    assert not google
    # httpx logs outbound URLs at INFO. Simulate the browser without logging codes.
    from http.client import HTTPConnection

    def complete():
        conn = HTTPConnection(client.base_url.host, client.base_url.port, timeout=3)
        conn.request("GET", callback)
        response = conn.getresponse()
        assert b"SECRET" not in response.read()
        conn.close()
        return response.status

    assert complete() == 303
    page = client.get("/google")
    assert "Connected Google account" in page.text and "SECRET" not in page.text
    assert "sc-domain:example.org" in page.text and "properties/123" in page.text
    assert complete() == 400
    assert b"code_verifier=" in google[0].content
    assert (
        client.post(
            "/google/defaults", data=dict(csrf, ga4="properties/999")
        ).status_code
        == 400
    )
    choices = dict(
        csrf, gsc="sc-domain:example.org", ga4="properties/123", website="example.org"
    )
    assert client.post("/google/defaults", data=choices).status_code == 200
    assert auth.cache().stat().st_mode & 0o777 == 0o600
    assert client.get("/google").text.count(" selected>") == 2
    review = BeautifulSoup(client.post("/audit", data=form).text, "html.parser")
    assert not review.select_one("[name=google]").has_attr("checked")
    form["url"] = "example.org"
    review = BeautifulSoup(client.post("/audit", data=form).text, "html.parser")
    assert review.select_one("[name=google]").has_attr("checked")
    form["reviewed"] = review.select_one("[name=reviewed]")["value"]
    run.return_value = build(site({"/": (200, "<title>Synthetic</title>")})[0])
    previous = len(google)
    assert client.post("/audit", data=form).status_code == 303
    assert len(google) == previous
    result = client.post("/audit", data=dict(form, google="on"))
    report = client.get(result.headers["location"] + ".json")
    assert {m["source"] for m in report.json()["measurements"]} == {"gsc", "ga4"}
    assert "SECRET" not in report.text + caplog.text + str(capsys.readouterr())
    assert "Disconnected locally" in client.post("/google/disconnect", data=csrf).text
    assert not auth.cache().exists()
    start()


def test_google_matching():
    from growthos.wizard import Defaults

    domain = Defaults(gsc="sc-domain:example.org")
    assert domain.matches("https://shop.example.org/")
    assert not domain.matches("https://fakeexample.org/")
    prefix = Defaults(gsc="https://example.org/shop/")
    assert prefix.matches("https://example.org/shop/item")
    assert not prefix.matches("http://example.org/shop/")
    assert not Defaults(ga4="properties/123").matches("https://example.org/")


@pytest.fixture
def saved_token(web):
    from growthos.connectors import auth

    auth.save_private(
        auth.cache(),
        {
            "client_id": "SECRET_ID",
            "client_secret": "SECRET_CLIENT",
            "refresh_token": "SECRET_REFRESH",
            "defaults": {
                "gsc": "sc-domain:example.org",
                "ga4": "properties/123",
                "website": "example.org",
            },
            "revision": "synthetic",
        },
    )
    return auth.cache()


@pytest.mark.parametrize("problem", ["json", "permissions", "schema", "defaults"])
def test_google_recovery(web, saved_token, problem, site, monkeypatch, caplog):
    from growthos.connectors import api, auth

    client, form, run = web
    monkeypatch.setattr(
        api, "fetch", Mock(side_effect=AssertionError("unexpected Google call"))
    )
    if problem == "json":
        saved_token.write_text('{"broken": "SECRET')
    elif problem == "permissions":
        saved_token.chmod(0o644)
    elif problem == "schema":
        saved_token.write_text('["SECRET"]')
    else:
        record = auth.read_private(saved_token)
        auth.save_private(saved_token, dict(record, defaults={"ga4": "SECRET"}))
    page = client.get("/google")
    assert page.status_code == 200
    assert "Reconnect" in page.text and "Disconnect" in page.text
    assert "Save defaults" not in page.text
    run.return_value = build(site({"/": (200, "<title>Synthetic</title>")})[0])
    result = client.post("/audit", data=form)
    assert result.status_code == 303
    report = client.get(result.headers["location"] + ".json")
    assert report.status_code == 200 and "measurements" not in report.json()
    assert saved_token.exists()
    response = client.post("/google/disconnect", data={"csrf": form["csrf"]})
    assert response.status_code == 200 and "Not connected" in response.text
    assert not saved_token.exists()
    assert "SECRET" not in page.text + response.text + caplog.text
    api.fetch.assert_not_called()


@pytest.mark.parametrize("failed", ["gsc", "ga4"])
def test_property_load_failure_preserves_defaults(
    web, saved_token, failed, monkeypatch
):
    from growthos.connectors import api

    client, form, _ = web
    before = saved_token.read_bytes()

    def properties(name):
        if name == failed:
            return api.Result(limitations=["synthetic outage"])
        return api.Result(
            properties=["sc-domain:example.org" if name == "gsc" else "properties/123"]
        )

    monkeypatch.setattr(api, "fetch", properties)
    page = client.get("/google")
    assert page.status_code == 200
    assert "Saved defaults are unchanged" in page.text
    assert "/google/defaults" not in page.text
    stale = client.post(
        "/google/defaults", data={"csrf": form["csrf"], "gsc": "", "ga4": ""}
    )
    assert stale.status_code == 400
    assert saved_token.read_bytes() == before
    failed = None
    assert client.get("/google").text.count(" selected>") == 2


def test_reconnect_with_corrupt_token(web, saved_token):
    from growthos import wizard
    from growthos.connectors import auth

    client, form, _ = web
    auth.save_private(wizard.client_path(), wizard.client())
    saved_token.write_text("broken")
    page = client.get("/google")
    assert "/google/start" in page.text and "Reconnect" in page.text
    result = client.post("/google/start", data={"csrf": form["csrf"]})
    assert result.status_code == 303
    assert result.headers["location"].startswith("https://accounts.google.com/")
    assert "SECRET_CLIENT" not in result.headers["location"]


@pytest.mark.parametrize("origin", [None, "null", "{base}", "{base}/"])
def test_wizard_origin_with_current_token(web, origin):
    client, form, _ = web
    headers = {} if origin is None else {"Origin": origin.format(base=client.base_url)}
    response = client.post(
        "/google/client",
        headers=headers,
        data={
            "csrf": form["csrf"],
            "client_id": "synthetic",
            "client_secret": "SECRET_CLIENT",
        },
    )
    assert response.status_code == 200 and "Client saved" in response.text


@pytest.mark.parametrize("origin", [None, "null", "{base}/"])
@pytest.mark.parametrize(
    "token, reason, message",
    [
        ("", "csrf_missing", "Missing form token"),
        ("SECRET_STALE", "csrf_invalid", "Invalid or expired form token"),
    ],
)
def test_origin_never_bypasses_csrf(web, capsys, origin, token, reason, message):
    client, form, _ = web
    headers = {} if origin is None else {"Origin": origin.format(base=client.base_url)}
    data = {"client_id": "synthetic", "client_secret": "SECRET_CLIENT"}
    if token:
        data["csrf"] = token
    response = client.post("/google/client", headers=headers, data=data)
    assert response.status_code == 403 and message in response.text
    log = capsys.readouterr().err
    assert reason in log
    assert "SECRET" not in log + response.text
    assert form["csrf"] not in log
    # A fresh form recovers without weakening token verification.
    fresh = BeautifulSoup(client.get("/google").text, "html.parser")
    data["csrf"] = fresh.select_one("[name=csrf]")["value"]
    assert client.post("/google/client", headers=headers, data=data).status_code == 200


@pytest.mark.parametrize(
    "origin",
    [
        "https://{authority}",
        "http://127.0.0.1:1/",
        "http://SECRET.test/",
        "http://{authority}/SECRET",
        "null/",
        "",
    ],
)
def test_foreign_or_malformed_origin(web, capsys, origin):
    client, form, _ = web
    value = origin.format(authority=client.base_url.netloc.decode())
    response = client.post(
        "/google/disconnect", headers={"Origin": value}, data={"csrf": form["csrf"]}
    )
    assert response.status_code == 403 and "Origin mismatch" in response.text
    log = capsys.readouterr().err
    assert "origin_mismatch" in log
    assert "SECRET" not in log + response.text
    assert form["csrf"] not in log


def test_rejection_reasons(web, monkeypatch, capsys):
    client, form, _ = web
    data = {"csrf": form["csrf"]}
    path = "/google/disconnect"
    response = client.post(path, headers={"Host": "SECRET.test"}, data=data)
    assert response.status_code == 403 and "Host mismatch" in response.text
    response = client.post(
        path, headers=[("Origin", "null"), ("Origin", "https://SECRET.test")], data=data
    )
    assert response.status_code == 403 and "Origin mismatch" in response.text
    monkeypatch.setenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT", "SECRET_PATH")
    response = client.post(path, data=data)
    assert response.status_code == 403 and "service account mode" in response.text
    log = capsys.readouterr().err
    assert [
        line
        for line in log.splitlines()
        if line.startswith("Dashboard request rejected:")
    ] == [
        "Dashboard request rejected: host_mismatch",
        "Dashboard request rejected: origin_mismatch",
        "Dashboard request rejected: service_account",
    ]
    assert "SECRET" not in log + response.text
