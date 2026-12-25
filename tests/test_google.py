"""All credentials, properties and metrics below are synthetic."""

import json
import threading
from urllib.parse import parse_qs, urlsplit
import httpx
import pytest

from growthos.connectors import api, auth
from growthos.report.build import build
from growthos.report.render import render
from growthos.service import google_properties, google_evidence
from .test_rules import clean


@pytest.fixture
def google(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT", raising=False)
    requests = []

    def handler(request):
        requests.append(request)
        path = request.url.path
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(
                200,
                json={
                    "access_token": "SECRET_ACCESS",
                    "refresh_token": "SECRET_REFRESH",
                },
            )
        assert request.headers["authorization"] == "Bearer SECRET_ACCESS"
        if path.endswith("/sites"):
            data = {"siteEntry": [{"siteUrl": "sc-domain:example.org"}]}
        elif path.endswith("/accountSummaries"):
            data = {
                "accountSummaries": [
                    {"propertySummaries": [{"property": "properties/123"}]}
                ]
            }
        elif path.endswith("/query"):
            data = {
                "rows": [
                    {
                        "keys": [f"https://example.org/{i}"],
                        "position": i,
                        "clicks": 0,
                        "access_token": "SECRET_ACCESS",
                    }
                    for i in range(8)
                ]
            }
        elif path.endswith("/sitemaps"):
            data = {
                "sitemap": [{"path": "https://example.org/map", "isPending": False}]
            }
        elif path.endswith(":inspect"):
            data = {"inspectionResult": {"indexStatusResult": {"verdict": "PASS"}}}
        elif path.endswith(":runReport"):
            data = {
                "rows": [
                    {
                        "dimensionValues": [{"value": "<synthetic>"}],
                        "metricValues": [
                            {"value": "0"},
                            {"value": "1"},
                            {"value": "2"},
                        ],
                    }
                ]
            }
        else:
            pytest.fail("unexpected endpoint")
        return httpx.Response(200, json=data)

    original = httpx.Client.__init__

    def init(self, **kw):
        kw.setdefault("transport", httpx.MockTransport(handler))
        original(self, **kw)

    monkeypatch.setattr(httpx.Client, "__init__", init)
    return requests


def test_loopback(google, tmp_path, monkeypatch, capsys, caplog):
    path = tmp_path / "desktop.json"
    path.write_text(
        json.dumps(
            {"installed": {"client_id": "synthetic", "client_secret": "SECRET_CLIENT"}}
        )
    )

    def consent(message, **kwargs):
        params = parse_qs(urlsplit(message).query)
        assert params["scope"] == [auth.SCOPES] and auth.SCOPES.count(".readonly") == 2
        uri = params["redirect_uri"][0]
        assert uri.startswith("http://127.0.0.1:")

        def callback():
            from http.client import HTTPConnection

            for state in ["wrong", params["state"][0]]:
                conn = HTTPConnection(urlsplit(uri).netloc, timeout=3)
                conn.request("GET", f"/?state={state}&code=SECRET_CODE")
                conn.getresponse().read()
                conn.close()

        threading.Thread(target=callback).start()

    monkeypatch.setattr(auth, "print", consent, raising=False)
    auth.login(path)
    assert auth.cache().stat().st_mode & 0o777 == 0o600
    assert "SECRET_ACCESS" not in auth.cache().read_text()
    assert b"code_verifier=" in google[0].content
    assert google_properties("gsc")["properties"] == ["sc-domain:example.org"]
    assert b"SECRET_REFRESH" in google[1].content
    auth.cache().chmod(0o644)
    assert google_properties("ga4")["limitations"]
    assert len(google) == 3
    assert "SECRET" not in str(capsys.readouterr()) + caplog.text


def test_measurements(google, site, tmp_path, monkeypatch):
    key = tmp_path / "service.json"
    key.write_text(
        json.dumps(
            {"private_key": "SECRET_KEY", "client_email": "synthetic@example.org"}
        )
    )
    key.chmod(0o600)
    monkeypatch.setenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT", str(key))

    def sign(payload, key, algorithm):
        assert payload["scope"] == auth.SCOPES and algorithm == "RS256"
        return "SECRET_ASSERTION"

    monkeypatch.setattr(auth.jwt, "encode", sign)
    assert google_properties("ga4")["properties"] == ["properties/123"]
    r = build(clean(site))
    assert "measurements" not in r.model_dump()
    api.enrich(
        r,
        [
            api.Query(source=s, property=p, start="2025-01-01", end="2025-01-31")
            for s, p in [("gsc", "sc-domain:example.org"), ("ga4", "123")]
        ],
    )
    assert len(r.measurements) == 6
    assert "No search volume, ranking" not in r.model_dump_json()
    assert sum(req.url.path.endswith(":inspect") for req in google) == 5
    assert r.measurements[0].start_date == "2025-01-01"
    assert r.measurements[-1].rows[0]["keyEvents"] == "2"
    assert r.measurements[-1].rows[0]["sessions"] == "0"
    assert "traffic" not in r.no_evidence_areas
    html, md = render(r)
    assert "SECRET" not in html + md + r.model_dump_json()
    assert "<synthetic>" not in html + md
    assert "measured" in html and "GA4" in md


def test_failure_and_empty(google, monkeypatch):
    monkeypatch.setattr(auth, "access", lambda http: "SECRET")
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda *a, **k: httpx.Response(
            403,
            request=httpx.Request("POST", "https://example.org"),
            json={"error": "SECRET"},
        ),
    )
    result = google_evidence("ga4", "123")
    assert (
        result["limitations"]
        and not result["measurements"]
        and "SECRET" not in str(result)
    )
    with pytest.raises(ValueError):
        google_evidence("ga4", "../123")
    with pytest.raises(ValueError):
        google_evidence("ga4", "123", "2025-02-01", "2025-01-01")


def test_optional_cli(google, site, tmp_path, monkeypatch, capsys):
    from growthos import cli

    monkeypatch.setattr(cli, "audit", lambda *a: build(clean(site)))
    monkeypatch.setattr(auth, "access", lambda http: "SECRET_ACCESS")
    for name, flags in [
        ("plain", []),
        (
            "connected",
            [
                "--ga4-property",
                "123",
                "--start-date",
                "2025-01-01",
                "--end-date",
                "2025-01-31",
            ],
        ),
    ]:
        out = tmp_path / name
        assert (
            cli.main(
                [
                    "audit",
                    "https://example.org",
                    "--no-ai",
                    "--data-dir",
                    str(tmp_path),
                    "--output-dir",
                    str(out),
                    *flags,
                ]
            )
            == 0
        )
        report = json.loads((out / "report.json").read_text())
        if flags:
            assert report["measurements"][0]["end_date"] == "2025-01-31"
            assert json.loads(google[0].content)["dateRanges"] == [
                {"startDate": "2025-01-01", "endDate": "2025-01-31"}
            ]
        else:
            assert not google and "measurements" not in report
    assert "SECRET" not in str(capsys.readouterr())


def test_no_metrics_in_empty_response(google, monkeypatch):
    monkeypatch.setattr(auth, "access", lambda http: "SECRET_ACCESS")
    monkeypatch.setattr(
        httpx.Client,
        "post",
        lambda *a, **k: httpx.Response(
            200, request=httpx.Request("POST", "https://example.org"), json={}
        ),
    )
    result = google_evidence("ga4", "123")
    assert result["measurements"] == []
    assert len(result["limitations"]) == 2
