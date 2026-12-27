"""Synthetic site only."""

import gzip
import zlib
import threading

import pytest
import httpx
from growthos.crawler import safety
from growthos.crawler.fetcher import Crawl
from growthos.crawler.robots import Policy

U = "https://fixture.test/"


class Clock:
    t = 0

    def sleep(self, n):
        self.t += n

    def monotonic(self):
        return self.t


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(
        safety, "resolve", lambda h: ["8.8.8.8"] if h == "fixture.test" else [h]
    )

    def run(routes, **opts):
        clock = Clock()
        calls = []

        def serve(req):
            assert req.url.host == "8.8.8.8" and req.headers["host"] == "fixture.test"
            calls.append((req.url.path, clock.t))
            item = routes.get(req.url.path, (404, ""))
            if isinstance(item, list):
                item = item.pop(0)
            if callable(item):
                return item(req, clock)
            if isinstance(item, Exception):
                raise item
            code, text, *headers = item
            return httpx.Response(
                code,
                text=text,
                headers=headers[0] if headers else {"content-type": "text/html"},
            )

        c = Crawl(transport=httpx.MockTransport(serve), clock=clock, **opts).run(U)
        return c, calls

    return run


def test_policy(site):
    with pytest.raises(PermissionError):
        site({"/robots.txt": (500, "")})
    with pytest.raises(PermissionError, match="Disallow"):
        site({"/robots.txt": (200, "User-agent: *\nDisallow: /")})
    assert not Policy("User-agent: *\nDisallow: /*\nAllow: /yes$").blocked(
        U + "yes", "bot"
    )
    c, calls = site(
        {
            "/robots.txt": (200, "User-agent: *\nCrawl-delay: 2\nDisallow: /no"),
            "/": (
                200,
                '<title>Hello</title><a href="/no">x</a><a href="https://external.com">out</a>',
            ),
            "/llms.txt": (429, "", {"retry-after": "4"}),
            "/sitemap.xml": (200, "<urlset><url><loc>" + U + "ok</loc></url></urlset>"),
        }
    )
    assert calls[:5] == [
        ("/robots.txt", 0),
        ("/", 2),
        ("/llms.txt", 4),
        ("/llms.txt", 8),
        ("/sitemap.xml", 12),
    ]
    assert list(c.pages) == [U, U + "ok"] and c.pages[U].fields["title"] == "Hello"
    assert not any(x == "/no" for x, _ in calls)


@pytest.mark.parametrize(
    "addr",
    [
        "127.0.0.1",
        "169.254.169.254",
        "10.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "224.0.0.1",
    ],
)
def test_private(monkeypatch, addr):
    monkeypatch.setattr(safety, "resolve", lambda h: ["8.8.8.8", addr])
    with pytest.raises(ValueError):
        safety.pin(httpx.URL(U))


def test_redirect(site):
    with pytest.raises(ValueError):
        site({"/": (301, "", {"location": "http://127.0.0.1/"})})


def test_encoding_and_budget(site):
    policy = Policy("User-agent: *\nDisallow: /private\nDisallow: /入口")
    assert policy.blocked(U + "%70rivate", "bot")
    assert policy.blocked(U + "%E5%85%A5%E5%8F%A3", "bot")
    c, calls = site(
        {
            "/robots.txt": (200, "User-agent: *\nDisallow: /hidden"),
            "/": (
                200,
                '<a href="/hidden">x</a><a href="/ok">y</a><a href="/last">z</a>',
            ),
            "/ok": (200, "yes"),
        },
        limit=2,
    )
    assert list(c.pages) == [U, U + "ok"] and "max_pages" in c.limits
    assert all(path not in ("/hidden", "/last") for path, _ in calls)


def test_loop_huge_and_timeout(site):
    c, _ = site(
        {
            "/": (200, '<a href="/loop">loop</a><a href="/big">big</a>'),
            "/loop": (302, "", {"location": "/loop"}),
            "/big": (200, "x" * 5000001, {"content-type": "application/octet-stream"}),
        }
    )
    assert c.pages[U + "loop"].fields["loop"]
    big = c.pages[U + "big"]
    assert big.size == 5000000 and big.truncated and not big.html
    c, _ = site({"/": (200, '<a href="/slow">slow</a>')}, timeout=1)
    assert c.limits == {"timeout"} and len(c.pages) == 1


