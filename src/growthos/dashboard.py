"""Local dashboard. All navigation stays on the numeric loopback origin."""

import re
import secrets
from threading import Lock
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

import httpx

from . import store
from .config import Config, Options, load
from .data_rules import DATA_RULES
from .pipeline import Unreachable, audit, normalize
from .report.build import WHY
from .report.render import STYLE, render_body
from .rules import RULES

HOST = "127.0.0.1"
EN = dict(
    home="Audits",
    rules="Rules",
    run="Run audit",
    url="Public website",
    pages="Max pages",
    ai="Use configured AI provider (shares site data and may incur fees)",
    past="Past audits",
    empty="No audits yet.",
    complete="Complete",
    partial="Partial",
    columns=("Site", "Date", "Pages", "Findings", "Status"),
    check="Check",
    expected="Expected",
    download="Download",
    note="GEO readiness does not measure citations or visibility. DATA rules require Google measurements.",
    invalid="Enter a public HTTP(S) address and a page limit from 1 to 500.",
    forbidden="Request rejected. Reload the dashboard and try again.",
    missing="Page or report unavailable.",
    busy="An audit is already running. Wait for it to finish before trying again.",
    blocked="Site blocked or unreachable.",
    error="Could not complete the request. Check local settings and storage.",
)
CSS = (
    STYLE
    + """
nav,form{display:flex;align-items:center;gap:1rem;flex-wrap:wrap}
nav{padding:1rem 0;border-bottom:1px solid #cededc}nav strong{margin-right:auto}
form{background:#eef6f5;padding:1.4rem;border-radius:12px}
form label:first-of-type{flex:1 1 18rem}input,button{font:inherit;padding:.55rem;border-radius:6px;border:1px solid #789}
input:not([type]) ,input[type=number]{display:block;box-sizing:border-box;width:100%}
button{background:#07584c;color:white;cursor:pointer;margin-left:auto}
a{color:#07584c}table{width:100%;border-collapse:collapse}td,th,details{padding:.65rem;text-align:left;border-bottom:1px solid #cededc}
div{overflow:auto}td:first-child{min-width:10rem}tr:hover,details[open]{background:#eef6f5}
"""
)


def home(config: Config, token: str) -> str:
    rows = []
    for key, meta, count in store.history(config.data_dir):
        status = EN["partial" if meta.mode.partial else "complete"]
        rows.append(
            f'<tr><td><a href="/reports/{escape(key)}">{escape(str(meta.start_url))}</a></td>'
            f"<td>{meta.generated_at:%Y-%m-%d %H:%M}</td>"
            f"<td>{meta.crawl.pages_crawled}</td><td>{count}</td><td>{status}</td></tr>"
        )
    headings = "".join(f"<th>{label}</th>" for label in EN["columns"])
    history = (
        f"<div><table><thead><tr>{headings}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
        if rows
        else EN["empty"]
    )
    return f"""
    <h1>{EN["run"]}</h1><form method="post" action="/audit">
    <input type="hidden" name="csrf" value="{escape(token)}">
    <label>{EN["url"]}<input name="url" required placeholder="https://example.com"></label>
    <label>{EN["pages"]}<input name="max_pages" type="number" required min="1" max="500" value="{config.crawl.max_pages}"></label>
    <label><input type="checkbox" name="ai"> {EN["ai"]}</label>
    <button>{EN["run"]}</button></form><h2>{EN["past"]}</h2>{history}"""


def rules() -> str:
    items = [f"<h1>{EN['rules']}</h1><p>{EN['note']}</p>"]
    for rule in (RULES | DATA_RULES).values():
        items.append(
            f"<details><summary>{escape(rule['id'])} · {escape(rule['title'])}</summary>"
            f"<p>{escape(rule['category'])} · {escape(rule['severity'])}</p>"
            f"<p>{EN['check']} · {escape(rule['selector'])}<br>"
            f"{EN['expected']} · {escape(rule['expected'])}</p>"
            f"<p>{escape(WHY[rule['category']])}</p></details>"
        )
    return "".join(items)


class Dashboard(ThreadingHTTPServer):
    def __init__(self, port: int, config: Config):
        self.config = config
        self.audit_lock = Lock()
        self.token = secrets.token_urlsafe(32)
        super().__init__((HOST, port), Handler)
        self.authority = (
            f"{HOST}:{self.server_port}" if self.server_port != 80 else HOST
        )


