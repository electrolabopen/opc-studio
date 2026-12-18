"""opc-studio's server tested with opc-studio's client, as a person does from the UI:
the local server shortcut, browse, attributes, subscriptions and writes."""

from __future__ import annotations

import pytest

from opc_studio.models.addressspace import AddressNode
from opc_studio.models.client import ConnectionProfile, MonitoredItemConfig
from opc_studio.models.server import ServerConfig
from opc_studio.studio import Studio, StudioError

from .conftest import eventually, free_port, node_by_name, workspace


async def connect_local(studio: Studio) -> str:
    profile = studio.local_profile()
    await studio.connect(profile.id)
    return profile.id


async def test_browse_and_attributes(studio: Studio) -> None:
    conn = studio.get_connection(await connect_local(studio))
    top = await conn.browse("i=85")
    assert "2:Planta" in [c["browse_name"] for c in top]
    pump = await conn.browse("ns=2;s=Planta.Bomba01")
    by_name = {c["browse_name"]: c for c in pump}
    assert by_name["2:Temperatura"]["data_type"] == "Float"
    assert by_name["2:EnMarcha"]["data_type"] == "Boolean"
    assert by_name["2:Arranques"]["data_type"] == "UInt32"
    assert by_name["2:Temperatura"]["node_class"] == "Variable"

    attrs = {
        a["attribute"]: a for a in await conn.read_attributes("ns=2;s=Planta.Bomba01.Setpoint")
    }
    assert attrs["DisplayName"]["value"] == "Setpoint"
    assert attrs["Description"]["value"] == "Written by an OPC UA client"
    assert attrs["DataType"]["value"] == "Float (i=10)"
    assert attrs["AccessLevel"]["value"] == "CurrentRead, CurrentWrite"
    assert attrs["Value"]["value"] == 50.0
    assert attrs["Value"]["status"]["name"] == "Good"
    assert attrs["Value"]["source_timestamp"].endswith("Z")

    with pytest.raises(Exception, match="BadNodeIdUnknown"):
        await conn.read_attributes("ns=2;s=DoesNotExist")


async def test_subscription_follows_simulation(studio: Studio) -> None:
    profile_id = await connect_local(studio)
    await studio.add_item(
        MonitoredItemConfig(
            connection_id=profile_id,
            node_id="ns=2;s=Planta.Bomba01.Presion",
            sampling_interval_ms=100,
        )
    )
    conn = studio.get_connection(profile_id)
    (item,) = conn.items.values()
    seen: set[float] = set()

    def several_values() -> bool:
        if item.status["name"] == "Good":
            seen.add(item.value)
        return len(seen) >= 3

    await eventually(several_values)
    assert all(2.0 <= v <= 2.6 for v in seen)
    assert item.data_type == "Double"
    assert item.source_ts and item.server_ts


async def test_unknown_node_gets_its_status(studio: Studio) -> None:
    profile_id = await connect_local(studio)
    view = await studio.add_item(
        MonitoredItemConfig(connection_id=profile_id, node_id="ns=2;s=Nope")
    )
    assert view["status"]["name"] == "BadNodeIdUnknown"
    with pytest.raises(StudioError, match="already subscribed"):
        await studio.add_item(MonitoredItemConfig(connection_id=profile_id, node_id="ns=2;s=Nope"))


async def test_writes_are_validated_and_logged(studio: Studio) -> None:
    conn = studio.get_connection(await connect_local(studio))
    status = await conn.write("ns=2;s=Planta.Bomba01.Setpoint", "61.5")
    assert status["name"] == "Good"
    setpoint = node_by_name(studio, "Setpoint")
    await eventually(lambda: studio.values[setpoint] == 61.5)
    # A "client" variable keeps the value written, so it is saved with the workspace.
    assert studio.get_node(setpoint).value == 61.5
    assert studio.writes[-1].node_id == "ns=2;s=Planta.Bomba01.Setpoint"
    assert studio.writes[-1].status["name"] == "Good"

    denied = await conn.write("ns=2;s=Planta.Bomba01.Temperatura", 1)
    assert denied["name"] == "BadUserAccessDenied"
    assert studio.writes[-1].status["name"] == "BadUserAccessDenied"

    # The value is checked against the DataType before anything is sent.
    with pytest.raises(Exception, match="not a number"):
        await conn.write("ns=2;s=Planta.Bomba01.Setpoint", "caliente")
    with pytest.raises(Exception, match="not a variable"):
        await conn.write("ns=2;s=Planta", 1)