def test_robots_wall_and_rebinding(site, monkeypatch):
    with pytest.raises(PermissionError):
        site({"/robots.txt": (200, "<html>Access denied")})
    answers = iter([["8.8.8.8"], ["127.0.0.1"]])
    monkeypatch.setattr(safety, "resolve", lambda host: next(answers))
    with pytest.raises(ValueError, match="unsafe DNS"):
        site({"/": (200, "never")})


def test_hang_isolated(site):
    release = threading.Event()

    def hang(req, clock):
        release.wait(3)
        return httpx.Response(200)

    try:
        c, calls = site(
            {
                "/": (200, '<a href="/hang">H</a><a href="/a">A</a><a href="/b">B</a>'),
                "/hang": hang,
                "/a": (200, "A"),
                "/b": (200, "B"),
            },
            timeout=4,
            limit=4,
        )
        assert not release.is_set()
        assert list(c.pages) == [U, U + "a", U + "b"]
        assert c.issues == [U + "hang page timeout"]
        assert not c.limits
    finally:
        release.set()


@pytest.mark.parametrize(
    "encoding,compress", [("gzip", gzip.compress), ("deflate", zlib.compress)]
)
def test_compressed(site, encoding, compress):
    def compressed(req, clock):
        return httpx.Response(
            200,
            stream=httpx.ByteStream(compress(b"<title>Synthetic</title>")),
            headers={"content-encoding": encoding, "content-type": "text/html"},
        )

    c, _ = site({"/": compressed})
    assert c.pages[U].fields["title"] == "Synthetic"


def test_failure_reasons(site):
    paths = ["timeout", "compressed", "reset", "tls", "http", "blocked", "ok"]
    c, calls = site(
        {
            "/robots.txt": (200, "User-agent: *\nDisallow: /blocked"),
            "/": (200, "".join(f'<a href="/{p}">{p}</a>' for p in paths)),
            "/timeout": httpx.ReadTimeout("slow"),
            "/compressed": lambda req, clock: httpx.Response(
                200,
                stream=httpx.ByteStream(b"bad"),
                headers={"content-encoding": "gzip"},
            ),
            "/reset": httpx.ConnectError("connection reset"),
            "/tls": httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED]"),
            "/http": (503, "", {"retry-after": "4"}),
            "/ok": (200, "yes"),
        },
        limit=4,
    )
    assert not c.limits and U + "ok" in c.pages
    for path, reason in zip(
        paths,
        [
            "page timeout",
            "invalid compressed",
            "connection reset",
            "TLS failure",
            "HTTP 503",
            "robots disallowed",
        ],
    ):
        assert any(issue.startswith(U + path + " " + reason) for issue in c.issues)
    assert [p for p, _ in calls][4:] == [
        "/timeout",
        "/compressed",
        "/reset",
        "/reset",
        "/tls",
        "/http",
        "/http",
        "/ok",
    ]
    assert calls[-1][1] - calls[-2][1] >= 4


def test_retry_shares_deadline(site):
    budgets = []

    def fail(req, clock):
        budgets.append(req.extensions["timeout"]["connect"])
        clock.sleep(1)
        raise httpx.ConnectError("reset")

    c, _ = site(
        {
            "/": (200, '<a href="/fail">F</a><a href="/ok">O</a>'),
            "/fail": fail,
            "/ok": (200, "ok"),
        },
        timeout=12,
    )
    assert budgets == [2.5, 1.5]
    assert U + "ok" in c.pages


def test_unattempted_only(site):
    c, calls = site({"/": (200, '<a href="/a">A</a><a href="/b">B</a>')}, timeout=2)
    assert c.issues == [U + "a audit budget", U + "b audit budget"]
    assert c.limits == {"timeout"}
    assert len(calls) == 4


def test_redirect_does_not_reset_retry(site):
    c, calls = site(
        {
            "/": (200, '<a href="/first">F</a><a href="/ok">O</a>'),
            "/first": [httpx.ConnectError("reset"), (302, "", {"location": "/next"})],
            "/next": httpx.ConnectError("reset"),
            "/ok": (200, "ok"),
        },
        limit=2,
    )
    assert [path for path, _ in calls][4:] == ["/first", "/first", "/next", "/ok"]
    assert c.issues == [U + "first connection reset"]
    assert U + "ok" in c.pages


def test_compression_ratio_cap(site):
    def compressed(req, clock):
        return httpx.Response(
            200,
            stream=httpx.ByteStream(gzip.compress(b"x" * 500000)),
            headers={"content-encoding": "gzip"},
        )

    c, _ = site({"/": (200, '<a href="/large">L</a>'), "/large": compressed})
    assert c.issues == [U + "large compressed response ratio exceeded"]


