"""Local dashboard. All navigation stays on the numeric loopback origin."""

import os
import re
import secrets
import sys
from threading import Lock, Thread
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

import httpx

from . import store, wizard, guide
from .interview import Session, sessions
from .ai.provider import select_followup
from .connectors import api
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
    host_mismatch="Host mismatch. Open the exact dashboard address printed in the terminal.",
    origin_mismatch="Origin mismatch. Open the printed HTTP dashboard address in a new tab and check the port.",
    csrf_missing="Missing form token. Reopen the dashboard form and submit it again.",
    csrf_invalid="Invalid or expired form token. Open the dashboard in a new tab instead of using Back, then submit a fresh form.",
    service_account="Google setup is unavailable while service account mode is active. Unset GROWTHOS_GOOGLE_SERVICE_ACCOUNT and restart.",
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
    google_note = (
        '<p>Choose default properties in <a href="/google">Connect Google</a> to include Google data. Review saved defaults after entering a site.</p>'
        if wizard.connected()
        else ""
    )
    return f"""
    {google_note}<h1>{EN["run"]}</h1><form method="post" action="/audit">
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
        self.session_lock = Lock()
        self.running = ""
        self.google_lock = Lock()
        self.token = secrets.token_urlsafe(32)
        super().__init__((HOST, port), Handler)
        self.authority = (
            f"{HOST}:{self.server_port}" if self.server_port != 80 else HOST
        )
        self.flow = wizard.Flow(self.authority)


def run_round(
    server: Dashboard, config: Config, s: Session, google: str, ai: bool
) -> None:
    """Publish each completed round atomically. No provider exceptions reach the browser."""
    n = s.pending
    try:
        if n == 1:
            config.crawl.respect_robots = True
            config.business = {}
            report = audit(s.answer(0), config, disabled=True)
            s.base = s.report = store.save(config.data_dir, report)
        elif n == 2 and google:
            with server.google_lock:
                saved = wizard.settings()
                if (
                    not saved
                    or google != saved.revision
                    or not saved.defaults.matches(s.answer(0))
                ):
                    raise ValueError()
                report = store.read_report(config.data_dir, s.base)
                api.enrich(report, saved.defaults.queries(), config.data_rules)
                s.report = store.save(config.data_dir, report)
        elif n == 4 and ai:
            report = store.read_report(config.data_dir, s.report)
            rules = {f.finding_id: f.rule_id for f in report.findings}
            candidates = {
                a.evidence_ids[0]: rules[a.finding_ids[0]] for a in s.rank(report)
            }
            try:
                s.followup = select_followup(config.ai, candidates)
            except Exception:
                # Provider failure must never prevent the deterministic plan.
                s.followup = ""
            if not s.followup:
                s.error = "No supported AI follow-up. Your rules-only plan is ready.|没有可验证的 AI 追问，规则行动计划已生成。"
        s.completed = n
    except Exception:
        s.error = (
            "Could not check this site. Check the public URL and retry.|无法检查网站，请核对公开网址后重试。"
            if n == 1
            else "Could not finish. Check settings or retry without optional data.|未能完成，请检查设置或取消可选数据后重试。"
        )
    finally:
        s.pending = 0
        with server.session_lock:
            try:
                s.save(config.data_dir)
            finally:
                server.running = ""
                server.audit_lock.release()


class Handler(BaseHTTPRequestHandler):
    server: Dashboard

    def log_message(self, *args) -> None:
        pass  # Never log URLs or form data.

    def reject(self, reason: str) -> None:
        # Only fixed message keys, never request paths, headers or form values.
        message = EN[reason]
        print("Dashboard request rejected:", reason, file=sys.stderr, flush=True)
        self.respond(message, 403)

    def handle_one_request(self) -> None:
        self.connection.settimeout(15)
        try:
            super().handle_one_request()
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def respond(self, body: str, status: int = 200, ext: str = "") -> None:
        if not ext:
            refresh = (
                '<meta http-equiv="refresh" content="2">'
                if getattr(self, "refresh", False)
                else ""
            )
            body = f"""<!doctype html><html lang="{getattr(self, "language", "en")}"><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            {refresh}<title>GrowthOS · {EN["home"]}</title><style>{CSS}{guide.CSS}</style>
            <body><nav><strong>GrowthOS</strong><a href="/">Guide · 引导</a><a href="/advanced">Advanced · 高级</a>
            <a href="/google">Connect Google</a><a href="/rules">{EN["rules"]}</a></nav><main>{body}</main></body></html>"""
        data = body.encode()
        self.send_response(status)
        mime = {"json": "application/json", "md": "text/markdown", "": "text/html"}[ext]
        if ext:
            self.send_header(
                "Content-Disposition", f'attachment; filename="report.{ext}"'
            )
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Referrer-Policy", "no-referrer")
        consent = (
            " https://accounts.google.com" if self.path.startswith("/google") else ""
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'{consent}; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.headers.get_all("Host") != [self.server.authority]:
            return self.reject("host_mismatch")
        try:
            self.get_page()
        except Exception:
            self.respond(EN["error"], 500)

    def guide_get(self, match: re.Match) -> None:
        key, lang, edit, ext = match.groups()
        self.language = lang
        directory = self.server.config.data_dir
        s = Session(lang=lang)
        if key:
            with self.server.session_lock:
                found = sessions(directory, key)
                if not found:
                    return self.respond(EN["missing"], 404)
                s = found[0]
                s.lang = lang
                if s.pending and s.key != self.server.running:
                    s.pending = 0
                    s.error = "Review interrupted. Submit this round again.|分析中断，请再次提交本轮。"
        if ext:
            if not key:
                return self.respond(EN["missing"], 404)
            r = store.read_report(directory, s.report) if s.report else None
            return self.respond(guide.export(s, r, ext), ext=ext)
        if edit and int(edit) > s.completed + 1:
            return self.respond(EN["missing"], 404)
        self.refresh = bool(s.pending)
        self.respond(guide.page(directory, self.server.token, s, int(edit or 0)))

    def guide_post(self, match: re.Match, form: dict, config: Config) -> None:
        key, lang, step = match.groups()
        n = int(step)
        if not self.server.audit_lock.acquire(blocking=False):
            return self.respond(EN["busy"], 409)
        started = False
        try:
            with self.server.session_lock:
                found = sessions(config.data_dir, key) if key else [Session()]
                if not found:
                    return self.respond(EN["missing"], 404)
                s = found[0]
                s.submit(n, dict(form, lang=lang))
                s.save(config.data_dir)
                self.server.running = s.key
                worker = Thread(
                    target=run_round,
                    args=(
                        self.server,
                        config,
                        s,
                        form.get("google", ""),
                        form.get("ai") == "on",
                    ),
                    daemon=True,
                )
                worker.start()
                started = True
            self.send_response(303)
            self.send_header("Location", f"/guide/{s.key}/{lang}")
            self.end_headers()
        except (ValueError, KeyError, httpx.InvalidURL):
            self.respond(
                "Check the public URL or reopen the latest saved round. 请检查公开网址或重新打开已保存的轮次。",
                400,
            )
        except Exception:
            self.respond(EN["error"], 500)
        finally:
            if not started:
                self.server.running = ""
                self.server.audit_lock.release()

    def get_page(self) -> None:
        config = self.server.config
        if self.path == "/":
            return self.respond(
                guide.page(config.data_dir, self.server.token, Session())
                + "<details><summary>Advanced · Past audits</summary>"
                + home(config, self.server.token)
                + "</details>"
            )
        if self.path in ("/guide/en/sample", "/guide/zh/sample"):
            self.language = self.path.split("/")[2]
            sample = Session(
                lang=self.language,
                answers={
                    "0": "https://example.com/",
                    "1": "1",
                },
            )
            return self.respond(guide.page(config.data_dir, self.server.token, sample))
        if self.path == "/advanced":
            return self.respond(home(config, self.server.token))
        guided = re.fullmatch(
            r"/guide(?:/([0-9a-f]{32}))?/(en|zh)(?:/([1-4])|\.(json|md))?", self.path
        )
        if guided:
            return self.guide_get(guided)
        if self.path == "/google":
            return self.respond(wizard.page(self.server.token))
        if self.path.startswith("/google/callback?"):
            return self.google("callback", {})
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

    def google(self, action: str, form: dict) -> None:
        if os.getenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT"):
            return self.reject("service_account")
        flow = self.server.flow
        try:
            with self.server.google_lock:
                if action == "start":
                    location = flow.start()
                    self.send_response(303)
                    self.send_header("Location", location)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.end_headers()
                    return
                if action == "callback":
                    flow.callback(self.path.partition("?")[2])
                    self.send_response(303)
                    self.send_header("Location", "/google")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.end_headers()
                    return
                else:
                    notice = flow.update(action, form)
            self.respond(wizard.page(self.server.token, notice))
        except Exception:
            self.respond(
                '<p>Google setup failed or was cancelled. Check your settings and <a href="/google">try again</a>.</p>',
                400,
            )

    def do_POST(self) -> None:
        if self.headers.get_all("Host") != [self.server.authority]:
            return self.reject("host_mismatch")
        # A browser may suppress Origin or send the literal "null". Every
        # accepted form still needs the server's current CSRF token below.
        origins = self.headers.get_all("Origin", [])
        expected = "http://" + self.server.authority
        if origins and origins not in (["null"], [expected], [expected + "/"]):
            return self.reject("origin_mismatch")
        google = re.fullmatch(r"/google/(client|start|defaults|disconnect)", self.path)
        guided = re.fullmatch(r"/guide(?:/([0-9a-f]{32}))?/(en|zh)/([1-4])", self.path)
        if not google and not guided and self.path != "/audit":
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
                max_num_fields=9 if guided else 6,
                errors="strict",
            )
            form = dict(pairs)
            if not form.get("csrf"):
                return self.reject("csrf_missing")
            if not secrets.compare_digest(
                form["csrf"].encode(), self.server.token.encode()
            ):
                return self.reject("csrf_invalid")
            if len(form) != len(pairs):
                raise ValueError()
            if guided:
                return self.guide_post(guided, form, config)
            if google:
                return self.google(google[1], form)
            if (
                form.keys() - {"url", "max_pages", "csrf", "ai", "reviewed", "google"}
                or form.get("google", "on") != "on"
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
        queries = []
        saved = wizard.settings()
        if saved and saved.defaults.queries():
            if form.get("reviewed") != saved.revision:
                return self.respond(
                    wizard.confirm(form, url, saved.defaults, saved.revision)
                )
            if "google" in form:
                queries = saved.defaults.queries()
        elif "google" in form:
            return self.respond(
                'Google data unavailable. <a href="/google">Reconnect</a> or run a crawl-only audit.',
                409,
            )
        if not self.server.audit_lock.acquire(blocking=False):
            return self.respond(EN["busy"], 409)
        try:
            report = audit(url, config, disabled="ai" not in form)
            if queries:
                with self.server.google_lock:
                    current = wizard.settings()
                    if current and current.revision == form["reviewed"]:
                        api.enrich(report, queries, config.data_rules)
                    else:
                        report.limitations.append(
                            "Google settings changed. Data skipped."
                        )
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
