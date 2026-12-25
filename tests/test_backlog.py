"""Task 008 synthetic fixtures only."""

import json
import socket
import ssl

import httpx
import pytest

from growthos.cli import main, options, parser
from growthos.crawler import safety
from growthos.crawler.fetcher import Crawl
from growthos.report.build import build
from growthos.pipeline import Unreachable
from scripts import licenses, record_live_run
from .test_crawl import Clock, U
from .test_rules import clean


@pytest.mark.parametrize(
    "target",
    [
        "localhost",
        "x.localhost.",
        "127.1",
        "0x7f000001",
        "10.0.0.1",
        "[::1]",
        "[::ffff:127.0.0.1]",
        "169.254.169.254",
    ],
)
def test_proxy_targets(target):
    with pytest.raises(ValueError):
        safety.pin(httpx.URL(f"https://{target}/"), proxied=True)


def test_proxy(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    proxy = "http://localhost:8888"
    monkeypatch.setenv("HTTPS_PROXY", proxy)

    def setting(*args):
        return options(parser().parse_args(["audit", U, *args])).crawl.proxy

    assert setting() is None
    (tmp_path / "growthos.toml").write_text('[crawl]\nproxy="http://localhost:8080"')
    assert setting() == "http://localhost:8080"
    assert setting("--proxy", proxy) == proxy
    assert main(["audit", U, "--proxy", "http://user:secret@localhost"]) == 2
    monkeypatch.setattr(safety, "resolve", lambda _: pytest.fail("local DNS"))
    calls = []

    def serve(req):
        calls.append(str(req.url))
        return httpx.Response(200, text="User-agent: *\nDisallow: /")

    def transport(**kwargs):
        assert kwargs == dict(proxy=proxy, trust_env=False)
        return httpx.MockTransport(serve)

    monkeypatch.setattr(httpx, "HTTPTransport", transport)
    assert main(["audit", U, "--proxy", proxy]) == 3
    assert calls == [U + "robots.txt"]


@pytest.mark.parametrize(
    "answer, hint",
    [
        ([], "no addresses"),
        (["198.19.0.1"], "fake-IP"),
        (["192.168.1.1"], "private"),
        (None, "DNS lookup failed"),
    ],
)
def test_dns(monkeypatch, answer, hint, capsys):
    def resolve(host):
        if answer is None:
            raise socket.gaierror()
        return answer

    monkeypatch.setattr(safety, "resolve", resolve)
    assert main(["audit", U]) == 3
    assert hint in capsys.readouterr().err


@pytest.mark.parametrize(
    "failure,hint",
    [
        (httpx.ProxyError("secret"), "Proxy unreachable"),
        (ssl.SSLError("secret"), "TLS failure"),
        (httpx.ReadTimeout("secret"), "robots unreachable"),
        (502, "robots unreachable"),
        (503, "robots unreachable"),
        (407, "Proxy authentication"),
    ],
)
def test_failures(failure, hint):
    def serve(req):
        if isinstance(failure, Exception):
            raise failure
        return httpx.Response(failure)

    with pytest.raises(OSError, match=hint) as err:
        Crawl(
            proxy="http://proxy.test",
            transport=httpx.MockTransport(serve),
            clock=Clock(),
        ).run(U)
    assert "secret" not in str(err.value)


@pytest.mark.parametrize(
    "description", ["", '<meta name="description" content="short">']
)
def test_mixed_severity(site, description):
    html = description + "<title>Synthetic duplicate</title><h1>A</h1><h3>B</h3>"
    crawl, _ = site(
        {
            "/": (200, html + '<a href="/a">A</a><a href="/b">B</a>'),
            "/a": (200, html + '<meta name="description" content="short">'),
            "/b": (200, description + "<title>X</title><h1>B</h1>"),
        }
    )
    report = build(crawl)
    by_id = {f.finding_id: f.rule_id for f in report.findings}
    order = [by_id[a.finding_ids[0]] for a in report.action_plan]
    for rule in ("CONT-002", "CONT-003"):
        (f,) = [f for f in report.findings if f.rule_id == rule]
        assert f.severity == ("low" if description and rule == "CONT-003" else "medium")
        assert len(f.affected_urls) == len(f.evidence) == 3
        assert order.count(rule) == 1
    for rule in ("TECH-006", "TECH-007", "CONT-003"):
        assert order.index(rule) < order.index("CONT-004")


@pytest.mark.parametrize("code", [0, 3, 4])
def test_record(code, site, tmp_path, monkeypatch):
    def audit(url, config, disabled):
        assert config.crawl.respect_robots and config.crawl.proxy is None and disabled
        if code:
            raise (Unreachable if code == 3 else RuntimeError)("secret")
        return build(clean(site))

    monkeypatch.setattr(record_live_run, "audit", audit)
    monkeypatch.setattr(record_live_run, "DESTINATION", tmp_path)
    assert record_live_run.main([U + "?secret", "--network", "consumer"]) == code
    (path,) = tmp_path.glob("live-*.json")
    data = json.loads(path.read_text())
    assert data.pop("timestamp")
    assert data == dict(
        network_type="consumer",
        pages=None if code else 1,
        findings_count=None if code else 0,
        partial=None if code else False,
        exit_code=code,
    )


def test_gate(monkeypatch):
    for name, expression in licenses.EXCEPTIONS.items():
        assert licenses.review(*name, expression).startswith("pass")
        assert licenses.review(name[0], "next", expression) == "blocked"
    for expr in ("GPL-3.0", "MIT OR AGPL-3.0", "MIT AND LGPL-2.1", "UNVERIFIED"):
        assert licenses.review("other", "1", expr) == "blocked"
    assert licenses.metadata("soupsieve", "2.10") == "MIT"
    monkeypatch.setattr(licenses.sys, "platform", "linux")
    assert licenses.review("pywin32", "312", "UNVERIFIED").startswith("excluded")
    monkeypatch.setattr(licenses.sys, "platform", "win32")
    assert licenses.review("pywin32", "312", "PSF") == "blocked"
