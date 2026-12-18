"""The server's address space as the person edits it: folders, objects and variables
under the standard Objects folder.

Nodes are kept in a flat list (parent before child); ``parent_id`` None means the
Objects folder. Each node has an internal ``id`` that does not change when its NodeId
does, so the UI and the running server can follow it through renames.
"""

from __future__ import annotations

import re
import secrets
from typing import Any, Literal, cast

from asyncua import ua
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..datatypes import (
    NUMERIC_TYPES,
    ServerDataType,
    coerce,
    default_value,
    iso,
    variant_type,
)

NodeClass = Literal["Folder", "Object", "Variable"]
Access = Literal["R", "RW"]
ValueSource = Literal["static", "simulated", "client"]
SimKind = Literal["sine", "ramp", "random", "step", "counter", "toggle"]

# Simulations that make sense for each kind of type.
SIM_KINDS_FOR: dict[str, frozenset[str]] = {
    "Boolean": frozenset({"toggle", "random", "step"}),
    **{
        t: frozenset({"sine", "ramp", "random", "step", "counter", "toggle"}) for t in NUMERIC_TYPES
    },
    "String": frozenset(),
    "DateTime": frozenset(),
}

_NODE_ID = re.compile(r"^ns=(\d+);([si])=(.+)$", re.DOTALL)


def new_id() -> str:
    return secrets.token_hex(6)


def parse_node_id(text: str) -> ua.NodeId:
    """``ns=<index>;s=<string>`` or ``ns=<index>;i=<number>``."""
    match = _NODE_ID.match(text.strip())
    if not match:
        raise ValueError("NodeId must be ns=<index>;s=<text> or ns=<index>;i=<number>")
    ns, kind, ident = int(match[1]), match[2], match[3]
    if kind == "i":
        if not ident.isdigit() or int(ident) > 2**32 - 1:
            raise ValueError("a numeric NodeId must be an integer from 0 to 4294967295")
        return make_node_id(int(ident), ns)
    return make_node_id(ident, ns)


def make_node_id(identifier: str | int, ns: int) -> ua.NodeId:
    # asyncua types NodeId fields with its own int/str subclasses.
    return ua.NodeId(cast(Any, identifier), cast(Any, ns))


class SimSpec(BaseModel):
    """A value generator. Which fields apply depends on ``kind``:

    - sine: ``offset + amplitude * sin(2π t / period_s)``
    - ramp: from ``min`` to ``max`` over ``period_s``, then again from ``min``
    - random: uniform between ``min`` and ``max``
    - step: square wave, ``min`` for half of ``period_s`` and ``max`` for the other half
    - counter: adds ``step`` every update, back to ``min`` after ``max``
    - toggle: 0/1 (false/true) alternating every update
    """

    model_config = ConfigDict(extra="forbid")

    kind: SimKind
    interval_ms: int = Field(1000, ge=100, le=3_600_000)
    amplitude: float = 10.0
    offset: float = 0.0
    period_s: float = Field(60.0, gt=0, le=86_400)
    min: float = 0.0
    max: float = 100.0
    step: float = 1.0

    @model_validator(mode="after")
    def _range(self) -> SimSpec:
        if self.kind in ("ramp", "random", "step", "counter") and self.max <= self.min:
            raise ValueError("max must be greater than min")
        return self


class AddressNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_id, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    parent_id: str | None = None
    node_class: NodeClass
    node_id: str
    browse_name: str = Field(min_length=1, max_length=256)
    display_name: str = Field("", max_length=256)
    description: str = Field("", max_length=2000)
    # Variables only.
    data_type: ServerDataType | None = None
    access: Access = "R"
    unit: str = Field("", max_length=32)
    source: ValueSource = "static"
    # Initial value; for "static" and "client" variables also the current one (it is
    # saved, so a value written by a client survives a restart).
    value: Any = None
    sim: SimSpec | None = None

    @field_validator("node_id")
    @classmethod
    def _node_id(cls, v: str) -> str:
        nid = parse_node_id(v)
        if nid.NamespaceIndex < 2:
            raise ValueError("use namespace 2 or higher (0 and 1 belong to the server)")
        return nid.to_string()

    @field_validator("browse_name")
    @classmethod
    def _browse_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("BrowseName cannot be empty")
        return v

    @model_validator(mode="after")
    def _variable(self) -> AddressNode:
        if self.node_class != "Variable":
            self.data_type = None
            self.unit = ""
            self.source = "static"
            self.value = None
            self.sim = None
            self.access = "R"
            return self
        if self.data_type is None:
            raise ValueError("a variable needs a data_type")
        if self.value is None:
            self.value = default_value(self.data_type)
        try:
            self.value = to_stored(coerce(self.value, variant_type(self.data_type)))
        except ValueError as exc:
            raise ValueError(f"value: {exc}") from None
        if self.source == "client" and self.access != "RW":
            raise ValueError("a variable written by clients must have access RW")
        if self.source == "simulated":
            if self.sim is None:
                raise ValueError("a simulated variable needs sim settings")
            if self.sim.kind not in SIM_KINDS_FOR[self.data_type]:
                raise ValueError(f"{self.sim.kind} cannot simulate a {self.data_type}")
        else:
            self.sim = None
        return self

    @property
    def ua_node_id(self) -> ua.NodeId:
        return parse_node_id(self.node_id)

    @property
    def namespace(self) -> int:
        return self.ua_node_id.NamespaceIndex

    @property
    def label(self) -> str:
        return self.display_name or self.browse_name


def to_stored(value: Any) -> Any:
    """A coerced value as JSON (DateTime as ISO text)."""
    from datetime import datetime

    return iso(value) if isinstance(value, datetime) else value


class AddressSpace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[AddressNode] = []

    @model_validator(mode="after")
    def _tree(self) -> AddressSpace:
        check_tree(self.nodes)
        return self


def check_tree(nodes: list[AddressNode]) -> None:
    """Unique ids and NodeIds, existing parents listed before their children, and only
    folders and objects as parents."""
    by_id: dict[str, AddressNode] = {}
    node_ids: dict[str, str] = {}
    for node in nodes:
        if node.id in by_id:
            raise ValueError(f"duplicate node id {node.id}")
        if node.node_id in node_ids:
            raise ValueError(f"NodeId {node.node_id} is used twice")
        if node.parent_id is not None:
            parent = by_id.get(node.parent_id)
            if parent is None:
                raise ValueError(f"{node.node_id}: parent {node.parent_id} does not exist")
            if parent.node_class == "Variable":
                raise ValueError(f"{node.node_id}: a variable cannot contain other nodes")
        by_id[node.id] = node
        node_ids[node.node_id] = node.id
