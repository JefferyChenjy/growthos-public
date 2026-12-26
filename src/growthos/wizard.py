"""Script-free Google setup for the local dashboard."""

import os
import secrets
import time
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pydantic import BaseModel

from .connectors import api, auth
from .pipeline import normalize


class Defaults(BaseModel):
    gsc: str = ""
    ga4: str = ""
    website: str = ""

    def matches(self, url: str) -> bool:
        host = urlsplit(url).hostname
        domain = self.gsc.removeprefix("sc-domain:").lower()
        if self.gsc.startswith("sc-domain:"):
            search = host == domain or host.endswith("." + domain)
        else:
            search = bool(self.gsc and url.startswith(self.gsc))
        analytics = bool(self.website and host == self.website)
        return (not self.gsc or search) and (not self.ga4 or analytics)

    def queries(self) -> list[api.Query]:
        return [
            api.Query(source=name, property=value)
            for name, value in (("gsc", self.gsc), ("ga4", self.ga4))
            if value
        ]


class Settings(BaseModel):
    defaults: Defaults = Defaults()
    revision: str = ""
    expiry: str = "unknown"


def settings() -> Settings | None:
    """Read only validated non-secret fields for display and audit selection."""
    if not connected():
        return None
    try:
        record = auth.read_private(auth.cache())
        for key in ("client_id", "client_secret", "refresh_token"):
            if not isinstance(record[key], str) or not record[key].strip():
                return None
        result = Settings(
            defaults=record.get("defaults", {}), revision=record.get("revision", "")
        )
        if result.defaults.queries() and not result.revision:
            return None
        if "expires" in record:
            result.expiry = datetime.fromtimestamp(
                record["expires"], timezone.utc
            ).isoformat()
        return result
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None


def connected() -> bool:
    return not os.getenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT") and auth.cache().is_file()


def client_path() -> Path:
    return auth.cache().with_name("client.json")


def client() -> dict:
    record = auth.read_private(
        client_path() if client_path().exists() else auth.cache()
    )
    return {key: record[key] for key in ("client_id", "client_secret")}


def post(action: str, token: str, label: str, fields: str = "") -> str:
    return f'''<form method="post" action="/google/{action}" autocomplete="off">
    <input type="hidden" name="csrf" value="{token}">{fields}<button>{label}</button></form>'''


def page(token: str, notice: str = "") -> str:
    if os.getenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT"):
        return "<h1>Connect Google</h1>Service accounts are CLI only. Unset GROWTHOS_GOOGLE_SERVICE_ACCOUNT and restart."
    saved = settings()
    status = "Not connected"
    if saved:
        status = f"Connected Google account · Email unavailable with these permissions · Refresh token expiry: {saved.expiry}"
    elif connected():
        status = "Cannot read the saved Google connection. Reconnect with your desktop client or disconnect to remove the local token. Crawl-only audits still work."
    body = f"""<h1>Connect Google</h1><p>{notice}</p><strong>{status}</strong>
    <h2>1. Review access</h2>
    <p>Read Search Console (webmasters.readonly) and GA4 (analytics.readonly).
    GrowthOS cannot change your Google data. Credentials and reports stay local.
    Google receives report requests and page URLs for inspection.</p>
    <h2>2. Set up a desktop client</h2>"""
    configured = saved is not None or client_path().exists()
    body += (
        "<details"
        + ("" if configured else " open")
        + """><summary>Create or replace credentials</summary>
    <ol><li>Open <a href="https://console.cloud.google.com/" target="_blank" rel="noreferrer">Google Cloud Console</a>.
    Select or create a project.</li>
    <li>In APIs &amp; Services → Library enable Google Search Console API, Google Analytics Admin API and Google Analytics Data API.</li>
    <li>In Google Auth Platform → Branding enter app name and support email.
    Under Audience choose External for personal testing and add your email as a test user.
    Under Data Access add only the two read-only scopes above.</li>
    <li>Under Clients select an existing Desktop app or Create client → Desktop app → enter a name → Create.
    Copy the ID and secret below. Saving replaces the client and disconnects any current account.</li></ol>"""
    )
    body += (
        post(
            "client",
            token,
            "Save locally",
            """<label>Client ID <input required name="client_id"></label>
    <label>Client secret <input required type="password" name="client_secret"></label>""",
        )
        + "</details>"
    )
    if configured:
        body += "<h2>3. Choose your Google account</h2><p>Approve both permissions within three minutes. Reconnecting resets defaults.</p>"
        body += post(
            "start", token, "Reconnect" if connected() else "Continue to Google"
        )
    if connected():
        body += post("disconnect", token, "Disconnect")
        if not saved:
            return body
        defaults = saved.defaults
        body += "<h2>4. Choose default properties</h2>"
        fields = ""
        for name in ("gsc", "ga4"):
            result = api.fetch(name)
            if result.limitations:
                return (
                    body
                    + f'<p>Could not load {name.upper()}. Saved defaults are unchanged. Check permissions and <a href="/google">retry</a>.</p>'
                )
            options = '<option value="">Skip</option>'
            for prop in result.properties:
                selected = " selected" if prop == getattr(defaults, name) else ""
                options += f"<option{selected}>{escape(prop)}</option>"
            fields += f'<label>{name.upper()} <select name="{name}">{options}</select></label>'
        fields += f'<label>Website for GA4 (optional, for host matching) <input name="website" value="{escape(defaults.website)}"></label>'
        body += post("defaults", token, "Save defaults", fields)
    return body


