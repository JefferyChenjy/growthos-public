import socket
from ipaddress import ip_address, ip_network

import httpx


def resolve(host: str) -> list[str]:
    return [r[4][0] for r in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)]


def pin(url: httpx.URL, *, proxied: bool = False) -> httpx.Request:
    if (
        url.scheme not in ("http", "https")
        or not url.host
        or url.port is not None
        or url.userinfo
        or "%" in url.host
        or url.host.rstrip(".") == "metadata.google.internal"
    ):
        raise ValueError("unsafe URL")
    host = url.raw_host.decode().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith(".localhost"):
        raise ValueError("unsafe DNS target. Use a public hostname.")
    if proxied:
        # inet_aton also recognizes legacy short, octal and hex IPv4 literals.
        try:
            addresses = [ip_address(socket.inet_aton(host))]
        except OSError:
            addresses = [ip_address(host)] if ":" in host else []
    else:
        try:
            addresses = [ip_address(a) for a in resolve(url.host)]
        except socket.gaierror as exc:
            raise ValueError(
                "DNS lookup failed. Check spelling and resolver connectivity."
            ) from exc
        if not addresses:
            raise ValueError("DNS returned no addresses. Check your resolver.")
    if any(a in ip_network("198.18.0.0/15") for a in addresses):
        raise ValueError(
            "Possible fake-IP DNS answer. Disable fake-IP mode or set --proxy to a trusted proxy."
        )
    if any(
        not a.is_global
        or a.is_multicast
        or a.is_reserved
        or getattr(a, "ipv4_mapped", None)
        for a in addresses
    ):
        raise ValueError(
            "unsafe DNS or private address blocked. Use a public target and check DNS."
        )
    return httpx.Request(
        "GET",
        url if proxied else url.copy_with(host=str(addresses[0])),
        headers={
            "Host": url.netloc.decode(),
            "User-Agent": "GrowthOS/0.1 (+https://github.com/JefferyChenjy/growthos-public)",
            "Accept-Encoding": "identity",
        },
        extensions={
            "sni_hostname": url.raw_host.decode(),
            "timeout": httpx.Timeout(10).as_dict(),
        },
    )
