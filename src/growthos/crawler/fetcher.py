import ssl
import zlib
from concurrent.futures import Future
from threading import Thread, BoundedSemaphore
from dataclasses import dataclass
import time
import httpx
from collections import deque
from datetime import datetime, UTC
from email.utils import parsedate_to_datetime
from hashlib import sha256
from xml.etree import ElementTree as ET
from . import safety
from .page import Page, domain, join, parse
from .robots import Policy

ERRORS = (OSError, ValueError, httpx.HTTPError, httpx.InvalidURL, OverflowError)
MIN_DELAY = 0.5
HOST_FAILURE_LIMIT = 3
TEMPORARY = {
    408: "request timeout",
    429: "rate-limited",
    503: "temporarily unavailable",
    504: "gateway timeout",
}
BOTS = ("GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended")


def retry_delay(header: str, clock) -> float:
    """Never shorten a server delay to fit the remaining budget."""
    value = header.strip()
    if not value:
        return 0
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return max(0, when.timestamp() - getattr(clock, "time", time.time)())
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


def is_tls(error: Exception) -> bool:
    cause = error
    while cause:
        if isinstance(cause, ssl.SSLError) or any(
            marker in str(cause).upper()
            for marker in ("[SSL", "CERTIFICATE_VERIFY_FAILED", "TLS ALERT")
        ):
            return True
        cause = cause.__cause__
    return False


def network_hint(error: Exception, proxied: bool) -> str:
    if is_tls(error):
        return "TLS failure. Check certificate chain, hostname and system clock."
    if isinstance(error, (httpx.TimeoutException, TimeoutError)):
        return "page timeout"
    if isinstance(error, httpx.DecodingError):
        return "invalid compressed response"
    if isinstance(error, ConnectionResetError) or "reset" in str(error).lower():
        return "connection reset"
    if isinstance(error, httpx.ProxyError) and "407" in str(error):
        return "Proxy authentication required. Use a trusted pre-authenticated proxy."
    if isinstance(error, httpx.ProxyError) or (
        proxied
        and isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout, OSError))
    ):
        return "Proxy unreachable or refused connection. Check --proxy address, port and CONNECT policy."
    return "Network connection failed. Check connectivity and retry."


@dataclass
class FetchBudget:
    deadline: float
    retried: bool = False


