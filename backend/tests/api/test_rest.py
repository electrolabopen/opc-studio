from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from opc_studio import __version__

from .conftest import node_id_of, wait_for


def test_health_and_first_run(client: TestClient) -> None:
    assert client.get("/api/health").json() == {
        "status": "ok",
        "version": __version__,
        "auth": False,
    }
    server = client.get("/api/server").json()
    assert server["running"] is True
    assert server["config"]["namespaces"] == ["urn:electrolabopen:opc-studio"]
    nodes = client.get("/api/server/nodes").json()
    assert nodes[0]["browse_name"] == "Planta"
    assert len(nodes) == 11


def test_without_demo(make_client: Callable[..., TestClient]) -> None:
    client = make_client(demo=False)
    assert client.get("/api/server/nodes").json() == []


def test_node_crud_and_validation(client: TestClient) -> None:
    folder = client.post(
        "/api/server/nodes",
        json={"node_class": "Folder", "node_id": "ns=2;s=Linea2", "browse_name": "Linea2"},
    )
    assert folder.status_code == 201, folder.text
    fid = folder.json()["id"]
    var = client.post(
        "/api/server/nodes",
        json={
            "parent_id": fid,
            "node_class": "Variable",
            "node_id": "ns=2;i=42",
            "browse_name": "Velocidad",
            "data_type": "Int16",
            "value": "15",
            "unit": "rpm",
        },
    )
    assert var.status_code == 201, var.text
    assert var.json()["value"] == 15

    bad = [
        ({"node_class": "Folder", "node_id": "ns=2;s=Linea2", "browse_name": "X"}, 409, "twice"),
        ({"node_class": "Folder", "node_id": "ns=9;s=Y", "browse_name": "Y"}, 422, "namespace"),
        ({"node_class": "Folder", "node_id": "ns=2;x=1", "browse_name": "Z"}, 422, "NodeId"),
        (
            {
                "node_class": "Variable",
                "node_id": "ns=2;s=W",
                "browse_name": "W",
                "data_type": "Int16",
                "value": 99999,
            },
            422,
            "out of range",
        ),
    ]
    for body, status, text in bad:
        res = client.post("/api/server/nodes", json=body)
        assert res.status_code in (status, 422), res.text
        assert text in res.text, res.text

    vid = var.json()["id"]
    updated = client.put(
        f"/api/server/nodes/{vid}", json={**var.json(), "display_name": "Velocidad del eje"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["display_name"] == "Velocidad del eje"
    assert client.put(f"/api/server/nodes/{vid}/value", json={"value": 20}).json() == {"value": 20}
    res = client.put(f"/api/server/nodes/{vid}/value", json={"value": "rápido"})
    assert res.status_code == 422

    assert client.delete(f"/api/server/nodes/{fid}").status_code == 204
    assert client.get(f"/api/server/nodes/{vid}").status_code == 404


def test_start_stop_and_config(client: TestClient) -> None:
    assert client.post("/api/server/stop").json()["running"] is False
    assert client.get("/api/server").json()["config"]["autostart"] is False
    started = client.post("/api/server/start").json()
    assert started["running"] is True
    # Stopping and starting is not a change of settings.
    assert started["restart_required"] is False
    config = client.get("/api/server").json()["config"]
    body = {
        "name": "Linea 3",
        "host": config["host"],
        "port": config["port"],
        "namespaces": config["namespaces"],
        "allow_anonymous": True,
        "users": [{"username": "op", "password": "pw"}],
    }
    res = client.put("/api/server/config", json=body)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["restart_required"] is True
    # Passwords are never sent back.
    assert data["config"]["users"] == [{"username": "op", "has_password": True}]
    # An empty password keeps the saved one.
    body["users"] = [{"username": "op", "password": ""}]
    assert client.put("/api/server/config", json=body).json()["config"]["users"][0]["has_password"]
    assert client.post("/api/server/restart").json()["restart_required"] is False

    res = client.put("/api/server/config", json={**body, "namespaces": []})
    assert res.status_code == 422
    # The demo nodes use ns=2: the first namespace cannot go away.
    res = client.put("/api/server/config", json={**body, "allow_anonymous": False, "users": []})
    assert res.status_code == 422


def test_export_import(client: TestClient) -> None:
    exported = client.get("/api/server/address-space").json()
    assert exported["format"] == "opc-studio/address-space"
    assert len(exported["nodes"]) == 11
    small = {**exported, "namespaces": ["urn:a", "urn:b"], "nodes": exported["nodes"][:3]}
    small["nodes"][2] = {**small["nodes"][2], "node_id": "ns=3;s=Otro"}
    res = client.post("/api/server/address-space", json=small)
    assert res.status_code == 200, res.text
    assert res.json() == {"nodes": 3}
    assert client.get("/api/server").json()["config"]["namespaces"] == ["urn:a", "urn:b"]
    assert client.get("/api/server").json()["running"] is True
    bad = {**exported, "format": "something-else"}
    assert client.post("/api/server/address-space", json=bad).status_code == 422


def test_client_against_local_server(client: TestClient) -> None:
    profile = client.post("/api/client/local-profile").json()
    assert profile["endpoint_url"].startswith("opc.tcp://127.0.0.1:")
    assert "password" not in profile
    # The shortcut reuses the same profile.
    assert client.post("/api/client/local-profile").json()["id"] == profile["id"]
    pid = profile["id"]

    endpoints = client.post("/api/client/discover", json={"endpoint_url": profile["endpoint_url"]})
    assert endpoints.status_code == 200, endpoints.text
    assert endpoints.json()[0]["security_policy"] == "None"

    res = client.get(f"/api/client/connections/{pid}/browse")
    assert res.status_code == 409  # not connected yet
    assert client.post(f"/api/client/connections/{pid}/connect").json()["state"] == "connected"
    children = client.get(f"/api/client/connections/{pid}/browse").json()
    assert "2:Planta" in [c["browse_name"] for c in children]
    attrs = client.get(
        f"/api/client/connections/{pid}/attributes",
        params={"node_id": "ns=2;s=Planta.Bomba01.Setpoint"},
    ).json()
    assert {"attribute": "DataType", "value": "Float (i=10)"}.items() <= attrs[6].items()
    res = client.get(f"/api/client/connections/{pid}/attributes", params={"node_id": "ns=2;s=Nada"})
    assert res.status_code == 404

    res = client.post(
        f"/api/client/connections/{pid}/write",
        json={"node_id": "ns=2;s=Planta.Bomba01.Setpoint", "value": "55"},
    )
    assert res.json()["status"]["name"] == "Good"
    res = client.post(
        f"/api/client/connections/{pid}/write",
        json={"node_id": "ns=2;s=Planta.Bomba01.Setpoint", "value": "x"},
    )
    assert res.status_code == 422
    writes = client.get("/api/server/writes").json()
    assert writes[0]["value"] == 55.0
    assert writes[0]["status"]["name"] == "Good"

    item = client.post(
        "/api/client/items",
        json={
            "connection_id": pid,
            "node_id": "ns=2;s=Planta.Bomba01.Presion",
            "sampling_interval_ms": 100,
        },
    )
    assert item.status_code == 201, item.text
    iid = item.json()["id"]
    wait_for(lambda: client.get("/api/client/items").json()[0]["status"]["name"] == "Good")
    patched = client.patch(f"/api/client/items/{iid}", json={"sampling_interval_ms": 1000})
    assert patched.json()["sampling_interval_ms"] == 1000
    assert client.delete(f"/api/client/items/{iid}").status_code == 204
    assert client.get("/api/client/items").json() == []

    assert client.post(f"/api/client/connections/{pid}/disconnect").json()["state"] == (
        "disconnected"
    )


def test_profiles(client: TestClient) -> None:
    body: dict[str, Any] = {
        "name": "PLC línea 1",
        "endpoint_url": "opc.tcp://10.0.0.5:4840",
        "auth": "username",
        "username": "op",
        "password": "pw",
    }
    created = client.post("/api/client/profiles", json=body).json()
    assert created["has_password"] is True
    assert "password" not in created
    pid = created["id"]
    # An empty password on update keeps the saved one.
    res = client.put(f"/api/client/profiles/{pid}", json={**body, "password": "", "name": "PLC 1"})
    assert res.json()["has_password"] is True
    assert res.json()["name"] == "PLC 1"
    res = client.post("/api/client/profiles", json={**body, "endpoint_url": "http://x"})
    assert res.status_code == 422
    # Nothing answers there: a clear error, not a hang.
    res = client.post(f"/api/client/connections/{pid}/connect")
    assert res.status_code == 502
    assert client.delete(f"/api/client/profiles/{pid}").status_code == 204
    assert client.get("/api/client/profiles").json() == []


def test_websocket(client: TestClient) -> None:
    with client.websocket_connect("/api/ws") as ws:
        snapshot = ws.receive_json()
        assert snapshot["type"] == "snapshot"
        assert snapshot["server"]["running"] is True
        assert len(snapshot["nodes"]) == 11
        assert "password" not in str(snapshot["config"])
        seen = set()
        while "values" not in seen:
            seen.add(ws.receive_json()["type"])
        client.post("/api/server/stop")
        while True:
            message = ws.receive_json()
            if message["type"] == "server" and not message["data"]["running"]:
                break


def test_token(make_client: Callable[..., TestClient]) -> None:
    client = make_client(token="s3cret")
    assert client.get("/api/health").json()["auth"] is True
    assert client.get("/api/server").status_code == 401
    headers = {"Authorization": "Bearer s3cret"}
    assert client.get("/api/server", headers=headers).status_code == 200
    with client.websocket_connect("/api/ws") as ws:
        ws.send_json({"type": "auth", "token": "s3cret"})
        assert ws.receive_json()["type"] == "snapshot"


def test_state_file(make_client: Callable[..., TestClient], tmp_path: Path) -> None:
    state = tmp_path / "workspace.json"
    client = make_client(state_file=state)
    setpoint = node_id_of(client, "Setpoint")
    client.put(f"/api/server/nodes/{setpoint}/value", json={"value": 66})
    client.post("/api/client/profiles", json={"name": "p", "endpoint_url": "opc.tcp://h:4840"})
    client.post("/api/server/stop")
    client.__exit__(None, None, None)
    assert state.exists()

    again = make_client(state_file=state)
    assert again.get(f"/api/server/nodes/{setpoint}").json()["value"] == 66
    assert [p["name"] for p in again.get("/api/client/profiles").json()] == ["p"]
    # It was stopped when saved, so it stays stopped.
    assert again.get("/api/server").json()["running"] is False

    state.write_text("{not json", encoding="utf-8")
    third = make_client(state_file=state)
    assert len(third.get("/api/server/nodes").json()) == 11  # demo again
    assert list(tmp_path.glob("workspace.json.invalid-*"))


def test_every_change_is_saved(make_client: Callable[..., TestClient], tmp_path: Path) -> None:
    """Each kind of change schedules a save on the event loop (regression: endpoints
    running in FastAPI's thread pool could not)."""
    state = tmp_path / "workspace.json"
    client = make_client(state_file=state)
    pid = client.post("/api/client/local-profile").json()["id"]
    config = client.get("/api/server").json()["config"]
    body = {k: config[k] for k in ("host", "port", "namespaces", "allow_anonymous")}
    res = client.put("/api/server/config", json={**body, "name": "Guardado", "users": []})
    assert res.status_code == 200, res.text
    res = client.post("/api/client/profiles", json={"name": "q", "endpoint_url": "opc.tcp://h:1"})
    assert res.status_code == 201, res.text
    wait_for(lambda: "Guardado" in state.read_text(encoding="utf-8"))
    saved = state.read_text(encoding="utf-8")
    assert pid in saved
    assert '"q"' in saved
