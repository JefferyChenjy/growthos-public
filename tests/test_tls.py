import ssl
import socket
import threading
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler
import httpx
from growthos.crawler import safety


def test_real_tls_pin(tmp_path, monkeypatch):
    key, cert = tmp_path / "key", tmp_path / "cert"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=fixture.test",
            "-addext",
            "subjectAltName=DNS:fixture.test",
            "-keyout",
            key,
            "-out",
            cert,
        ],
        check=True,
    )
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers["Host"])
            self.send_response(204)
            self.end_headers()

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    ctx.set_servername_callback(lambda _, host, c: seen.append(host))
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.handle_request, daemon=True).start()
        monkeypatch.setattr(safety, "resolve", lambda h: ["8.8.8.8"])
        req = safety.pin(httpx.URL("https://fixture.test/"))
        assert req.url.host == "8.8.8.8"
        connect = socket.create_connection

        def local_only(address, *args, **kwargs):
            assert address == ("8.8.8.8", 443)
            return connect(server.server_address, *args, **kwargs)

        monkeypatch.setattr(socket, "create_connection", local_only)
        with httpx.Client(
            verify=ssl.create_default_context(cafile=str(cert)), trust_env=False
        ) as c:
            assert c.send(req).status_code == 204
    assert seen == ["fixture.test"] * 2
