"""opc-studio's server seen by a plain asyncua client, as any third-party OPC UA client
(a SCADA, UaExpert, a PLC) sees it."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from asyncua import Client, ua

from opc_studio.datatypes import status_name as studio_status_name
from opc_studio.models.server import ServerConfig
from opc_studio.studio import Studio

from .conftest import DENIED, eventually, node_by_name


async def test_types_values_and_metadata(studio: Studio) -> None:
    async with Client(studio.config.endpoint) as client:
        idx = await client.get_namespace_index("urn:electrolabopen:opc-studio")
        assert idx == 2
        temp = client.get_node("ns=2;s=Planta.Bomba01.Temperatura")
        assert await temp.read_data_type_as_variant_type() == ua.VariantType.Float
        assert 40 <= await temp.read_value() <= 50
        assert (await temp.read_display_name()).Text == "Temperatura"
        assert (await temp.read_description()).Text == "Motor winding temperature"
        assert (await temp.read_browse_name()) == ua.QualifiedName("Temperatura", 2)

        eu_node = await temp.get_child("0:EngineeringUnits")
        eu = await eu_node.read_value()
        assert isinstance(eu, ua.EUInformation)
        assert eu.DisplayName.Text == "°C"

        expected = {
            "EnMarcha": ua.VariantType.Boolean,
            "Arranques": ua.VariantType.UInt32,
            "Presion": ua.VariantType.Double,
            "Modo": ua.VariantType.String,
        }
        for name, vtype in expected.items():
            node = client.get_node(f"ns=2;s=Planta.Bomba01.{name}")
            assert await node.read_data_type_as_variant_type() == vtype, name
        assert await client.get_node("ns=2;s=Planta.Bomba01.Modo").read_value() == "Automático"
        pump = client.get_node("ns=2;s=Planta.Bomba01")
        assert (await pump.read_display_name()).Text == "Bomba 01"
        assert await pump.read_node_class() == ua.NodeClass.Object
        assert await client.get_node("ns=2;s=Planta").read_type_definition() == ua.NodeId(
            ua.ObjectIds.FolderType
        )


async def test_access_levels(studio: Studio) -> None:
    async with Client(studio.config.endpoint) as client:
        setpoint = client.get_node("ns=2;s=Planta.Bomba01.Setpoint")
        await setpoint.write_value(ua.DataValue(ua.Variant(72.5, ua.VariantType.Float)))
        assert await setpoint.read_value() == 72.5
        node_id = node_by_name(studio, "Setpoint")
        await eventually(lambda: studio.values[node_id] == 72.5)

        temp = client.get_node("ns=2;s=Planta.Bomba01.Temperatura")
        with pytest.raises(ua.UaStatusCodeError) as info:
            await temp.write_value(ua.DataValue(ua.Variant(1.0, ua.VariantType.Float)))
        denied = studio_status_name(info.value.code)
        assert denied in DENIED
        await eventually(lambda: studio.writes[-1].status["name"] == denied)


async def test_subscription_to_simulated_value(studio: Studio) -> None:
    values: list[Any] = []

    class Handler:
        def datachange_notification(self, node: Any, val: Any, data: Any) -> None:
            values.append(val)

    async with Client(studio.config.endpoint) as client:
        sub = await client.create_subscription(100, Handler())
        await sub.subscribe_data_change(client.get_node("ns=2;s=Planta.Bomba01.Presion"))
        await eventually(lambda: len(set(values)) >= 3)
        await sub.delete()
    assert all(isinstance(v, float) and 2.0 <= v <= 2.6 for v in values)


async def test_value_set_from_the_ui_reaches_clients(studio: Studio) -> None:
    async with Client(studio.config.endpoint) as client:
        await studio.set_value(node_by_name(studio, "Modo"), "Manual")
        assert await client.get_node("ns=2;s=Planta.Bomba01.Modo").read_value() == "Manual"


async def test_username_login(studio: Studio) -> None:
    config = ServerConfig.model_validate(
        {
            **studio.config.model_dump(),
            "allow_anonymous": False,
            "users": [{"username": "scada", "password": "pw"}],
        }
    )
    studio.update_config(config)
    await studio.restart_server()

    anonymous = Client(studio.config.endpoint)
    with pytest.raises(ua.UaStatusCodeError):
        await anonymous.connect()
    await asyncio.sleep(0)

    client = Client(studio.config.endpoint)
    client.set_user("scada")
    client.set_password("pw")
    async with client:
        assert await client.get_node("ns=2;s=Planta.Bomba01.Modo").read_value() == "Automático"
