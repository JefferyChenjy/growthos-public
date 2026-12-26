"""Local authorization. Never accept credential paths from MCP or a project file."""

import base64
import hashlib
import json
import os
import secrets
import stat
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlencode, parse_qs, urlsplit

import httpx
import jwt

SCOPES = " ".join(
    "https://www.googleapis.com/auth/" + s + ".readonly"
    for s in ("webmasters", "analytics")
)
TOKEN = "https://oauth2.googleapis.com/token"


def cache() -> Path:
    return (
        Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "growthos/google/token.json"
    )


def exchange(http: httpx.Client, **fields: str) -> dict:
    data = http.post(TOKEN, data=fields).raise_for_status().json()
    if not set(data.get("scope", SCOPES).split()) <= set(SCOPES.split()):
        raise ValueError("Unexpected Google permissions")
    return data


def begin(client: dict, redirect: str) -> tuple[str, str, str]:
    state = secrets.token_urlsafe()
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    query = urlencode(
        dict(
            client_id=client["client_id"],
            redirect_uri=redirect,
            scope=SCOPES,
            response_type="code",
            access_type="offline",
            prompt="consent",
            state=state,
            code_challenge=challenge,
            code_challenge_method="S256",
        )
    )
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query, state, verifier


def authorize(client: dict) -> tuple[str, str, str]:
    code = None

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal code
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            if url.path != "/" or params.get("state") != [state]:
                self.send_error(400)
                return
            code = params.get("code", [""])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Return to GrowthOS in your terminal.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}/"
        url, state, verifier = begin(client, redirect)
        print("Open " + url, flush=True)
        deadline = time.monotonic() + 180
        server.timeout = 1
        while code is None and time.monotonic() < deadline:
            server.handle_request()
    if not code:
        raise ValueError("Authorization cancelled")
    return code, redirect, verifier


def login(path: Path) -> None:
    installed = json.loads(path.read_text())["installed"]
    client = {k: installed[k] for k in ("client_id", "client_secret")}
    finish(client, *authorize(client))


def finish(client: dict, code: str, redirect: str, verifier: str) -> None:
    with httpx.Client(trust_env=False) as http:
        data = exchange(
            http,
            **client,
            code=code,
            redirect_uri=redirect,
            code_verifier=verifier,
            grant_type="authorization_code",
        )
    record = dict(**client, refresh_token=data["refresh_token"])
    if "refresh_token_expires_in" in data:
        record["expires"] = int(time.time()) + int(data["refresh_token_expires_in"])
    save_private(cache(), record)


def save_private(target: Path, record: dict) -> None:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.parent.is_symlink() or target.parent.stat().st_mode & 0o077:
        raise PermissionError()
    with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as f:
        json.dump(record, f)
    os.replace(f.name, target)


def read_private(path: Path) -> dict:
    with open(path, opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW)) as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise PermissionError()
        return json.load(f)


def access(http: httpx.Client) -> str:
    service = os.getenv("GROWTHOS_GOOGLE_SERVICE_ACCOUNT")
    path = Path(service) if service else cache()
    credentials = read_private(path)
    if service:
        now = int(time.time())
        assertion = jwt.encode(
            dict(
                iss=credentials["client_email"],
                aud=TOKEN,
                scope=SCOPES,
                iat=now,
                exp=now + 3600,
            ),
            credentials["private_key"],
            algorithm="RS256",
        )
        fields = dict(
            grant_type="urn:ietf:params:oauth:grant-type:jwt-bearer",
            assertion=assertion,
        )
    else:
        fields = dict(
            grant_type="refresh_token",
            **{
                k: credentials[k]
                for k in ("client_id", "client_secret", "refresh_token")
            },
        )
    return exchange(http, **fields)["access_token"]
