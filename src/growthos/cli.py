import argparse
from .connectors import auth, api
import sys
import logging
from .report.build import WHY
from pathlib import Path
from datetime import datetime
from uuid import uuid4
import httpx
from .config import Config, load
from .pipeline import audit, Unreachable, normalize
from .report.model import Report
from .report.render import render
from .ai.provider import check
from .rules import RULES
from .store import save


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="growthos")
    p.add_argument("--version", action="version", version="growthos 0.3.0")
    commands = p.add_subparsers(dest="cmd", required=True)
    for name, verb in [("config", "check"), ("mcp", "serve")]:
        commands.add_parser(name).add_argument("verb", choices=[verb])
    r = commands.add_parser("rules").add_subparsers(dest="verb", required=True)
    r.add_parser("list")
    r.add_parser("explain").add_argument("id", choices=RULES)
    commands.add_parser("dashboard").add_argument("--port", type=int, default=8765)
    a = commands.add_parser("audit")
    commands.add_parser("google-login").add_argument("client", type=Path)
    commands.add_parser("google-properties").add_argument(
        "source", choices=["gsc", "ga4"]
    )
    for name in ("gsc-property", "ga4-property", "start-date", "end-date"):
        a.add_argument("--" + name)
    a.add_argument("url")
    a.add_argument("--format", default="json,html,md")
    for flag in ("output-dir", "data-dir"):
        a.add_argument("--" + flag, type=Path)
    for flag in ("max-pages", "max-depth", "timeout"):
        a.add_argument("--" + flag, type=int)
    for flag in ("proxy", "provider", "model", "base-url", "api-key-env"):
        a.add_argument("--" + flag)
    for flag in ("respect-robots", "lighthouse"):
        a.add_argument("--" + flag, action=argparse.BooleanOptionalAction)
    for flag in ("i-own-this-site", "no-ai", "quiet", "verbose"):
        a.add_argument("--" + flag, action="store_true")
    return p


def options(args: argparse.Namespace) -> Config:
    data = load().model_dump()
    for section in ("ai", "crawl"):
        for key in data[section]:
            v = getattr(args, key, None)
            if v is not None:
                data[section][key] = v
    if args.data_dir:
        data["data_dir"] = args.data_dir
    if not data["crawl"]["respect_robots"] and not args.i_own_this_site:
        raise ValueError()
    if set(args.format.split(",")) - {"json", "html", "md"}:
        raise ValueError()
    normalize(args.url)
    return Config.model_validate(data)


def write(directory: Path, r: Report, formats: list[str]) -> list[str]:
    directory.mkdir(parents=True, exist_ok=True)
    if any((directory / ("report." + ext)).exists() for ext in ("json", "html", "md")):
        directory = directory / (
            datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
        )
        directory.mkdir()
    content = {"json": r.model_dump_json(indent=2)}
    if set(formats) - {"json"}:
        content["html"], content["md"] = render(r)
    paths = []
    for ext in dict.fromkeys(formats):
        path = directory / ("report." + ext)
        with path.open("x", encoding="utf-8") as out:
            out.write(content[ext])
        paths.append(str(path))
    return paths


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.disable(logging.CRITICAL)
    if args.cmd == "google-login":
        try:
            auth.login(args.client)
            return 0
        except Exception:
            print(
                "Google login failed. Check desktop client and local permissions.",
                file=sys.stderr,
            )
            return 2
    if args.cmd == "google-properties":
        result = api.fetch(args.source)
        print(result.model_dump_json())
        return int(bool(result.limitations))
    if args.cmd == "rules":
        for r in RULES.values():
            if args.verb == "list" or args.id == r["id"]:
                print(r["id"], r["category"], r["severity"], r["title"])
                if args.verb == "explain":
                    print("Check", r["selector"], "for", r["expected"])
                    print(WHY[r["category"]])
        return 0
    if args.cmd == "mcp":
        from .service import server

        server.run(transport="stdio")
        return 0
    try:
        if args.cmd == "dashboard":
            from .dashboard import serve

            if not 0 <= args.port <= 65535:
                raise ValueError()
            serve(args.port)
            return 0
        if args.cmd == "config":
            check(load().ai)
            print("Configuration valid")
            return 0
        config = options(args)
        queries = [
            api.Query(source=s, property=p, start=args.start_date, end=args.end_date)
            for s, p in [("gsc", args.gsc_property), ("ga4", args.ga4_property)]
            if p is not None
        ]
    except (ValueError, httpx.HTTPError, httpx.InvalidURL, OSError, KeyError):
        print(
            "Invalid URL, configuration or flags. Disabling robots requires --i-own-this-site. Check provider settings and use an HTTP(S) proxy origin without credentials.",
            file=sys.stderr,
        )
        return 2
    report = None
    try:
        if not args.quiet:
            print("Checking robots and public pages…", file=sys.stderr)
        report = audit(args.url, config, args.no_ai)
        api.enrich(report, queries, config.data_rules)
        if args.lighthouse:
            report.limitations.append(
                "Lighthouse unavailable. Browser requests cannot yet be pinned safely."
            )
            if not args.quiet:
                print(report.limitations[-1], file=sys.stderr)
        if args.verbose and not args.quiet:
            print(report.meta.crawl.model_dump_json(), file=sys.stderr)
        directory = args.output_dir or Path("growthos-reports") / (
            report.meta.start_url.host + datetime.now().strftime("-%Y%m%d-%H%M%S")
        )
        paths = write(directory, report, args.format.split(","))
        save(config.data_dir, report, paths)
        print(*paths, sep="\n")
        return 0
    except Unreachable as exc:
        print("Audit stopped:", exc, file=sys.stderr)
        return 3
    except Exception as exc:
        print("Audit error", type(exc).__name__, file=sys.stderr)
        if report:
            report.meta.mode.partial = True
            report.meta.mode.partial_reasons.append("output error")
            try:
                print(*write(directory, report, ["json"]))
            except OSError:
                pass
        return 4
