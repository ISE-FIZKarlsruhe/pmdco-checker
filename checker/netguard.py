"""Outgoing HTTP requests limited to the public internet (protection against server-side request forgery).

Users can make the checker fetch URLs: the upload URL, and IRIs from the uploaded file (w3id probes). Every such
request goes through open_url(): only http and https; the host name is resolved and every address it resolves to must
be public (no loopback, private, link-local, reserved, multicast or unspecified addresses, e.g. 127.0.0.1, 10.x,
192.168.x, 169.254.169.254); the same check runs again for every redirect.

PMDCO_ALLOW_PRIVATE_URLS=1 switches the check off (local development only).
"""
from __future__ import annotations

import ipaddress
import os
import socket
import urllib.request
from urllib.parse import urlparse

ALLOW_PRIVATE = os.environ.get("PMDCO_ALLOW_PRIVATE_URLS") == "1"


class BlockedURL(ValueError):
    """A URL the checker refuses to fetch."""


def check_url(url: str) -> None:
    """Raise BlockedURL unless url is http(s) and its host resolves only to public addresses."""
    u = urlparse(url)
    if u.scheme not in ("http", "https"):
        raise BlockedURL(f"Only http and https URLs can be fetched ({u.scheme or 'no scheme'} given).")
    if not u.hostname:
        raise BlockedURL("The URL has no host name.")
    if ALLOW_PRIVATE:
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise BlockedURL(f"The host {u.hostname} could not be found.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise BlockedURL(f"The host {u.hostname} is not on the public internet; the checker does not fetch "
                             f"internal addresses.")


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_GuardedRedirect)


def open_url(req: urllib.request.Request | str, timeout: float = 30):
    """urllib.request.urlopen with check_url() on the URL and on every redirect target."""
    url = req.full_url if isinstance(req, urllib.request.Request) else req
    check_url(url)
    return _OPENER.open(req, timeout=timeout)


def is_host(url: str, host: str) -> bool:
    """True if url is http(s) on exactly this host (e.g. w3id.org), not merely containing its name somewhere."""
    u = urlparse(url or "")
    return u.scheme in ("http", "https") and (u.hostname or "").lower() == host
