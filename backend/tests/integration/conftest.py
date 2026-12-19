"""Integration tests start the real OPC UA server on a free port and talk to it with
opc-studio's own client and with a plain asyncua client. No Docker, no hardware."""

from __future__ import annotations

import asyncio
import socket
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest

from opc_studio.demo import demo_nodes
from opc_studio.models.server import ServerConfig
from opc_studio.models.workspace import ServerSection, Workspace
from opc_studio.studio import Studio

# A client writing a read-only variable gets BadNotWritable (asyncua >= 2.2, as Part 4
# says for an AccessLevel without CurrentWrite) or BadUserAccessDenied (asyncua 2.1).
DENIED = frozenset({"BadNotWritable", "BadUserAccessDenied"})


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


def workspace(port: int, **config: Any) -> Workspace:
    return Workspace(
        server=ServerSection(config=ServerConfig(port=port, **config), nodes=demo_nodes())
    )


@pytest.fixture
async def studio() -> AsyncIterator[Studio]:
    s = Studio(workspace(free_port()))
    await s.start()
    assert s.server.running, s.server.error
    yield s
    await s.close()


def node_by_name(studio: Studio, browse_name: str) -> str:
    return next(n.id for n in studio.nodes if n.browse_name == browse_name)


async def eventually(check: Callable[[], Any], timeout: float = 5.0) -> Any:
    """Await until ``check()`` returns something truthy."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met in time")
