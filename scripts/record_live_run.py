"""Manual direct-network audit. Persist only allowlisted validation fields."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from growthos.config import Config
from growthos.pipeline import Unreachable, audit, normalize
import httpx

DESTINATION = Path(__file__).resolve().parents[1] / "docs" / "validation"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument(
        "--network", required=True, choices=["consumer", "corporate", "other"]
    )
    args = parser.parse_args(argv)
    now = datetime.now(UTC)
    pages = findings = partial = None
    try:
        target = normalize(args.url)
    except (ValueError, httpx.InvalidURL):
        code = 2
    else:
        try:
            report = audit(target, Config(), disabled=True)
            pages = report.meta.crawl.pages_crawled
            findings = len(report.findings)
            partial = report.meta.mode.partial
            code = 0
        except Unreachable:
            code = 3
        except Exception:
            code = 4

    record = dict(
        timestamp=now.isoformat(),
        network_type=args.network,
        pages=pages,
        findings_count=findings,
        partial=partial,
        exit_code=code,
    )
    path = DESTINATION / now.strftime("live-%Y%m%dT%H%M%S%fZ.json")
    with path.open("x") as stream:
        print(json.dumps(record, indent=2), file=stream)
    print(path.name)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