class Flow:
    pending = None

    def __init__(self, authority: str):
        self.redirect = "http://" + authority + "/google/callback"

    def start(self) -> str:
        url, state, verifier = auth.begin(client(), self.redirect)
        self.pending = state, verifier, time.monotonic() + 180
        return url

    def callback(self, query: str) -> None:
        params = parse_qs(query, keep_blank_values=True)
        if not self.pending or params.get("state") != [self.pending[0]]:
            raise ValueError()
        _, verifier, deadline = self.pending
        self.pending = None
        if (
            time.monotonic() >= deadline
            or "error" in params
            or len(params.get("code", [])) != 1
            or not params["code"][0]
        ):
            raise ValueError()
        auth.finish(client(), params["code"][0], self.redirect, verifier)

    def update(self, action: str, form: dict) -> str:
        if action == "client":
            values = {key: form[key].strip() for key in ("client_id", "client_secret")}
            if not all(values.values()):
                raise ValueError()
            auth.save_private(client_path(), values)
            self.pending = None
            auth.cache().unlink(missing_ok=True)
            return "Client saved."
        if action == "disconnect":
            self.pending = None
            if not client_path().exists() and connected():
                # Retain a CLI client when possible, but never require it to disconnect.
                saved = settings()
                if saved:
                    try:
                        auth.save_private(client_path(), client())
                    except (OSError, ValueError, KeyError, TypeError):
                        pass
            auth.cache().unlink(missing_ok=True)
            return "Disconnected locally."
        if action == "defaults" and settings():
            defaults = Defaults.model_validate(form)
            if defaults.website:
                defaults.website = urlsplit(normalize(defaults.website)).hostname
            record = auth.read_private(auth.cache())
            # Recheck both lists even for Skip, including submissions from stale tabs.
            choices = {name: api.fetch(name) for name in ("gsc", "ga4")}
            if any(result.limitations for result in choices.values()):
                raise ValueError()
            for query in defaults.queries():
                if query.property not in choices[query.source].properties:
                    raise ValueError()
            record["defaults"] = defaults.model_dump()
            record["revision"] = secrets.token_hex(16)
            auth.save_private(auth.cache(), record)
            return "Defaults saved."
        raise ValueError()


def confirm(form: dict, url: str, defaults: Defaults, revision: str) -> str:
    match = defaults.matches(url)
    reason = (
        "All selected properties match."
        if match
        else "Off because one or more properties have no matching site. Check before including them."
    )
    fields = "".join(
        f'<input type="hidden" name="{key}" value="{escape(form[key])}">'
        for key in ("csrf", "url", "max_pages", "ai")
        if key in form
    )
    names = ", ".join(escape(q.property) for q in defaults.queries())
    return f"""<h1>Audit {escape(url)}</h1><p>{names}</p><p>{reason}</p>
    <form method="post" action="/audit">{fields}<input type="hidden" name="reviewed" value="{escape(revision)}">
    <label><input type="checkbox" name="google" {"checked" if match else ""}> Include Google data</label>
    <button>Run audit</button></form>"""
