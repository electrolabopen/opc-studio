from typing import Any

import pytest
from pydantic import ValidationError

from opc_studio.demo import demo_nodes
from opc_studio.models.addressspace import AddressNode, AddressSpace, parse_node_id
from opc_studio.models.client import ConnectionProfile
from opc_studio.models.server import ServerConfig
from opc_studio.models.workspace import AddressSpaceExport, ServerSection, Workspace


def var(**kw: Any) -> AddressNode:
    data: dict[str, Any] = {
        "node_class": "Variable",
        "node_id": "ns=2;s=V",
        "browse_name": "V",
        "data_type": "Int16",
    }
    return AddressNode(**{**data, **kw})


def test_node_ids() -> None:
    assert parse_node_id("ns=2;s=Planta.T").Identifier == "Planta.T"
    assert parse_node_id("ns=3;i=1001").Identifier == 1001
    for bad in ("ns=2;g=1", "s=foo", "ns=2;i=abc", "ns=2;i=4294967296"):
        with pytest.raises(ValueError):
            parse_node_id(bad)
    with pytest.raises(ValidationError, match="namespace 2 or higher"):
        var(node_id="ns=1;s=V")


def test_variable_defaults_and_value_coercion() -> None:
    assert var().value == 0
    assert var(data_type="Boolean").value is False
    assert var(data_type="Float", value="1.5").value == 1.5
    assert var(data_type="DateTime", value="2026-12-18T10:00:00-06:00").value == (
        "2026-12-18T16:00:00.000Z"
    )
    with pytest.raises(ValidationError, match="out of range for Int16"):
        var(value=40000)


def test_variable_rules() -> None:
    with pytest.raises(ValidationError, match="needs a data_type"):
        var(data_type=None)
    with pytest.raises(ValidationError, match="must have access RW"):
        var(source="client", access="R")
    with pytest.raises(ValidationError, match="needs sim settings"):
        var(source="simulated")
    with pytest.raises(ValidationError, match="sine cannot simulate a Boolean"):
        var(data_type="Boolean", source="simulated", sim={"kind": "sine"})
    with pytest.raises(ValidationError, match="String"):
        var(data_type="String", source="simulated", sim={"kind": "random"})
    with pytest.raises(ValidationError, match="max must be greater than min"):
        var(source="simulated", sim={"kind": "ramp", "min": 5, "max": 5})
    # Settings that do not apply are dropped, not rejected.
    assert var(source="static", sim={"kind": "sine"}).sim is None
    folder = AddressNode(node_class="Folder", node_id="ns=2;s=F", browse_name="F", value=3)
    assert folder.value is None
    assert folder.data_type is None


def test_tree_rules() -> None:
    folder = AddressNode(node_class="Folder", node_id="ns=2;s=F", browse_name="F")
    child = var(parent_id=folder.id, node_id="ns=2;s=F.V")
    AddressSpace(nodes=[folder, child])
    with pytest.raises(ValidationError, match=r"parent .* does not exist"):
        AddressSpace(nodes=[child, folder])
    with pytest.raises(ValidationError, match="used twice"):
        AddressSpace(nodes=[folder, child, var(node_id="ns=2;s=F.V")])
    with pytest.raises(ValidationError, match="cannot contain"):
        AddressSpace(nodes=[folder, child, var(parent_id=child.id, node_id="ns=2;s=X")])


def test_namespaces_must_be_registered() -> None:
    ServerSection(nodes=[var(node_id="ns=2;s=A")])
    with pytest.raises(ValidationError, match="namespace 3 is not registered"):
        ServerSection(nodes=[var(node_id="ns=3;s=A")])
    two = ServerConfig(namespaces=["urn:a", "urn:b"])
    ServerSection(config=two, nodes=[var(node_id="ns=3;s=A")])


def test_server_config() -> None:
    assert ServerConfig().endpoint == "opc.tcp://127.0.0.1:4840/"
    assert ServerConfig(host="::1").endpoint == "opc.tcp://[::1]:4840/"
    with pytest.raises(ValidationError, match="at least one user"):
        ServerConfig(allow_anonymous=False)
    with pytest.raises(ValidationError, match="unique"):
        ServerConfig(namespaces=["urn:a", "urn:a"])


def test_profile_endpoint() -> None:
    assert ConnectionProfile(name="p", endpoint_url=" opc.tcp://plc:4840 ").endpoint_url == (
        "opc.tcp://plc:4840"
    )
    for bad in ("http://plc:4840", "opc.tcp://", "opc.tcp://plc:99999"):
        with pytest.raises(ValidationError):
            ConnectionProfile(name="p", endpoint_url=bad)


def test_demo_and_round_trip() -> None:
    ws = Workspace(server=ServerSection(nodes=demo_nodes()))
    again = Workspace.model_validate_json(ws.model_dump_json())
    assert again == ws
    export = AddressSpaceExport(namespaces=["urn:x"], nodes=demo_nodes())
    with pytest.raises(ValidationError, match="not an opc-studio address space"):
        AddressSpaceExport.model_validate({**export.model_dump(), "format": "other"})


def test_opc_host_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    from opc_studio.config import Settings
    from opc_studio.main import first_workspace

    assert Settings(_env_file=None).opcua_host == "127.0.0.1"
    monkeypatch.setenv("OPC_HOST", "0.0.0.0")
    settings = Settings(_env_file=None)
    assert settings.opcua_host == "0.0.0.0"
    assert first_workspace(settings).server.config.endpoint == "opc.tcp://0.0.0.0:4840/"
    monkeypatch.delenv("OPC_HOST")
    monkeypatch.setenv("OPC_STUDIO_OPCUA_HOST", "10.0.0.2")
    assert Settings(_env_file=None).opcua_host == "10.0.0.2"