async def test_address_space_changes_while_running(studio: Studio) -> None:
    conn = studio.get_connection(await connect_local(studio))
    pump = node_by_name(studio, "Bomba01")
    added = await studio.add_node(
        AddressNode(
            parent_id=pump,
            node_class="Variable",
            node_id="ns=2;i=5000",
            browse_name="Caudal",
            data_type="Int32",
            value=12,
            unit="m³/h",
            access="RW",
        )
    )
    attrs = {a["attribute"]: a["value"] for a in await conn.read_attributes("ns=2;i=5000")}
    assert attrs["Value"] == 12
    assert attrs["DataType"] == "Int32 (i=6)"
    props = await conn.browse("ns=2;i=5000")
    assert [p["browse_name"] for p in props] == ["0:EngineeringUnits"]

    # A new DisplayName is applied in place; a new NodeId recreates the node.
    await studio.update_node(added.id, added.model_copy(update={"display_name": "Caudal (m³/h)"}))
    attrs = {a["attribute"]: a["value"] for a in await conn.read_attributes("ns=2;i=5000")}
    assert attrs["DisplayName"] == "Caudal (m³/h)"
    moved = added.model_copy(update={"node_id": "ns=2;s=Planta.Bomba01.Caudal"})
    await studio.update_node(added.id, moved)
    assert (await conn.read_attributes("ns=2;s=Planta.Bomba01.Caudal"))[0]["value"] == (
        "ns=2;s=Planta.Bomba01.Caudal"
    )
    with pytest.raises(Exception, match="BadNodeIdUnknown"):
        await conn.read_attributes("ns=2;i=5000")

    # Deleting a folder takes its whole subtree out of the server.
    await studio.delete_node(node_by_name(studio, "Planta"))
    assert studio.nodes == []
    assert [c["browse_name"] for c in await conn.browse("i=85")] == [
        "0:Locations",
        "0:Server",
        "0:Aliases",
    ]


async def test_duplicate_node_id_is_rejected(studio: Studio) -> None:
    with pytest.raises(StudioError, match="used twice"):
        await studio.add_node(
            AddressNode(node_class="Folder", node_id="ns=2;s=Planta", browse_name="Otra")
        )


async def test_users_and_anonymous_access(studio: Studio) -> None:
    config = ServerConfig.model_validate(
        {
            **studio.config.model_dump(),
            "allow_anonymous": False,
            "users": [{"username": "op", "password": "s3cret"}],
        }
    )
    studio.update_config(config)
    assert studio.server_view()["restart_required"]
    await studio.restart_server()
    url = studio.config.endpoint

    anon = studio.create_profile(ConnectionProfile(name="anon", endpoint_url=url))
    with pytest.raises(StudioError):
        await studio.connect(anon.id)
    wrong = studio.create_profile(
        ConnectionProfile(name="w", endpoint_url=url, auth="username", username="op", password="x")
    )
    with pytest.raises(StudioError, match="BadUserAccessDenied"):
        await studio.connect(wrong.id)
    ok = studio.create_profile(
        ConnectionProfile(
            name="ok", endpoint_url=url, auth="username", username="op", password="s3cret"
        )
    )
    await studio.connect(ok.id)
    await studio.get_connection(ok.id).write("ns=2;s=Planta.Bomba01.Setpoint", 1)
    await eventually(lambda: studio.writes and studio.writes[-1].user == "op")
    await eventually(lambda: any(s["user"] == "op" for s in studio.server_view()["sessions"]))


async def test_discover_and_stop(studio: Studio) -> None:
    endpoints = await studio.discover(studio.config.endpoint)
    assert endpoints[0]["security_policy"] == "None"
    assert endpoints[0]["supported"] is True
    assert "Anonymous" in endpoints[0]["user_tokens"]
    await studio.stop_server()
    assert not studio.server_view()["running"]
    assert studio.config.autostart is False
    with pytest.raises(StudioError, match=r"no connection|BadTimeout|BadNotConnected"):
        await studio.discover(studio.config.endpoint)


async def test_port_in_use() -> None:
    port = free_port()
    first = Studio(workspace(port))
    await first.start()
    second = Studio(workspace(port))
    try:
        await second.start()
        assert not second.server.running
        assert "already in use" in (second.server.error or "")
        assert second.log[-1]["level"] == "error"
    finally:
        await second.close()
        await first.close()


async def test_connection_loss_is_reported(studio: Studio) -> None:
    profile_id = await connect_local(studio)
    await studio.add_item(
        MonitoredItemConfig(connection_id=profile_id, node_id="ns=2;s=Planta.Bomba01.Presion")
    )
    await studio.stop_server()
    conn = studio.get_connection(profile_id)
    await eventually(lambda: conn.state == "reconnecting", timeout=15)
    (item,) = conn.items.values()
    assert item.status["severity"] == "bad"
    await studio.start_server()
    await eventually(lambda: conn.state == "connected", timeout=30)
    await eventually(lambda: item.status["name"] == "Good", timeout=15)