class Handler(BaseHTTPRequestHandler):
    server: Dashboard

    def log_message(self, *args) -> None:
        pass  # Never log URLs or form data.

    def handle_one_request(self) -> None:
        self.connection.settimeout(15)
        try:
            super().handle_one_request()
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def respond(self, body: str, status: int = 200, ext: str = "") -> None:
        if not ext:
            body = f"""<!doctype html><html lang="en"><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <title>GrowthOS · {EN["home"]}</title><style>{CSS}</style>
            <body><nav><strong>GrowthOS</strong><a href="/">{EN["home"]}</a>
            <a href="/rules">{EN["rules"]}</a></nav><main>{body}</main></body></html>"""
        data = body.encode()
        self.send_response(status)
        mime = {"json": "application/json", "md": "text/markdown", "": "text/html"}[ext]
        if ext:
            self.send_header(
                "Content-Disposition", f'attachment; filename="report.{ext}"'
            )
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.headers.get("Host") != self.server.authority:
            return self.respond(EN["forbidden"], 403)
        try:
            self.get_page()
        except Exception:
            self.respond(EN["error"], 500)

    def get_page(self) -> None:
        config = self.server.config
        if self.path == "/":
            return self.respond(home(config, self.server.token))
        if self.path == "/rules":
            return self.respond(rules())
        match = re.fullmatch(r"/reports/([0-9a-f]{32})(?:\.(json|md))?", self.path)
        if not match:
            return self.respond(EN["missing"], 404)
        key, ext = match.groups()
        try:
            report = store.read_report(config.data_dir, key)
        except ValueError:
            return self.respond(EN["missing"], 404)
        if ext == "json":
            return self.respond(report.model_dump_json(indent=2), ext=ext)
        body, markdown = render_body(report)
        if ext == "md":
            return self.respond(markdown, ext=ext)
        self.respond(
            f'{EN["download"]} · <a href="{key}.json">JSON</a> · <a href="{key}.md">Markdown</a>'
            + body
        )

    def do_POST(self) -> None:
        if (
            self.headers.get("Host") != self.server.authority
            or self.headers.get("Origin", "http://" + self.server.authority)
            != "http://" + self.server.authority
        ):
            return self.respond(EN["forbidden"], 403)
        if self.path != "/audit":
            return self.respond(EN["missing"], 404)
        config = self.server.config.model_copy(deep=True)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 <= length <= 16384
                or self.headers.get_content_type()
                != "application/x-www-form-urlencoded"
            ):
                raise ValueError()
            pairs = parse_qsl(
                self.rfile.read(length).decode(),
                keep_blank_values=True,
                strict_parsing=True,
                max_num_fields=4,
                errors="strict",
            )
            form = dict(pairs)
            if not secrets.compare_digest(
                form.get("csrf", "").encode(), self.server.token.encode()
            ):
                return self.respond(EN["forbidden"], 403)
            if (
                len(form) != len(pairs)
                or form.keys() - {"url", "max_pages", "csrf", "ai"}
                or form.get("ai", "on") != "on"
            ):
                raise ValueError()
            if not form["max_pages"].isdecimal():
                raise ValueError()
            url = normalize(form["url"].strip())
            config.crawl = Options.model_validate(
                {
                    **config.crawl.model_dump(),
                    "max_pages": form["max_pages"],
                    "respect_robots": True,
                }
            )
        except (ValueError, KeyError, httpx.InvalidURL):
            return self.respond(EN["invalid"], 400)
        if not self.server.audit_lock.acquire(blocking=False):
            return self.respond(EN["busy"], 409)
        try:
            report = audit(url, config, disabled="ai" not in form)
            key = store.save(config.data_dir, report)
        except Unreachable:
            return self.respond(EN["blocked"], 422)
        except Exception:
            return self.respond(EN["error"], 500)
        finally:
            self.server.audit_lock.release()
        self.send_response(303)
        self.send_header("Location", "/reports/" + key)
        self.end_headers()


def serve(port: int) -> None:
    with Dashboard(port, load()) as server:
        print(f"http://{server.authority}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