class Crawl:
    def __init__(
        self,
        limit: int = 50,
        depth: int = 3,
        timeout: float = 120,
        respect: bool = True,
        user_agent: str = "GrowthOS/0.2 (+https://github.com/JefferyChenjy/growthos-public)",
        transport=None,
        clock=time,
        proxy: str | None = None,
    ):
        self.limit, self.depth, self.respect = limit, depth, respect
        self.agent = user_agent
        self.bot = user_agent.split("/")[0].split()[0]
        self.clock = clock
        self.start = clock.monotonic()
        self.end = self.start + timeout
        self.transport = transport
        self.proxy = proxy
        self.pages = {}
        self.resources = []
        self.policies = {}
        self.ready = {}
        self.backoff = {}
        self.slots = {}
        self.delay = {}
        self.issues = []
        self.maps = []
        self.entries = {}
        self.seen = set()
        self.limits = set()

    def _exchange(self, url: httpx.URL, deadline: float):
        req = safety.pin(url, proxied=bool(self.proxy))
        req.headers["User-Agent"] = self.agent
        req.headers["Accept-Encoding"] = "gzip, deflate"
        transport = self.transport
        if self.proxy and transport is None:
            transport = httpx.HTTPTransport(proxy=self.proxy, trust_env=False)
        with httpx.Client(transport=transport, trust_env=False) as client:
            begin = self.clock.monotonic()
            if begin >= deadline:
                raise TimeoutError("page timeout")
            self.ready[url.host] = begin + self.delay.get(url.host, MIN_DELAY)
            req.extensions["timeout"] = httpx.Timeout(deadline - begin).as_dict()
            r = client.send(req, stream=True)
            try:
                if self.proxy and r.status_code == 407:
                    raise httpx.ProxyError("407 Proxy authentication required")
                stream = r.extensions.get("network_stream")
                tls = stream.get_extra_info("ssl_object") if stream else None
                expiry = tls.getpeercert().get("notAfter", "") if tls else ""
                body = self.read_body(r, deadline)
                return r, body, expiry, begin
            finally:
                r.close()

    def read_body(self, response: httpx.Response, deadline: float) -> bytes:
        encoding = response.headers.get("content-encoding", "identity").strip().lower()
        if encoding not in ("identity", "gzip", "deflate"):
            raise ValueError("unsupported compressed response")
        if response.is_stream_consumed:
            # Buffered transports already decoded the response.
            return response.content[:5000001]
        body = bytearray()
        decoder = None
        for chunk in response.iter_raw():
            if self.clock.monotonic() >= deadline:
                raise TimeoutError("page timeout")
            remaining = 5000001 - len(body)
            if encoding == "identity":
                body.extend(chunk[:remaining])
            else:
                # Bound output during inflation, before allocating the decoded body.
                if decoder is None:
                    decoder = zlib.decompressobj(31 if encoding == "gzip" else 15)
                try:
                    body.extend(decoder.decompress(chunk, remaining))
                except zlib.error as exc:
                    raise ValueError("invalid compressed response") from exc
                if len(body) > max(65536, 200 * response.num_bytes_downloaded):
                    raise ValueError("compressed response ratio exceeded")
            if len(body) > 5000000:
                break
        if (
            decoder
            and len(body) <= 5000000
            and (not decoder.eof or decoder.unused_data)
        ):
            raise ValueError("invalid compressed response")
        return bytes(body)

    def _timed_exchange(self, url: httpx.URL, deadline: float):
        # HTTPX timeouts apply per operation. Bound DNS and trickling reads too.
        result = Future()
        # A timed-out synchronous transport may still be unwinding.
        slots = self.slots.setdefault(url.host, BoundedSemaphore(2))

        def worker():
            try:
                if not slots.acquire(timeout=max(0, deadline - self.clock.monotonic())):
                    raise TimeoutError("page timeout")
                try:
                    response = self._exchange(url, deadline)
                finally:
                    slots.release()
                result.set_result(response)
            except BaseException as exc:
                result.set_exception(exc)

        Thread(target=worker, daemon=True).start()
        try:
            response = result.result(timeout=max(0, deadline - self.clock.monotonic()))
        except TimeoutError as exc:
            raise TimeoutError("page timeout") from exc
        if self.clock.monotonic() >= deadline:
            raise TimeoutError("page timeout")
        return response

    def _defer(self, host: str, response: httpx.Response) -> None:
        failures = self.backoff.get(host, 0) + 1
        self.backoff[host] = failures
        self.delay[host] = max(1, self.delay.get(host, MIN_DELAY))
        pause = max(
            self.delay[host],
            2 ** (failures - 1),
            retry_delay(response.headers.get("retry-after", ""), self.clock),
        )
        self.ready[host] = (
            float("inf")
            if failures >= HOST_FAILURE_LIMIT
            else self.clock.monotonic() + pause
        )

    def request(self, url: httpx.URL, budget: FetchBudget) -> tuple[Page, bytes]:
        host = url.host
        deadline = budget.deadline
        while True:
            now = self.clock.monotonic()
            wait = max(0, self.ready.get(host, 0) - now)
            if now + wait >= deadline and self.backoff.get(host):
                raise PermissionError("deferred by HTTP 429/503 backoff")
            if now + wait >= deadline:
                if now + wait >= self.end:
                    self.limits.add("timeout")
                raise TimeoutError("page timeout")
            self.clock.sleep(wait)
            try:
                r, body, expiry, begin = self._timed_exchange(url, deadline)
            except (
                httpx.ConnectError,
                ConnectionResetError,
                ConnectionRefusedError,
            ) as exc:
                if budget.retried or is_tls(exc):
                    raise
                budget.retried = True
                continue
            # Space completed responses as well as request starts, including
            # redirects, resource discovery and retries on this host.
            self.ready[host] = self.clock.monotonic() + self.delay.get(host, MIN_DELAY)
            if r.status_code not in (429, 503):
                self.backoff.pop(host, None)
                break
            self._defer(host, r)
            if budget.retried or self.ready[host] >= deadline:
                break
            budget.retried = True
        data = bytes(body[:5000000])
        p = Page(
            url=str(url),
            final=str(url),
            status=r.status_code,
            fetched_at=datetime.now(UTC),
            size=len(data),
            expiry=expiry,
            headers={
                k: v
                for k, v in r.headers.items()
                if k in ("location", "content-type", "x-robots-tag", "last-modified")
            },
            depth=0,
            truncated=len(data) < len(body),
            response_ms=round((self.clock.monotonic() - begin) * 1000),
            content_hash="sha256:" + sha256(data).hexdigest(),
        )
        return p, data

    def policy(self, url: httpx.URL, budget: FetchBudget | None = None) -> Policy:
        origin = url.join("/robots.txt")
        if origin not in self.policies:
            p, data = self.fetch(origin, robots=True, budget=budget)
            if (
                p.status not in (200, 404)
                or p.truncated
                or "loop" in p.fields
                or (
                    p.status == 200
                    and data.lstrip().lower().startswith((b"<!doctype html", b"<html"))
                )
            ):
                raise PermissionError(
                    "robots unreachable or invalid. Check /robots.txt status and content. HTTP "
                    + str(p.status)
                )
            raw = data.decode("utf-8-sig", errors="replace") if p.status == 200 else ""
            policy = Policy(raw)
            self.policies[origin] = policy
            self.delay[url.host] = max(
                self.delay.get(url.host, MIN_DELAY), policy.delay(self.bot)
            )
            self.ready[url.host] = self.clock.monotonic() + self.delay[url.host]
            p.fields.update(
                kind="robots",
                access={b: policy.blocked(str(url), b) or "allowed" for b in BOTS},
                target=str(url),
                maps=policy.maps,
            )
            self.resources.append(p)
        return self.policies[origin]

    def fetch(
        self,
        url: httpx.URL,
        robots: bool = False,
        start: bool = False,
        budget: FetchBudget | None = None,
    ) -> tuple[Page, bytes]:
        if budget is None:
            now = self.clock.monotonic()
            if self.backoff.get(url.host, 0) >= HOST_FAILURE_LIMIT:
                raise PermissionError("host stopped after HTTP 429/503 backoff")
            if self.backoff.get(url.host) and self.ready[url.host] >= self.end:
                raise PermissionError("deferred by HTTP 429/503 backoff")
            if max(now, self.ready.get(url.host, 0)) >= self.end:
                self.limits.add("timeout")
                raise TimeoutError("audit budget")
            allowance = min(10, max(1, (self.end - self.start) / 4))
            budget = FetchBudget(min(self.end, now + allowance))
        original = url
        chain = []
        crossed = False
        for hop in range(6):
            if not robots:
                rule = self.policy(url, budget).blocked(str(url), self.bot)
                if rule and self.respect:
                    raise PermissionError(
                        "robots disallowed. Respect this rule and choose an allowed URL. "
                        + rule
                    )
            try:
                p, data = self.request(url, budget)
            except (PermissionError, TimeoutError) as exc:
                if self.clock.monotonic() >= self.end:
                    self.limits.add("timeout")
                if robots:
                    raise PermissionError(
                        "robots unreachable. Check /robots.txt and retry after backoff."
                    ) from exc
                raise
            except (httpx.HTTPError, OSError) as exc:
                hint = network_hint(exc, bool(self.proxy))
                if robots:
                    hint = "robots unreachable. Check /robots.txt. " + hint
                raise ConnectionError(hint) from exc
            p.url = str(original)
            p.chain = chain
            if p.status not in (301, 302, 303, 307, 308) or "location" not in p.headers:
                return p, data
            dest = join(url, p.headers["location"])
            if not dest:
                raise ValueError("invalid redirect")
            if robots and dest.netloc != url.netloc:
                raise PermissionError("off-host robots redirect")
            if domain(dest) != domain(url):
                if not start or crossed:
                    raise PermissionError("off-site redirect")
                crossed = True
            chain.append(dict(url=str(url), status=p.status, location=str(dest)))
            if any(h["url"] == str(dest) for h in chain) or hop == 5:
                p.fields["loop"] = True
                return p, data
            url = dest

    def discover(self, root: httpx.URL) -> None:
        todo = deque(["/llms.txt", *self.policy(root).maps, "/sitemap.xml"])
        checked = set()
        while todo:
            if len(checked) >= 12 or len(self.entries) >= 10000:
                self.limits.add("sitemap cap")
                break
            u = join(root, todo.popleft())
            if not u or u.host != root.host or u in checked:
                continue
            checked.add(u)
            try:
                p, data = self.fetch(u)
            except ERRORS as e:
                self.issues.append(f"{u} {e}")
                continue
            if p.status in TEMPORARY:
                self.issues.append(f"{u} HTTP {p.status} {TEMPORARY[p.status]}")
            self.resources.append(p)
            if u.path == "/llms.txt":
                p.fields.update(
                    kind="llms", excerpt=data[:100].decode(errors="replace")
                )
                continue
            p.fields.update(kind="map")
            if p.status != 200:
                continue
            try:
                xml = data.decode("utf-8-sig")
                if "<!" in xml.upper().replace("<!--", ""):
                    raise ValueError()
                node = ET.fromstring(xml)
                tag = node.tag.split("}")[-1]
                if tag not in ("urlset", "sitemapindex"):
                    raise ValueError()
            except (ET.ParseError, ValueError):
                p.fields["invalid"] = True
                continue
            self.maps.append(str(u))
            for loc in node.iterfind(".//{*}loc"):
                dest = join(root, loc.text or "")
                if dest and dest.host == root.host:
                    if tag == "sitemapindex":
                        todo.append(str(dest))
                    else:
                        self.entries[str(dest)] = str(u)
                if len(self.entries) >= 10000:
                    self.limits.add("sitemap cap")
                    break

    def run(self, start: str) -> "Crawl":
        queue = deque([(start, 0)])
        seeds = deque()
        while queue or seeds:
            u, d = queue.popleft() if queue else seeds.popleft()
            if u in self.seen:
                continue
            self.seen.add(u)
            if d > self.depth:
                self.limits.add("max_depth")
                continue
            if len(self.pages) >= self.limit:
                self.limits.add("max_pages")
                break
            try:
                p, data = self.fetch(httpx.URL(u), start=not self.pages)
                if not self.pages and (p.status >= 400 or p.fields.get("loop")):
                    if p.status in TEMPORARY:
                        raise PermissionError(
                            f"start HTTP {p.status} {TEMPORARY[p.status]}"
                        )
                    raise PermissionError(f"start status {p.status} or redirect loop")
            except ERRORS as e:
                if not self.pages:
                    raise
                self.issues.append(f"{u} {e}")
                continue
            if p.status >= 400:
                reason = TEMPORARY.get(p.status, "")
                self.issues.append(f"{u} HTTP {p.status} {reason}".rstrip())
            p.depth = d
            self.pages[u] = p
            if p.truncated:
                self.issues.append("Truncated " + u)
            if p.status == 200 and p.headers.get("content-type", "").split(";")[
                0
            ].strip().lower() in ("text/html", "application/xhtml+xml"):
                parse(p, data)
                if p.extraction_warnings:
                    self.issues.append("Extraction incomplete " + u)
                queue.extend((a["href"], d + 1) for a in p.links if a["internal"])
            if len(self.pages) == 1:
                self.discover(httpx.URL(p.final))
                seeds.extend((url, 1) for url in self.entries)
        self.discovered = len(self.seen.union(x for x, _ in queue).union(self.entries))
        self.duration = self.clock.monotonic() - self.start
        return self
