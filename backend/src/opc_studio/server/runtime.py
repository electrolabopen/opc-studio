"""The OPC UA server: an asyncua ``Server`` built from the edited address space.

The address space can change while the server runs: nodes are added, removed or
updated in place, so connected clients keep their sessions and subscriptions to the
nodes that did not change. A change of NodeId, BrowseName, class, DataType or parent
recreates the node (and its children), as a client would see a new node.
"""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, cast

from asyncua import Node, Server, ua
from asyncua.common.callback import CallbackType, ServerItemCallback
from asyncua.crypto.permission_rules import User, UserRole
from asyncua.server.internal_server import InternalServer

from .. import __version__
from ..datatypes import coerce, iso, status_info, to_json, variant_type
from ..models.addressspace import AddressNode, make_node_id
from ..models.server import ServerConfig

log = logging.getLogger(__name__)

APPLICATION_URI = "urn:electrolabopen:opc-studio:server"
PRODUCT_URI = "https://github.com/electrolabopen/opc-studio"
EU_NAMESPACE = "http://www.opcfoundation.org/UA/units/un/cefact"
# Fields whose change makes a client see a different node.
STRUCTURAL = ("node_id", "browse_name", "node_class", "data_type", "parent_id")


@dataclass
class ClientWrite:
    """A write received from an OPC UA client (Value attribute)."""

    time: str
    node_id: str
    value: Any
    status: dict[str, Any]
    user: str | None
    # Internal id of the node, when it is one of ours and the write succeeded.
    node: str | None
    raw_value: Any = None


class _Users:
    """asyncua user manager for the configured users. Never grants the Admin role, so
    the AccessLevel of every variable applies to every client."""

    def __init__(self, config: ServerConfig) -> None:
        self._anonymous = config.allow_anonymous
        self._users = {u.username: u.password for u in config.users}

    def get_user(
        self,
        iserver: InternalServer,
        username: str | None = None,
        password: str | None = None,
        certificate: Any = None,
    ) -> User | None:
        if username is None:
            return User(role=UserRole.User) if self._anonymous else None
        expected = self._users.get(username)
        if expected is None or not secrets.compare_digest(
            (password or "").encode(), expected.encode()
        ):
            return None
        return User(role=UserRole.User, name=username)


def ua_value(node: AddressNode, value: Any) -> ua.Variant:
    assert node.data_type is not None
    vtype = variant_type(node.data_type)
    return ua.Variant(coerce(value, vtype), vtype)


