import json
import re
import httpx
from bs4 import BeautifulSoup, Comment
from trafilatura import extract
from courlan import extract_domain
from pydantic import BaseModel, AwareDatetime


class Page(BaseModel):
    url: str
    final: str
    status: int
    fetched_at: AwareDatetime
    content_hash: str
    headers: dict[str, str]
    size: int
    response_ms: int
    depth: int
    chain: list[dict] = []
    truncated: bool = False
    expiry: str = ""
    extraction_warnings: list[str] = []
    html: bool = False
    fields: dict = {}
    links: list[dict] = []
    js_rendering_suspected: bool = False


def domain(url: httpx.URL) -> str:
    if url.host.endswith(".myshopify.com"):
        return url.host
    return extract_domain(str(url), fast=False) or url.host


def join(base: httpx.URL, value: str) -> httpx.URL | None:
    try:
        if not value.strip() or value.startswith("#"):
            return None
        u = base.join(value.strip()).copy_with(fragment=None)
        if (
            u.scheme in ("http", "https")
            and u.host
            and not u.userinfo
            and u.port is None
        ):
            return u
    except (ValueError, httpx.InvalidURL):
        pass
    return None


INJECTION = re.compile(
    r"ignore (?:all )?(?:previous|prior)|system prompt|disregard .*instructions|<\|im_start",
    re.I,
)


def parse(p: Page, body: bytes) -> None:
    try:
        soup = BeautifulSoup(body, "lxml")
        base = httpx.URL(p.final)
        origin = base
        if soup.base:
            base = join(base, soup.base.get("href", "")) or base
        fields = p.fields
        fields.update(
            title=soup.title.get_text(strip=True) if soup.title else "",
            lang=soup.html.get("lang", "") if soup.html else "",
            canonical=[
                str(join(base, t.get("href", "")) or "")
                for t in soup.select("head link[rel~=canonical]")
            ],
            hreflang=[
                (t.get("hreflang"), t.get("href"))
                for t in soup.select("link[hreflang]")
            ],
            microdata=bool(soup.select("[itemscope]")),
            schema=[],
            schema_errors=[],
            injection=bool(INJECTION.search(body.decode(errors="ignore"))),
        )
        fields["meta"] = {
            str(t.get("name") or t.get("property")).lower(): t.get("content", "")
            for t in soup.select("meta[name],meta[property]")
            if str(t.get("name") or t.get("property"))
            .lower()
            .startswith(("robots", "description", "viewport", "og:", "twitter:"))
        }
        for t in soup.select('script[type="application/ld+json"]'):
            try:
                fields["schema"].append(
                    json.loads(t.get_text(), parse_constant=lambda x: None)
                )
            except (ValueError, RecursionError) as err:
                fields["schema_errors"].append(str(err))
        scripts = bool(soup.select("script[src]"))
        for t in soup.find_all(string=lambda x: isinstance(x, Comment)):
            t.extract()
        for t in soup.select(
            "script,style,template,[hidden],[aria-hidden=true],[style]"
        ):
            if (
                not t.attrs
                or t.name in ("script", "style", "template")
                or t.has_attr("hidden")
                or t.get("aria-hidden") == "true"
                or re.search(
                    "display:none|visibility:hidden",
                    t.get("style", "").replace(" ", "").lower(),
                )
            ):
                t.decompose()

        def text(t):
            return t.get_text(" ", strip=True)

        for t in soup.select("a[href],button,input[type=submit]"):
            href = t.get("href", "")
            dest = join(base, href)
            if href and not dest and not href.startswith(("tel:", "mailto:", "#")):
                continue
            # Cloudflare decodes this contact in the browser. Keep the link
            # for contact evidence but exclude it from the internal page graph.
            protected_email = (
                dest is not None
                and dest.host == origin.host
                and dest.raw_path.split(b"?")[0] == b"/cdn-cgi/l/email-protection"
            )
            p.links.append(
                dict(
                    href=str(dest or href),
                    anchor=text(t) or t.get("value", ""),
                    rel=t.get("rel", []),
                    protected_email=protected_email,
                    internal=bool(
                        dest and not protected_email and domain(dest) == domain(origin)
                    ),
                )
            )
        main = extract(str(soup), include_comments=False) or ""
        p.js_rendering_suspected = scripts and len(text(soup.body or soup)) < 80
        fields.update(
            headings=[(t.name, text(t)) for t in soup.select("h1,h2,h3,h4,h5,h6")],
            images=[(t.get("src", ""), t.get("alt")) for t in soup.select("img")],
            structures=len(
                soup.select("main ul,main ol,table,cite,article ul,article ol")
            ),
            main=main,
            words=len(main.split()),
        )
        p.html = True
    except Exception as exc:
        p.extraction_warnings.append(type(exc).__name__)
