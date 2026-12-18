"""API tests use the synchronous TestClient, which runs the app (and so the OPC UA
server and client) on its own event loop in another thread."""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opc_studio.config import Settings, get_settings
from opc_studio.main import create_app
from tests.integration.conftest import free_port


@pytest.fixture
def make_client() -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def factory(**settings: Any) -> TestClient:
        settings.setdefault("opcua_port", free_port())
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **settings)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        # A test may have closed it already (to restart from the state file).
        with contextlib.suppress(Exception):
            client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


def wait_for(fn: Callable[[], Any], timeout: float = 10.0) -> Any:
    """Call ``fn`` until it returns something truthy."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


def node_id_of(client: TestClient, browse_name: str) -> str:
    nodes = client.get("/api/server/nodes").json()
    return next(n["id"] for n in nodes if n["browse_name"] == browse_name)
