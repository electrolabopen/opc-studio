"""Smoke test for the docker compose stack, through the REST API on the host.

    docker compose up -d --build --wait
    python docker/smoke_test.py

    # persistence across a restart:
    python docker/smoke_test.py persist-write
    docker compose kill opc-studio && docker compose up -d --wait
    python docker/smoke_test.py persist-check

Checks:
  1. the OPC UA server started with the demo address space and its simulated values
     change;
  2. the built-in client connects to that server through the local shortcut, browses
     it, subscribes to a simulated variable and writes a client variable;
  3. the write shows up in the server's write log;
  4. (persist-*) the address space and a written value survive a restart.

Port 4840 on the host is checked separately (e.g. with nc) by the CI job.

Standard library only, so it runs on any CI runner or workstation with Python 3.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

BASE = os.environ.get("OPC_STUDIO_URL", "http://127.0.0.1:8080").rstrip("/")
TOKEN = os.environ.get("OPC_STUDIO_TOKEN") or None
TIMEOUT_S = float(os.environ.get("SMOKE_TIMEOUT_S", "60"))
MARK = "smoke-test-persistence"


def api(method: str, path: str, body: Any = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + "/api" + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            raw = res.read()
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"FAIL {method} {path}: {exc.code} {exc.read().decode()}") from None
    return json.loads(raw) if raw else None


def wait_until(what: str, check: Callable[[], Any]) -> Any:
    deadline = time.monotonic() + TIMEOUT_S
    error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            if result := check():
                print(f"ok   {what}")
                return result
        except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
            error = exc
        time.sleep(0.5)
    raise SystemExit(f"FAIL {what} (last error: {error})")


def node(name: str) -> dict[str, Any]:
    return next(n for n in api("GET", "/server/nodes") if n["browse_name"] == name)


def basic() -> None:
    wait_until("the OPC UA server is running", lambda: api("GET", "/server")["running"])
    temp = node("Temperatura")["id"]
    first = api("GET", "/server/values")[temp]
    wait_until("simulated values change", lambda: api("GET", "/server/values")[temp] != first)

    profile = api("POST", "/client/local-profile")
    pid = profile["id"]
    print(f"     local profile {profile['endpoint_url']}")
    api("POST", f"/client/connections/{pid}/connect")
    children = api("GET", f"/client/connections/{pid}/browse?node_id=i%3D85")
    assert "2:Planta" in [c["browse_name"] for c in children], children
    print("ok   the client browses the server")

    item = api(
        "POST",
        "/client/items",
        {
            "connection_id": pid,
            "node_id": "ns=2;s=Planta.Bomba01.Presion",
            "sampling_interval_ms": 200,
        },
    )
    wait_until(
        "a monitored item gets Good values",
        lambda: next(
            i for i in api("GET", "/client/items") if i["id"] == item["id"]
        )["status"]["name"]
        == "Good",
    )
    res = api(
        "POST",
        f"/client/connections/{pid}/write",
        {"node_id": "ns=2;s=Planta.Bomba01.Setpoint", "value": 58.5},
    )
    assert res["status"]["name"] == "Good", res
    wait_until(
        "the server logs the client write",
        lambda: api("GET", "/server/writes")[0]["node_id"] == "ns=2;s=Planta.Bomba01.Setpoint",
    )
    api("DELETE", f"/client/items/{item['id']}")


def persist_write() -> None:
    wait_until("the server answers", lambda: api("GET", "/server"))
    mode = node("Modo")
    api("PUT", f"/server/nodes/{mode['id']}/value", {"value": MARK})
    time.sleep(1.5)  # the workspace is saved shortly after each change
    print("ok   value written")


def persist_check() -> None:
    wait_until("the server is running again", lambda: api("GET", "/server")["running"])
    assert node("Modo")["value"] == MARK, node("Modo")
    print("ok   the workspace survived the restart")


if __name__ == "__main__":
    {"persist-write": persist_write, "persist-check": persist_check}.get(
        sys.argv[1] if len(sys.argv) > 1 else "", basic
    )()
    print("smoke test passed")
