"""Pure observations over a completed crawl. Each row defines an owner action."""

import re
import json
import ssl
from urllib.parse import urlsplit
from collections import defaultdict
from .crawler.fetcher import Crawl, TEMPORARY
from .crawler.page import Page

CATEGORIES = dict(
    TECH="technical",
    CONT="content",
    CONV="conversion",
    GEO="geo_readiness",
    SAFE="technical",
)
# severity | location | expected condition | action
ROWS = {
    "TECH": [
        "critical|redirect scheme|secure final URL and permanent upgrade|Redirect plain HTTP links permanently to HTTPS",
        "medium|TLS notAfter|certificate valid beyond thirty days|Renew the security certificate before it expires",
        "high|HTTP status|successful response|Restore the page or remove obsolete links",
        "medium|redirect chain|at most two hops without loops|Point links straight to the final page",
        "low|robots.txt|readable crawl policy|Publish a crawl policy for public content",
        "medium|sitemap XML|readable list of working pages|Repair the page list and declare it in robots.txt",
        "low|head link[rel=canonical]|one self-canonical or intentional consolidation to an indexable URL|Set the preferred address for search engines",
        "medium|meta robots / X-Robots-Tag|indexing matches owner intent|Review search restrictions before removing them on public pages",
        "high|meta viewport|width=device-width|Size the layout to the phone screen",
        "low|HTML bytes|under one million bytes in this test|Trim large inline assets from the page source",
        "medium|a[href]|working internal destinations|Replace broken or indirect links with working addresses",
        "low|sitemap / incoming links|at least one link in this sample|Check whether to link this isolated page from navigation",
        "medium|click depth|core page within three clicks|Move important service links closer to the homepage",
        "medium|JSON-LD / itemscope|readable structured information|Add or repair machine-readable business details",
    ],
    "CONT": [
        "high|title|nonempty page title|Name the page after its main topic",
        "low|title|distinct concise title|Give each page a short and specific title",
        "medium|meta description|distinct concise summary|Summarize the offer and next step for search previews",
        "medium|h1-h6|one main heading and no skipped levels|Use one main heading and nest sections in order",
        "medium|img:not([alt])|alt attribute present|Describe meaningful images and use empty alt for decoration",
        "low|main text|review short copy for unanswered questions|Check whether visitors need more details before deciding",
        "low|main text similarity|distinct purpose or shared preferred URL|Compare similar pages and consolidate redundant copy",
    ],
    "CONV": [
        "high|a,button,input|recognizable next step|Add a clear way to buy, book or enquire near the offer",
        "low|action label|specific outcome|Replace vague button labels with the result of clicking",
        "medium|contact href|phone, email or messaging link|Offer a clickable contact method where appropriate",
        "medium|trust links|policy, review or company information|Link to relevant policies, reviews or company details",
        "info|title / h1 / opening|shared topic terms|Check that the opening delivers what the title promises",
    ],
    "GEO": [
        "info|robots.txt user-agent|access matches owner intent|Confirm intentional crawler blocks before changing access",
        "info|llms.txt|optional text index with a heading|Consider an optional content index for automated readers",
        "low|headings and lists|organized key facts|Group facts under clear headings and cite sources",
        "medium|Organization.name|consistent organization names|Check whether differing business names describe distinct branches",
    ],
    "SAFE": [
        "info|page source|no instruction-like patterns|Review text that looks like instructions to automated readers"
    ],
}
RULES = {}
for prefix, rows in ROWS.items():
    for n, row in enumerate(rows, 1):
        severity, selector, expected, title = row.split("|")
        key = f"{prefix}-{n:03}"
        RULES[key] = dict(
            id=key,
            category=CATEGORIES[prefix],
            severity=severity,
            selector=selector,
            expected=expected,
            title=title,
        )

CTA = re.compile(
    # Navigation nouns must stand alone so policy links don't hide missing CTAs.
    r"^\s*(?:reservations?|bookings?|enroll?ments?|sign[ -]?ups?)\s*$|"
    r"\b(?:reserve|book|request (?:a )?demo|enroll?)\b|"
    r"\bsign[ -]?up\b(?!\s+(?:policy|faq|guide)\b)|"
    r"buy|shop|cart|order|quote|call|contact|whatsapp|enquir|get started|预约|购买|联系|报价|hubungi|tempah|beli",
    re.I,
)
# Optional language, script and region segment, e.g. /zh-Hant-TW/plans.
PRICING_PATH = re.compile(
    r"/(?:[a-z]{2}(?:[-_][a-z]{4})?(?:[-_](?:[a-z]{2}|[0-9]{3}))?/)?"
    r"(?:pricing|plans)/?",
    re.I,
)
TRUST = re.compile(
    "about|review|polic|privacy|refund|testimonial|case stud|关于|评价|隐私|ulasan|tentang",
    re.I,
)
CONTACT = re.compile(
    r"^(?:tel:|mailto:|https?://(?:wa.me/|(?:api\.)?whatsapp.com/)).+",
    re.I,
)
CORE = re.compile("service|product|quote|contact|booking", re.I)


