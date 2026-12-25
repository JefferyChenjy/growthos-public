import httpx
from .config import Config
from .crawler.fetcher import Crawl, ERRORS
from .report.build import build, Report
from .ai.provider import analyze


class Unreachable(Exception):
    pass


def normalize(url: str) -> str:
    if "://" not in url:
        url = "https://" + url
    u = httpx.URL(url)
    if (
        u.scheme not in ("http", "https")
        or not u.host
        or u.userinfo
        or u.port is not None
        or " " in u.host
        or "%" in u.host
    ):
        raise ValueError("invalid start URL")
    return str(u.copy_with(fragment=None, raw_path=u.raw_path))


def audit(url: str, config: Config, disabled: bool = True) -> Report:
    opts = config.crawl
    crawler = Crawl(
        opts.max_pages,
        opts.max_depth,
        opts.timeout,
        opts.respect_robots,
        opts.user_agent,
        proxy=opts.proxy,
    )
    start = normalize(url)
    try:
        crawler.run(start)
    except ERRORS as exc:
        raise Unreachable(str(exc)) from exc
    if not crawler.pages:
        raise Unreachable("no start response")
    report = build(crawler, config.business, disabled)
    return analyze(report, config.ai, crawler.end)
