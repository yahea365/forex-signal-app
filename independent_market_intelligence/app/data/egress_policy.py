"""Exact-host HTTPS egress policy for configured external providers."""
from __future__ import annotations

import ipaddress
from urllib.parse import urlparse


def validate_https_provider_target(url: str, allowed_hosts, *, label: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise ValueError(f"{label} URL is required")
    parsed = urlparse(url.strip())
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{label} URL has an invalid port") from exc
    host = (parsed.hostname or "").rstrip(".").lower()
    allowed = {
        item.strip().rstrip(".").lower()
        for item in (allowed_hosts or ())
        if isinstance(item, str) and item.strip()
    }
    if parsed.scheme != "https" or not host or not parsed.netloc:
        raise ValueError(f"{label} URL must use HTTPS and include a hostname")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(f"{label} URL must not embed credentials, query parameters or fragments")
    if port not in (None, 443):
        raise ValueError(f"{label} URL must use the standard HTTPS port")
    if parsed.path not in ("", "/"):
        raise ValueError(f"{label} URL must contain only an origin, without a path prefix")
    if not allowed:
        raise ValueError(f"{label} exact-host egress allowlist is not configured")
    if host not in allowed:
        raise ValueError(f"{label} hostname is not in the exact-host egress allowlist")
    if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError(f"{label} local or internal hostnames are forbidden")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError(f"{label} non-public IP destinations are forbidden")
    return host
