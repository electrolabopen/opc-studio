from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .addressspace import AddressNode, check_tree
from .client import ConnectionProfile, MonitoredItemConfig
from .server import ServerConfig

FORMAT = "opc-studio/workspace"
ADDRESS_SPACE_FORMAT = "opc-studio/address-space"


class ServerSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: ServerConfig = Field(default_factory=lambda: ServerConfig())
    nodes: list[AddressNode] = []

    @model_validator(mode="after")
    def _nodes(self) -> ServerSection:
        check_tree(self.nodes)
        check_namespaces(self.nodes, self.config)
        return self


class ClientSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profiles: list[ConnectionProfile] = []
    items: list[MonitoredItemConfig] = []
    # Connections that were open when the tool stopped; they reconnect at startup.
    autoconnect: list[str] = []

    @model_validator(mode="after")
    def _refs(self) -> ClientSection:
        ids = {p.id for p in self.profiles}
        if len(ids) != len(self.profiles):
            raise ValueError("duplicate connection profile id")
        for item in self.items:
            if item.connection_id not in ids:
                raise ValueError(f"monitored item {item.id}: unknown connection")
        self.autoconnect = [i for i in self.autoconnect if i in ids]
        return self


class Workspace(BaseModel):
    """Everything opc-studio keeps between runs, in one JSON file in /data."""

    model_config = ConfigDict(extra="forbid")

    format: str = FORMAT
    version: int = 1
    server: ServerSection = Field(default_factory=lambda: ServerSection())
    client: ClientSection = Field(default_factory=lambda: ClientSection())

    @classmethod
    def load(cls, path: Path) -> Workspace:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))


class AddressSpaceExport(BaseModel):
    """The address space alone, as exported and imported from the UI."""

    model_config = ConfigDict(extra="forbid")

    format: str = ADDRESS_SPACE_FORMAT
    version: int = 1
    namespaces: list[str]
    nodes: list[AddressNode]

    @model_validator(mode="after")
    def _nodes(self) -> AddressSpaceExport:
        if self.format != ADDRESS_SPACE_FORMAT:
            raise ValueError(f"not an opc-studio address space (format {self.format!r})")
        check_tree(self.nodes)
        for node in self.nodes:
            if node.namespace - 2 >= len(self.namespaces):
                raise ValueError(f"{node.node_id}: namespace not in the namespace list")
        return self


def check_namespaces(nodes: list[AddressNode], config: ServerConfig) -> None:
    top = config.max_namespace()
    for node in nodes:
        if node.namespace > top:
            raise ValueError(
                f"{node.node_id}: namespace {node.namespace} is not registered "
                f"(the server has ns=2..{top})"
            )
