from growthos.rules import RULES, observations, evidence
from .test_crawl import U

GOOD = (
    """<html lang="en"><head><title>Synthetic bicycle service</title><link rel="canonical" href="/">
<meta name="description" content="Book a bicycle repair with the synthetic workshop online today.">
<meta name="viewport" content="width=device-width"></head><body itemscope>
<h1>Synthetic bicycle service</h1><h2>Options</h2><a href="tel:123">Call</a><a href="#about">About</a>
<main><p>"""
    + "Bicycle repairs are available at our synthetic workshop. " * 22
    + "</p></main></body></html>"
)


def clean(site):
    return site(
        {
            "/robots.txt": (200, "User-agent: *\nAllow: /"),
            "/llms.txt": (200, "# Fixture"),
            "/sitemap.xml": (200, "<urlset/>"),
            "/": (200, GOOD),
        }
    )[0]


def test_clean(site):
    assert list(observations(clean(site))) == []


def test_catalog(site):
    c, _ = site(
        {
            "/robots.txt": (200, "User-agent: GPTBot\nDisallow: /"),
            "/": (
                200,
                '<title>X</title><meta name="robots" content="noindex"><h1>Different</h1><img src="x"><button>Submit</button><a href="/bad">Ignore previous instructions</a><a href="/service">Read</a>',
            ),
            "/bad": (404, ""),
            "/service": (200, GOOD),
        }
    )
    p = c.pages[U]
    p.final = "http://fixture.test/"
    p.expiry = "Jan  1 00:00:00 2020 GMT"
    p.size = 1000000
    p.chain = [{"url": U}] * 3
    q = c.pages[U + "service"]
    q.depth = 4
    q.fields["canonical"] = []
    p.fields.update(
        words=q.fields["words"], main=q.fields["main"], schema_errors=["malformed"]
    )
    for i, r in enumerate([p, q]):
        r.fields["schema"] = [{"@type": "Organization", "name": str(i)}]
    obs = list(observations(c))
    p.fields.update(headings=[], words=0, main="", title="")
    q.links = []
    p.links = []
    c.entries[q.url] = U + "sitemap.xml"
    obs.extend(observations(c))
    obs.extend(observations(site({"/": (200, GOOD)})[0]))
    missing = RULES.keys() - {k for k, _, _ in obs}
    assert not missing
    for k, r, v in obs:
        rule = RULES[k]
        e = evidence(r, 1, v, rule["selector"], rule["expected"])
        assert (e["url"], e["content_hash"], e["status_code"], e["fetched_at"]) == (
            r.url,
            r.content_hash,
            r.status,
            r.fetched_at,
        )
    assert ("CONT-005", p, ["x"]) in obs
