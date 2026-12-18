"""The address space of a first run: a small plant with simulated values, so the
server has something to browse and subscribe to as soon as it starts."""

from __future__ import annotations

from typing import Any

from .models.addressspace import AddressNode, SimSpec


def demo_nodes() -> list[AddressNode]:
    nodes: list[AddressNode] = []

    def add(parent: AddressNode | None, node_class: str, path: str, **extra: Any) -> AddressNode:
        node = AddressNode(
            parent_id=parent.id if parent else None,
            node_class=node_class,
            node_id=f"ns=2;s={path}",
            browse_name=path.rsplit(".", 1)[-1],
            **extra,
        )
        nodes.append(node)
        return node

    def sim(**kw: Any) -> SimSpec:
        return SimSpec(**kw)

    plant = add(None, "Folder", "Planta", description="Demo address space")
    pump = add(plant, "Object", "Planta.Bomba01", display_name="Bomba 01")
    add(
        pump, "Variable", "Planta.Bomba01.Temperatura", data_type="Float", unit="°C",
        source="simulated", sim=sim(kind="sine", offset=45, amplitude=5, period_s=60),
        description="Motor winding temperature",
    )  # fmt: skip
    add(
        pump, "Variable", "Planta.Bomba01.Presion", data_type="Double", unit="bar",
        source="simulated", sim=sim(kind="random", min=2.0, max=2.6, interval_ms=500),
    )  # fmt: skip
    add(
        pump, "Variable", "Planta.Bomba01.EnMarcha", data_type="Boolean",
        source="simulated", sim=sim(kind="toggle", interval_ms=5000),
    )  # fmt: skip
    add(
        pump, "Variable", "Planta.Bomba01.Arranques", data_type="UInt32",
        source="simulated", sim=sim(kind="counter", min=0, max=1_000_000, step=1, interval_ms=5000),
    )  # fmt: skip
    add(
        pump, "Variable", "Planta.Bomba01.Setpoint", data_type="Float", unit="°C", access="RW",
        source="client", value=50.0, description="Written by an OPC UA client",
    )  # fmt: skip
    add(pump, "Variable", "Planta.Bomba01.Modo", data_type="String", value="Automático")
    tank = add(plant, "Object", "Planta.Tanque01", display_name="Tanque 01")
    add(
        tank, "Variable", "Planta.Tanque01.Nivel", data_type="Float", unit="%",
        source="simulated", sim=sim(kind="ramp", min=0, max=100, period_s=120),
    )  # fmt: skip
    add(
        tank, "Variable", "Planta.Tanque01.AlarmaAlto", data_type="Boolean",
        source="simulated", sim=sim(kind="step", min=0, max=1, period_s=30),
    )  # fmt: skip
    return nodes
