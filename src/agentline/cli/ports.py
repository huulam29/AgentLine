"""Is the port `serve` wants free, and which one could it use instead? Asked before anything is
printed or started: uvicorn finds out only after the sign-in link is on the screen."""

from __future__ import annotations

import contextlib
import errno
import socket
import sys


def port_problem(host: str, port: int) -> str | None:
    """A sentence for the person, or None when the port can be used."""
    e = _bind_error(host, port)
    if e is None:
        return None
    other = next((p for p in range(port + 1, min(port + 50, 65536)) if not _bind_error(host, p)), 0)
    hint = f" Use another one: agentline serve --port {other}" if other else ""
    if e.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE)):
        return f"another program is using port {port}.{hint}"
    if e.errno == errno.EACCES:
        return f"this computer doesn't allow Agentline to use port {port}.{hint}"
    return f"can't use {host}, port {port}: {e.strerror or e}"


def _bind_error(host: str, port: int) -> OSError | None:
    if port == 0:  # any free one
        return None
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with contextlib.closing(socket.socket(family, socket.SOCK_STREAM)) as s:
        if sys.platform != "win32":  # as asyncio does: a port just left by us counts as free
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((host, port))
        except socket.gaierror:  # a name uvicorn may read differently: leave it to it
            return None
        except OSError as e:
            return e
    return None
