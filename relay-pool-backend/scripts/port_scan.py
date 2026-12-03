# -*- coding: utf-8 -*-
"""Find which port is actually usable through the platform edge.

TCP connect succeeding proves nothing here: the platform answers SYN on 80/443
but kills the TLS handshake before nginx logs anything. A port that really
reaches nginx produces an HTTP response. Probe several candidate ports from this
PC and report which ones return a real status line.
"""
from __future__ import annotations

import socket
import sys

HOSTS = ["eizq1497375.bohrium.tech"]
PORTS = [80, 443, 8080, 8000, 3000, 50001, 8888, 38651, 8443]


def probe(host: str, port: int) -> str:
    try:
        s = socket.create_connection((host, port), timeout=6)
    except Exception as e:
        return f"closed ({type(e).__name__})"
    try:
        s.settimeout(6)
        s.sendall(f"GET / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
        data = s.recv(120)
        if not data:
            return "tcp-open, no reply"
        first = data.split(b"\r\n")[0].decode("latin1", "replace")
        return f"HTTP: {first}"
    except Exception as e:
        return f"tcp-open, read {type(e).__name__}"
    finally:
        s.close()


def main() -> int:
    for host in HOSTS:
        print(f"=== {host} ===")
        for port in PORTS:
            print(f"  {port:>6} -> {probe(host, port)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