@pytest.mark.parametrize("status", [429, 503])
def test_transient_response_recovers_with_pacing(site, status):
    def slow(req, clock):
        clock.sleep(1)
        return httpx.Response(200, text="Recovered")

    crawl, calls = site(
        {
            "/": (200, '<a href="/collections/all">Shop</a><a href="/next">More</a>'),
            "/collections/all": [(status, "", {"Retry-After": "3"}), slow],
            "/next": (200, "Next"),
        }
    )
    assert [name for name, _ in calls[-3:]] == [
        "/collections/all",
        "/collections/all",
        "/next",
    ]
    assert calls[-2][1] - calls[-3][1] >= 3
    assert calls[-1][1] - calls[-2][1] >= 2
    assert not crawl.issues
    assert crawl.pages[U + "collections/all"].status == 200


def test_persistent_throttle_stops_and_distinguishes_timeouts(site):
    from growthos.report.build import build

    c, calls = site(
        {
            "/": (
                200,
                "".join(
                    f'<a href="/{x}">{x}</a>'
                    for x in ("slow", "collections/all", "retry", "last")
                ),
            ),
            "/slow": httpx.ReadTimeout("SECRET"),
            "/collections/all": (429, "", {"Retry-After": "invalid"}),
            "/retry": (429, ""),
        }
    )
    assert [name for name, _ in calls[5:]] == [
        "/collections/all",
        "/collections/all",
        "/retry",
    ]
    assert calls[6][1] - calls[5][1] >= 1 and calls[7][1] - calls[6][1] >= 2
    report = build(c)
    assert report.meta.mode.partial
    reasons = report.meta.mode.partial_reasons
    assert U + "slow page timeout" in reasons
    assert U + "collections/all HTTP 429 rate-limited" in reasons
    assert U + "last host stopped after HTTP 429/503 backoff" in reasons
    assert not {"TECH-011", "TECH-003"} & {f.rule_id for f in report.findings}


def test_retry_after_http_date_and_long_delay(site, monkeypatch):
    from email.utils import formatdate

    monkeypatch.setattr(Clock, "time", lambda self: self.t, raising=False)
    c, calls = site(
        {
            "/": (200, '<a href="/shop">Shop</a><a href="/next">More</a>'),
            "/shop": [
                (503, "", {"Retry-After": formatdate(7, usegmt=True)}),
                (429, "", {"Retry-After": "3600"}),
            ],
        }
    )
    assert calls[-1] == ("/shop", 7)
    assert c.issues == [
        U + "shop HTTP 429 rate-limited",
        U + "next deferred by HTTP 429/503 backoff",
    ]
    assert c.duration < 120


@pytest.mark.parametrize("status", [408, 429, 503, 504])
def test_unavailable_destination_is_not_broken(site, status):
    from growthos.report.build import build

    c, calls = site(
        {
            "/": (200, '<a href="/unavailable">Shop</a><a href="/missing">Missing</a>'),
            "/unavailable": (status, ""),
            "/missing": (404, ""),
        }
    )
    r = build(c)
    broken = next(f for f in r.findings if f.rule_id == "TECH-011")
    assert len(broken.evidence) == 1 and "/missing" in broken.evidence[0].observed
    assert any(f"HTTP {status}" in reason for reason in r.meta.mode.partial_reasons)


def test_retry_after_outlives_page_budget(site):
    c, calls = site(
        {
            "/": (200, '<a href="/busy">Shop</a><a href="/later">More</a>'),
            "/busy": (429, "", {"retry-after": "30"}),
        }
    )
    assert calls[-1][0] == "/busy"
    assert [path for path, _ in calls].count("/busy") == 1
    assert c.issues == [
        U + "busy HTTP 429 rate-limited",
        U + "later deferred by HTTP 429/503 backoff",
    ]
    assert "timeout" not in c.limits


def test_throttle_retry_does_not_reset_on_redirect(site):
    c, calls = site(
        {
            "/": (200, '<a href="/busy">Shop</a>'),
            "/busy": [(503, ""), (302, "", {"location": "/new"})],
            "/new": (429, ""),
        }
    )
    assert [path for path, _ in calls[4:]] == ["/busy", "/busy", "/new"]
    assert c.issues == [U + "busy HTTP 429 rate-limited"]