class OpcServer:
    def __init__(self, on_write: Callable[[ClientWrite], None]) -> None:
        self._on_write = on_write
        self._server: Server | None = None
        self._nodes: dict[str, Node] = {}
        self._by_ua: dict[ua.NodeId, str] = {}
        self._defs: dict[str, AddressNode] = {}
        self._seen: dict[int, str] = {}
        self.config: ServerConfig | None = None
        self.started_at: str | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    async def start(
        self, config: ServerConfig, nodes: Iterable[AddressNode], values: dict[str, Any]
    ) -> None:
        if self._server is not None:
            return
        self.error = None
        server = Server(user_manager=_Users(config))  # type: ignore[arg-type]
        await server.init()
        server.set_endpoint(config.endpoint)
        server.set_server_name(config.name)
        server.set_security_policy([ua.SecurityPolicyType.NoSecurity])
        tokens: list[type] = [ua.UserNameIdentityToken] if config.users else []
        if config.allow_anonymous:
            tokens.insert(0, ua.AnonymousIdentityToken)
        server.set_identity_tokens(tokens)
        await server.set_application_uri(APPLICATION_URI)
        await server.set_build_info(
            PRODUCT_URI,
            "electrolabopen / PYCMATECH",
            "opc-studio",
            __version__,
            __version__,
            datetime.now(timezone.utc),
        )
        for i, uri in enumerate(config.namespaces):
            index = await server.register_namespace(uri)
            if index != 2 + i:  # pragma: no cover - asyncua always appends
                raise RuntimeError(f"namespace {uri} got index {index}, expected {2 + i}")
        self._server = server
        self._nodes.clear()
        self._by_ua.clear()
        self._defs.clear()
        try:
            for node in nodes:
                await self._add(node, values.get(node.id))
            server.subscribe_server_callback(CallbackType.PostWrite, self._post_write)
            await server.start()
        except Exception as exc:
            self._server = None
            self.error = describe_start_error(exc, config)
            raise RuntimeError(self.error) from exc
        self.config = config
        self.started_at = iso(datetime.now(timezone.utc))
        log.info("OPC UA server listening on %s", config.endpoint)

    async def stop(self) -> None:
        server, self._server = self._server, None
        self.started_at = None
        self._seen.clear()
        if server is None:
            return
        try:
            await server.stop()
        finally:
            self._nodes.clear()
            self._by_ua.clear()
            self._defs.clear()
            log.info("OPC UA server stopped")

    # -- address space ------------------------------------------------------------

    async def add(self, node: AddressNode, value: Any) -> None:
        if self._server is not None:
            await self._add(node, value)

    async def delete(self, node_id: str, subtree: Iterable[str]) -> None:
        """Remove a node; ``subtree`` lists the internal ids it takes with it."""
        if self._server is None or node_id not in self._nodes:
            return
        await self._server.delete_nodes([self._nodes[node_id]], recursive=True)
        for nid in [node_id, *subtree]:
            self._forget(nid)

    async def update(
        self,
        new: AddressNode,
        value: Any,
        recreate: Callable[[], list[tuple[AddressNode, Any]]],
    ) -> None:
        """Bring a node up to date with ``new``. ``recreate`` returns the node and its
        descendants with their values, when the node must be built again."""
        if self._server is None:
            return
        old = self._defs.get(new.id)
        if old is None:
            return
        if any(getattr(old, f) != getattr(new, f) for f in STRUCTURAL):
            subtree = recreate()
            await self.delete(new.id, [n.id for n, _ in subtree[1:]])
            for node, val in subtree:
                await self._add(node, val)
            return
        ua_node = self._nodes[new.id]
        if old.label != new.label:
            await ua_node.write_attribute(
                ua.AttributeIds.DisplayName, ua.DataValue(ua.Variant(ua.LocalizedText(new.label)))
            )
        if old.description != new.description:
            await ua_node.write_attribute(
                ua.AttributeIds.Description,
                ua.DataValue(ua.Variant(ua.LocalizedText(new.description))),
            )
        if new.node_class == "Variable":
            if old.access != new.access:
                await ua_node.set_writable(new.access == "RW")
            if old.unit != new.unit:
                await self._set_unit(ua_node, new)
            if (new.source, new.value) != (old.source, old.value) and new.source != "simulated":
                await self.write_value(new.id, value)
        self._defs[new.id] = new

    async def write_value(self, node_id: str, value: Any) -> None:
        """Set a variable's value from the server side (simulation, the UI)."""
        if self._server is None or node_id not in self._nodes:
            return
        node = self._defs[node_id]
        now = datetime.now(timezone.utc)
        await self._server.write_attribute_value(
            self._nodes[node_id].nodeid,
            ua.DataValue(
                ua_value(node, value),
                SourceTimestamp=cast(Any, now),
                ServerTimestamp=cast(Any, now),
            ),
        )

    async def _add(self, node: AddressNode, value: Any) -> None:
        assert self._server is not None
        parent = (
            self._nodes[node.parent_id]
            if node.parent_id is not None
            else self._server.nodes.objects
        )
        nid = node.ua_node_id
        qname = ua.QualifiedName(node.browse_name, nid.NamespaceIndex)
        if node.node_class == "Folder":
            ua_node = await parent.add_folder(nid, qname)
        elif node.node_class == "Object":
            ua_node = await parent.add_object(nid, qname)
        else:
            ua_node = await parent.add_variable(nid, qname, ua_value(node, value))
            if node.access == "RW":
                await ua_node.set_writable(True)
            if node.unit:
                await self._set_unit(ua_node, node)
        if node.label != node.browse_name:
            await ua_node.write_attribute(
                ua.AttributeIds.DisplayName, ua.DataValue(ua.Variant(ua.LocalizedText(node.label)))
            )
        if node.description:
            await ua_node.write_attribute(
                ua.AttributeIds.Description,
                ua.DataValue(ua.Variant(ua.LocalizedText(node.description))),
            )
        self._nodes[node.id] = ua_node
        self._by_ua[nid] = node.id
        self._defs[node.id] = node

    async def _set_unit(self, ua_node: Node, node: AddressNode) -> None:
        """The EngineeringUnits property (EUInformation), removed when the unit is empty."""
        assert self._server is not None
        prop_id = make_node_id(f"__eu:{node.node_id}", node.namespace)
        existing = self._server.get_node(prop_id)
        try:
            await existing.read_browse_name()
            await self._server.delete_nodes([existing])
        except ua.UaStatusCodeError:
            pass
        if not node.unit:
            return
        eu = ua.EUInformation(
            NamespaceUri=EU_NAMESPACE,
            UnitId=-1,
            DisplayName=ua.LocalizedText(node.unit),
            Description=ua.LocalizedText(node.unit),
        )
        await ua_node.add_property(prop_id, ua.QualifiedName("EngineeringUnits", 0), eu)

    def _forget(self, node_id: str) -> None:
        self._nodes.pop(node_id, None)
        node = self._defs.pop(node_id, None)
        if node is not None:
            self._by_ua.pop(node.ua_node_id, None)

    # -- clients ------------------------------------------------------------------

    async def _post_write(self, event: ServerItemCallback, _dispatcher: Any) -> None:
        if not event.is_external:
            return
        user = getattr(event.user, "name", None)
        when = iso(datetime.now(timezone.utc)) or ""
        results = event.response_params or []
        for i, item in enumerate(event.request_params.NodesToWrite):
            if item.AttributeId != ua.AttributeIds.Value:
                continue
            status = results[i] if i < len(results) else ua.StatusCode()
            raw = item.Value.Value.Value if item.Value and item.Value.Value else None
            ours = self._by_ua.get(item.NodeId)
            self._on_write(
                ClientWrite(
                    time=when,
                    node_id=item.NodeId.to_string(),
                    value=to_json(raw),
                    status=status_info(status.value),
                    user=user,
                    node=ours if status.is_good() else None,
                    raw_value=raw,
                )
            )

    def sessions(self) -> list[dict[str, Any]]:
        server = self._server
        if server is None or server.bserver is None:
            return []
        out = []
        alive = set()
        for proto in list(server.bserver.clients):
            session = proto.processor.session if proto.processor else None
            if session is None:
                continue
            key = id(proto)
            alive.add(key)
            since = self._seen.setdefault(key, iso(datetime.now(timezone.utc)) or "")
            peer = proto.peer_name
            out.append(
                {
                    "session_id": session.session_id.to_string(),
                    "client": f"{peer[0]}:{peer[1]}" if isinstance(peer, tuple) else str(peer),
                    "user": getattr(session.user, "name", None),
                    "state": session.state.name,
                    "connected_at": since,
                }
            )
        for key in set(self._seen) - alive:
            del self._seen[key]
        return out


def describe_start_error(exc: BaseException, config: ServerConfig) -> str:
    if isinstance(exc, OSError):
        if exc.errno in (98, 48, 10048) or "address already in use" in str(exc).lower():
            return f"port {config.port} is already in use on {config.host}"
        if exc.errno in (99, 49, 10049):
            return f"{config.host} is not an address of this machine"
        return f"cannot listen on {config.host}:{config.port}: {exc.strerror or exc}"
    return f"{type(exc).__name__}: {exc}"