def is_contact(link: dict) -> bool:
    return link.get("protected_email", False) or bool(CONTACT.search(link["href"]))


def canonical_matches(final: str, canonical: str) -> bool:
    # Parameter variants and numbered pages may consolidate to the base URL.
    base = final.partition("?")[0]
    if canonical in (final, base):
        return True
    pagination = re.fullmatch(r"(.*/)[Pp]age/[0-9]+/?", base)
    return bool(pagination and canonical in (pagination[1], pagination[1].rstrip("/")))


def observations(c: Crawl):
    pages = c.pages
    incoming = defaultdict(set)
    names = {}
    for p in pages.values():
        for link in p.links:
            if link["internal"] and link["href"] != p.url:
                incoming[link["href"]].add(p.url)
        for item in p.fields.get("schema", []):
            if (
                isinstance(item, dict)
                and item.get("@type") == "Organization"
                and item.get("name")
            ):
                names[p.url] = str(item["name"])
    for p in c.resources:
        f = p.fields
        if f["kind"] == "robots":
            if p.status == 404:
                yield "TECH-005", p, "HTTP 404"
            if any(x != "allowed" for x in f["access"].values()):
                yield "GEO-001", p, [f["target"], f["access"]]
        if (
            f["kind"] == "map"
            and p.status not in TEMPORARY
            and (f.get("invalid") or (p.status != 200 and not c.maps))
        ):
            yield (
                "TECH-006",
                p,
                [p.status, "invalid XML" if f.get("invalid") else "unavailable"],
            )
        if f["kind"] == "llms" and (
            p.status == 404
            or (p.status == 200 and not f["excerpt"].lstrip().startswith("# "))
        ):
            yield "GEO-002", p, [p.status, f["excerpt"]]
    for p in pages.values():
        f = p.fields
        core = p.depth == 0 or bool(CORE.search(p.final))
        if p.final.startswith("http:") or (
            p.url.startswith("http:")
            and p.chain
            and p.chain[0]["status"] not in (301, 308)
        ):
            yield "TECH-001", p, [p.final, p.chain]
        if (
            p.expiry
            and ssl.cert_time_to_seconds(p.expiry) - p.fetched_at.timestamp()
            < 30 * 86400
        ):
            yield "TECH-002", p, p.expiry
        if p.status >= 400 and p.status not in TEMPORARY:
            yield "TECH-003", p, [p.status, sorted(incoming[p.url])]
            if p.url in c.entries:
                yield "TECH-006", p, [c.entries[p.url], p.status]
        if len(p.chain) >= 3 or f.get("loop"):
            yield "TECH-004", p, p.chain
        if not p.html or p.truncated:
            continue
        if f["injection"]:
            yield "SAFE-001", p, "instruction pattern detected"
        canon = f["canonical"]
        target = pages.get(canon[0]) if canon else None
        if (
            len(canon) != 1
            or not canon[0]
            or not canonical_matches(p.final, canon[0])
            or (
                target
                and (
                    (target.status >= 400 and target.status not in TEMPORARY)
                    or "noindex"
                    in (
                        target.headers.get("x-robots-tag", "")
                        + target.fields.get("meta", {}).get("robots", "")
                    ).lower()
                )
            )
        ):
            yield (
                "TECH-007",
                p,
                [
                    canon,
                    target.status if target else None,
                    target.fields.get("meta", {}).get("robots") if target else None,
                    target.headers.get("x-robots-tag") if target else None,
                ],
            )
        meta = f["meta"]
        directives = [meta.get("robots", ""), p.headers.get("x-robots-tag", "")]
        if re.search(r"\b(noindex|nofollow|none)\b", " ".join(directives), re.I):
            yield "TECH-008", p, directives
        if "width=device-width" not in meta.get("viewport", "").lower().replace(
            " ", ""
        ):
            yield "TECH-009", p, meta.get("viewport") or "absent"
        if p.size >= 1000000:
            yield "TECH-010", p, p.size
        for dest in sorted(
            {a["href"] for a in p.links if a["internal"]} & pages.keys()
        ):
            q = pages[dest]
            if q.status in TEMPORARY:
                continue
            if q.status >= 400 or len(q.chain) >= 3 or q.fields.get("loop"):
                yield "TECH-011", p, [dest, q.status, q.chain]
        if p.depth and p.url in c.entries and not incoming[p.url]:
            yield "TECH-012", p, [c.entries[p.url], 0]
        if core and p.depth >= 4:
            yield "TECH-013", p, p.depth
        if f["schema_errors"] or not (f["schema"] or f["microdata"]):
            yield "TECH-014", p, f["schema_errors"] or "no JSON-LD or microdata"
        if p.js_rendering_suspected:
            continue
        cjk = f["lang"].lower().startswith(("zh", "ja", "ko"))
        title = f["title"]
        if not title:
            yield "CONT-001", p, "empty or missing"
        for key, value, minimum, maximum in [
            ("CONT-002", title, 4 if cjk else 10, 35 if cjk else 65),
            (
                "CONT-003",
                meta.get("description", ""),
                10 if cjk else 40,
                90 if cjk else 170,
            ),
        ]:
            duplicates = [
                q.url
                for q in pages.values()
                if q.html
                and not q.js_rendering_suspected
                and q != p
                and value
                and (
                    q.fields["title"]
                    if key == "CONT-002"
                    else q.fields["meta"].get("description")
                )
                == value
            ]
            if (value or key == "CONT-003") and (
                duplicates or not minimum <= len(value) <= maximum
            ):
                yield key, p, [value, len(value), [minimum, maximum], duplicates]
        headings = f["headings"]
        levels = [int(h[1]) for h, _ in headings]
        if levels.count(1) != 1 or any(b > a + 1 for a, b in zip(levels, levels[1:])):
            yield "CONT-004", p, headings
        missing = [src for src, alt in f["images"] if alt is None]
        if missing:
            yield "CONT-005", p, missing
        main = f["main"]
        count = len(main) if cjk else f["words"]
        if count < 100:
            yield (
                "CONT-006",
                p,
                [
                    count,
                    "characters" if cjk else "words",
                    f["lang"],
                    "below 100, review page purpose",
                ],
            )
        if count >= 100 and canon in ([], [p.final]):
            tokens = set(main.lower().split())
            for q in pages.values():
                if (
                    q.url >= p.url
                    or not q.html
                    or q.js_rendering_suspected
                    or q.fields["canonical"] not in ([], [q.final])
                ):
                    continue
                other = set(q.fields["main"].lower().split())
                ratio = len(tokens & other) / max(1, len(tokens | other))
                if ratio >= 0.9:
                    yield (
                        "CONT-007",
                        p,
                        [q.url, "word set overlap", ratio, q.content_hash],
                    )
        labels = [a["anchor"] for a in p.links]
        pricing = PRICING_PATH.fullmatch(urlsplit(p.final).path)
        if (core or pricing) and not any(CTA.search(x) for x in labels):
            yield "CONV-001", p, "no matching label (EN/ZH/MS)"
        vague = [x for x in labels if x.lower() in ("click here", "submit", "here")]
        if vague:
            yield "CONV-002", p, vague
        if core and not any(is_contact(a) for a in p.links):
            yield "CONV-003", p, "no matching contact link"
        if core and not any(
            TRUST.search(a["anchor"] + " " + a["href"]) for a in p.links
        ):
            yield "CONV-004", p, "no matching trust link"
        h1 = " ".join(t for h, t in headings if h == "h1")
        if (
            title
            and h1
            and not set(title.lower().split())
            & set((h1 + " " + main[:120]).lower().split())
        ):
            yield "CONV-005", p, [title, h1, main[:120], "no shared terms"]
        if core and len(headings) < 2 and not f["structures"]:
            yield "GEO-003", p, [len(headings), f["structures"]]
        if p.url in names and len(set(names.values())) > 1:
            yield "GEO-004", p, names


def evidence(
    p: Page,
    i: int,
    value: object,
    selector: str,
    expected: str,
    grade: str = "measured",
) -> dict:
    return dict(
        evidence_id=f"e-{i:04}",
        url=p.url,
        observed=json.dumps(value, ensure_ascii=False)
        if not isinstance(value, str)
        else value,
        selector=selector,
        expected=expected,
        evidence_grade=grade,
        status_code=p.status,
        content_hash=p.content_hash,
        fetched_at=p.fetched_at,
        provenance="crawler",
    )
