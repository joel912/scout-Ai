import ipaddress
import socket
from urllib.parse import urlparse


async def validate_public_url(raw: str) -> str:
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute http(s) URLs are allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "metadata.google.internal"} or host.endswith(".localhost"):
        raise ValueError("Local and metadata hosts are blocked")
    try:
        addresses = await __import__("asyncio").to_thread(socket.getaddrinfo, host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError("Hostname could not be resolved") from exc
    if not addresses:
        raise ValueError("Hostname could not be resolved")
    for item in addresses:
        ip = ipaddress.ip_address(item[4][0])
        if not ip.is_global:
            raise ValueError("Private, loopback, link-local, and reserved addresses are blocked")
    return raw


def same_site(first: str, second: str) -> bool:
    return urlparse(first).hostname == urlparse(second).hostname
