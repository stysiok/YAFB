"""Prefer IPv4 for every outgoing connection.

Some home networks hand the Pi an IPv6 route that accepts the TCP connection and then resets it or stalls the
TLS handshake. Python tries addresses in resolver order and only falls back when connecting fails outright, so a
half-working IPv6 route never falls back. Putting IPv4 addresses first avoids it; IPv6 is still used when a host
has no IPv4 address.
"""

from __future__ import annotations

import socket

_original_getaddrinfo = socket.getaddrinfo


def _ipv4_first(*args, **kwargs):
    results = _original_getaddrinfo(*args, **kwargs)
    return sorted(results, key=lambda result: result[0] != socket.AF_INET)


def prefer_ipv4() -> None:
    socket.getaddrinfo = _ipv4_first
