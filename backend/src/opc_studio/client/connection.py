"""One connection to an OPC UA server (asyncua ``Client``) and its monitored items.

Monitored items with the same sampling interval share a subscription whose
publishing interval is that sampling interval. asyncua reconnects by itself after a
loss and recreates the subscriptions; the state is polled by the manager.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from asyncua import Client, Node, ua
from asyncua.common.subscription import DataChangeNotif, Subscription
from asyncua.common.ua_utils import data_type_to_variant_type

from ..datatypes import (
    access_level_names,
    coerce_any,
    iso,
    node_class_name,
    status_info,
    to_json,
)
from ..models.client import ConnectionProfile, MonitoredItemConfig

log = logging.getLogger(__name__)

# Attributes read for the attribute panel, in the order they are shown.
ATTRIBUTES: list[ua.AttributeIds] = [
    ua.AttributeIds.NodeId,
    ua.AttributeIds.NodeClass,
    ua.AttributeIds.BrowseName,
    ua.AttributeIds.DisplayName,
    ua.AttributeIds.Description,
    ua.AttributeIds.Value,
    ua.AttributeIds.DataType,
    ua.AttributeIds.ValueRank,
    ua.AttributeIds.ArrayDimensions,
    ua.AttributeIds.AccessLevel,
    ua.AttributeIds.UserAccessLevel,
    ua.AttributeIds.MinimumSamplingInterval,
    ua.AttributeIds.Historizing,
    ua.AttributeIds.EventNotifier,
    ua.AttributeIds.IsAbstract,
    ua.AttributeIds.Symmetric,
    ua.AttributeIds.InverseName,
    ua.AttributeIds.ContainsNoLoops,
    ua.AttributeIds.Executable,
    ua.AttributeIds.UserExecutable,
    ua.AttributeIds.WriteMask,
    ua.AttributeIds.UserWriteMask,
]
EXPANDABLE = {
    ua.NodeClass.Object,
    ua.NodeClass.Variable,
    ua.NodeClass.View,
    ua.NodeClass.ObjectType,
    ua.NodeClass.VariableType,
    ua.NodeClass.ReferenceType,
    ua.NodeClass.DataType,
}


class ClientError(Exception):
    """A failed operation, with the StatusCode name when the server sent one."""

    def __init__(self, message: str, status: str | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class ItemState:
    config: MonitoredItemConfig
    value: Any = None
    status: dict[str, Any] = field(
        default_factory=lambda: status_info(ua.StatusCodes.BadWaitingForInitialData)
    )
    source_ts: str | None = None
    server_ts: str | None = None
    data_type: str | None = None
    # asyncua's client handle: unlike the server handle it survives a reconnection.
    handle: int | None = None
    # Time of the last notification (Unix seconds), for the trend chart.
    t: float | None = None

    def view(self) -> dict[str, Any]:
        return {
            "id": self.config.id,
            "connection_id": self.config.connection_id,
            "node_id": self.config.node_id,
            "display_name": self.config.display_name,
            "sampling_interval_ms": self.config.sampling_interval_ms,
            "data_type": self.data_type,
            "value": self.value,
            "status": self.status,
            "source_timestamp": self.source_ts,
            "server_timestamp": self.server_ts,
            "t": self.t,
        }


class _Handler:
    def __init__(self, conn: ClientConnection) -> None:
        self._conn = conn
        self.items: dict[int, str] = {}  # client handle -> item id
        # The first value can arrive before subscribe_data_change returns the handle.
        self.early: dict[int, ua.DataValue] = {}

    def datachange_notification(self, node: Node, val: Any, data: DataChangeNotif) -> None:
        handle = data.monitored_item.ClientHandle
        item_id = self.items.get(handle)
        if item_id is not None:
            self._conn._on_value(item_id, data.monitored_item.Value)
        else:
            self.early[handle] = data.monitored_item.Value

    def bind(self, handle: int, item_id: str) -> None:
        self.items[handle] = item_id
        early = self.early.pop(handle, None)
        if early is not None:
            self._conn._on_value(item_id, early)

    def status_change_notification(self, status: ua.StatusChangeNotification) -> None:
        log.info("%s: subscription status %s", self._conn.profile.name, status.Status)


def _err(exc: BaseException) -> ClientError:
    if isinstance(exc, ClientError):
        return exc
    if isinstance(exc, ua.UaStatusCodeError):
        info = status_info(exc.code)
        return ClientError(f"{info['name']}: {info['doc']}".rstrip(": "), info["name"])
    if isinstance(exc, asyncio.TimeoutError | TimeoutError):
        return ClientError("the server did not answer in time", "BadTimeout")
    if isinstance(exc, ConnectionError | OSError):
        return ClientError(f"no connection: {exc}", "BadNotConnected")
    return ClientError(f"{type(exc).__name__}: {exc}")


def parse_node(text: str) -> ua.NodeId:
    try:
        return ua.NodeId.from_string(text.strip())
    except Exception:
        raise ClientError(f"{text!r} is not a valid NodeId", "BadNodeIdInvalid") from None


class ClientConnection:
    def __init__(
        self,
        profile: ConnectionProfile,
        on_item: Callable[[ItemState], None],
    ) -> None:
        self.profile = profile
        self._on_item = on_item
        self.client: Client | None = None
        self.state = "disconnected"
        self.error: str | None = None
        self.items: dict[str, ItemState] = {}
        self._subs: dict[int, tuple[Subscription, _Handler]] = {}
        self._type_names: dict[ua.NodeId, str] = {}

    # -- connection -----------------------------------------------------------------

    async def connect(self) -> None:
        if self.client is not None:
            return
        self.state, self.error = "connecting", None
        client = Client(self.profile.endpoint_url, timeout=self.profile.timeout_s)
        client.name = client.description = "opc-studio"
        client.application_uri = "urn:electrolabopen:opc-studio:client"
        client.product_uri = "https://github.com/electrolabopen/opc-studio"
        # The default of asyncua's server; most servers accept it unchanged.
        client.session_timeout = 600_000
        if self.profile.auth == "username":
            client.set_user(self.profile.username)
            client.set_password(self.profile.password)
        try:
            await client.connect(auto_reconnect=True, reconnect_max_delay=10)
        except BaseException as exc:
            self.state, self.error = "error", str(_err(exc))
            raise _err(exc) from exc
        self.client = client
        self.state = "connected"
        for item in list(self.items.values()):
            await self._monitor(item)

    async def disconnect(self) -> None:
        client, self.client = self.client, None
        self._subs.clear()
        for item in self.items.values():
            item.handle = None
            self._set_status(item, ua.StatusCodes.BadNotConnected)
        self.state = "disconnected"
        if client is not None:
            try:
                await asyncio.wait_for(client.disconnect(), self.profile.timeout_s + 2)
            except Exception as exc:  # the server may already be gone
                log.debug("disconnect from %s: %s", self.profile.endpoint_url, exc)

    def poll_state(self) -> bool:
        """Refresh ``state`` from asyncua's; True when it changed."""
        if self.client is None:
            return False
        new = {"connected": "connected", "reconnecting": "reconnecting"}.get(
            self.client.state.value, "connecting"
        )
        if new == self.state:
            return False
        self.state = new
        if new == "reconnecting":
            self.error = "connection lost, reconnecting"
            for item in self.items.values():
                self._set_status(item, ua.StatusCodes.BadNoCommunication)
        elif new == "connected":
            self.error = None
        return True

    def _require(self) -> Client:
        if self.client is None:
            raise ClientError("not connected", "BadNotConnected")
        return self.client

    def view(self) -> dict[str, Any]:
        return {"id": self.profile.id, "state": self.state, "error": self.error}

    # -- browse, read, write ----------------------------------------------------------

    async def browse(self, node_id: str) -> list[dict[str, Any]]:
        client = self._require()
        try:
            node = client.get_node(parse_node(node_id))
            refs = await node.get_children_descriptions()
            variables = [r.NodeId for r in refs if r.NodeClass == ua.NodeClass.Variable]
            types = await self._read_many(variables, ua.AttributeIds.DataType)
            names = await self._type_names_of([t for t in types if isinstance(t, ua.NodeId)])
        except Exception as exc:
            raise _err(exc) from exc
        type_of = {
            nid: names.get(t)
            for nid, t in zip(variables, types, strict=True)
            if isinstance(t, ua.NodeId)
        }
        return [
            {
                "node_id": r.NodeId.to_string(),
                "browse_name": r.BrowseName.to_string(),
                "display_name": r.DisplayName.Text or r.BrowseName.Name,
                "node_class": node_class_name(r.NodeClass),
                "data_type": type_of.get(r.NodeId),
                "expandable": r.NodeClass in EXPANDABLE,
            }
            for r in refs
        ]

    async def read_attributes(self, node_id: str) -> list[dict[str, Any]]:
        client = self._require()
        nid = parse_node(node_id)
        params = ua.ReadParameters()
        for attr in ATTRIBUTES:
            rv = ua.ReadValueId()
            rv.NodeId = nid
            rv.AttributeId = attr
            params.NodesToRead.append(rv)
        try:
            results = await client.uaclient.read(params)
        except Exception as exc:
            raise _err(exc) from exc
        if (
            results
            and results[0].StatusCode
            and results[0].StatusCode.value == ua.StatusCodes.BadNodeIdUnknown
        ):
            raise ClientError(f"{node_id}: BadNodeIdUnknown", "BadNodeIdUnknown")
        out: list[dict[str, Any]] = []
        for attr, dv in zip(ATTRIBUTES, results, strict=True):
            code = dv.StatusCode.value if dv.StatusCode else 0
            if code == ua.StatusCodes.BadAttributeIdInvalid:
                continue
            raw = dv.Value.Value if dv.Value is not None else None
            text = await self._attribute_text(attr, raw) if code >> 30 == 0 else None
            row: dict[str, Any] = {
                "attribute": attr.name,
                "value": text if text is not None else to_json(raw),
                "status": status_info(code),
            }
            if attr == ua.AttributeIds.Value:
                row["source_timestamp"] = iso(dv.SourceTimestamp)
                row["server_timestamp"] = iso(dv.ServerTimestamp)
            out.append(row)
        return out

    async def _attribute_text(self, attr: ua.AttributeIds, raw: Any) -> Any:
        if attr == ua.AttributeIds.NodeClass:
            return node_class_name(raw)
        if attr == ua.AttributeIds.DataType and isinstance(raw, ua.NodeId):
            names = await self._type_names_of([raw])
            return f"{names.get(raw, '?')} ({raw.to_string()})"
        if attr in (ua.AttributeIds.AccessLevel, ua.AttributeIds.UserAccessLevel) and isinstance(
            raw, int
        ):
            return ", ".join(access_level_names(raw)) or "None"
        if attr == ua.AttributeIds.ValueRank and isinstance(raw, int):
            ranks = {-3: "ScalarOrOneDimension", -2: "Any", -1: "Scalar", 0: "OneOrMoreDimensions"}
            return f"{raw} ({ranks.get(raw, f'{raw} dimension(s)')})"
        return None

    async def write(self, node_id: str, value: Any) -> dict[str, Any]:
        """Write the Value attribute, with the value validated against the node's
        DataType and ValueRank first. Returns the StatusCode."""
        client = self._require()
        node = client.get_node(parse_node(node_id))
        try:
            dtype, rank = await self._read_many(
                [node.nodeid, node.nodeid], ua.AttributeIds.DataType, ua.AttributeIds.ValueRank
            )
        except Exception as exc:
            raise _err(exc) from exc
        if not isinstance(dtype, ua.NodeId):
            raise ClientError(
                "the node has no DataType: it is not a variable", "BadNodeClassInvalid"
            )
        try:
            vtype = await data_type_to_variant_type(client.get_node(dtype))
        except Exception as exc:
            raise _err(exc) from exc
        if vtype in (ua.VariantType.Variant, ua.VariantType.ExtensionObject):
            raise ClientError(f"writing values of DataType {dtype.to_string()} is not supported")
        array = isinstance(rank, int) and rank >= 0
        try:
            coerced = coerce_any(value, vtype, array)
        except ValueError as exc:
            raise ClientError(str(exc), "BadTypeMismatch") from None
        params = ua.WriteParameters()
        wv = ua.WriteValue()
        wv.NodeId = node.nodeid
        wv.AttributeId = ua.AttributeIds.Value
        wv.Value = ua.DataValue(ua.Variant(coerced, vtype, is_array=array))
        params.NodesToWrite = [wv]
        try:
            (result,) = await client.uaclient.write(params)
        except Exception as exc:
            raise _err(exc) from exc
        return status_info(result.value)

    async def _read_many(self, nodes: list[ua.NodeId], *attrs: ua.AttributeIds) -> list[Any]:
        """One Read request; values of failed reads are None. With several attributes,
        ``nodes[i]`` is read with ``attrs[i]``; with one, every node with it."""
        if not nodes:
            return []
        client = self._require()
        params = ua.ReadParameters()
        for i, nid in enumerate(nodes):
            rv = ua.ReadValueId()
            rv.NodeId = nid
            rv.AttributeId = attrs[i] if len(attrs) > 1 else attrs[0]
            params.NodesToRead.append(rv)
        results = await client.uaclient.read(params)
        return [
            dv.Value.Value
            if dv.Value is not None and (not dv.StatusCode or dv.StatusCode.is_good())
            else None
            for dv in results
        ]

    async def _type_names_of(self, types: list[ua.NodeId]) -> dict[ua.NodeId, str]:
        unknown = []
        for t in set(types):
            if t in self._type_names:
                continue
            if (
                t.NamespaceIndex == 0
                and isinstance(t.Identifier, int)
                and t.Identifier in ua.ObjectIdNames
            ):
                self._type_names[t] = ua.ObjectIdNames[t.Identifier]
            else:
                unknown.append(t)
        if unknown:
            names = await self._read_many(unknown, ua.AttributeIds.BrowseName)
            for t, name in zip(unknown, names, strict=True):
                self._type_names[t] = (
                    name.Name if isinstance(name, ua.QualifiedName) else t.to_string()
                )
        return {t: self._type_names[t] for t in types if t in self._type_names}

    # -- monitored items --------------------------------------------------------------

    async def add_item(self, config: MonitoredItemConfig) -> ItemState:
        item = ItemState(config)
        self.items[config.id] = item
        if self.client is None:
            self._set_status(item, ua.StatusCodes.BadNotConnected)
        else:
            await self._monitor(item)
        return item

    async def remove_item(self, item_id: str) -> None:
        item = self.items.pop(item_id, None)
        if item is None or item.handle is None or self.client is None:
            return
        entry = self._subs.get(item.config.sampling_interval_ms)
        if entry is None:
            return
        sub, handler = entry
        # Subscription keeps its items by client handle (private, asyncua < 3).
        data = sub._monitored_items.get(item.handle)
        if data is not None and data.server_handle is not None:
            try:
                await sub.unsubscribe(data.server_handle)
            except Exception as exc:
                log.debug("unsubscribe %s: %s", item.config.node_id, exc)
        handler.items.pop(item.handle, None)
        if not handler.items:
            self._subs.pop(item.config.sampling_interval_ms, None)
            try:
                await sub.delete()
            except Exception as exc:
                log.debug("delete subscription: %s", exc)

    async def _monitor(self, item: ItemState) -> None:
        client = self._require()
        item.handle = None
        try:
            nid = parse_node(item.config.node_id)
            interval = item.config.sampling_interval_ms
            if interval not in self._subs:
                handler = _Handler(self)
                sub = await client.create_subscription(max(interval, 50), handler)
                self._subs[interval] = (sub, handler)
            sub, handler = self._subs[interval]
            node = client.get_node(nid)
            (dtype,) = await self._read_many([nid], ua.AttributeIds.DataType)
            if isinstance(dtype, ua.NodeId):
                item.data_type = (await self._type_names_of([dtype])).get(dtype)
            handle = await sub.subscribe_data_change(node, sampling_interval=ua.Double(interval))
        except Exception as exc:
            err = _err(exc)
            code = getattr(ua.StatusCodes, err.status or "", ua.StatusCodes.Bad)
            self._set_status(item, code)
            log.info("%s: cannot monitor %s: %s", self.profile.name, item.config.node_id, err)
            return
        # The client handle of the new item (Subscription keeps them, asyncua < 3).
        for client_handle, data in sub._monitored_items.items():
            if data.server_handle == handle:
                item.handle = client_handle
                handler.bind(client_handle, item.config.id)

    def _on_value(self, item_id: str, dv: ua.DataValue) -> None:
        item = self.items.get(item_id)
        if item is None:
            return
        item.value = to_json(dv.Value.Value if dv.Value is not None else None)
        item.status = status_info(dv.StatusCode.value if dv.StatusCode else 0)
        item.source_ts = iso(dv.SourceTimestamp)
        item.server_ts = iso(dv.ServerTimestamp)
        item.t = datetime.now(timezone.utc).timestamp()
        self._on_item(item)

    def _set_status(self, item: ItemState, code: int) -> None:
        item.status = status_info(code)
        item.t = datetime.now(timezone.utc).timestamp()
        self._on_item(item)


async def discover(url: str, timeout_s: float = 4.0) -> list[dict[str, Any]]:
    """GetEndpoints of a server, without creating a session."""
    client = Client(url, timeout=timeout_s)
    try:
        endpoints = await asyncio.wait_for(client.connect_and_get_server_endpoints(), timeout_s + 2)
    except Exception as exc:
        raise _err(exc) from exc
    return [
        {
            "endpoint_url": e.EndpointUrl,
            "security_mode": e.SecurityMode.name.rstrip("_"),
            "security_policy": (e.SecurityPolicyUri or "").rsplit("#", 1)[-1],
            "security_level": e.SecurityLevel,
            "user_tokens": [t.TokenType.name for t in e.UserIdentityTokens],
            "server_name": e.Server.ApplicationName.Text if e.Server else None,
            "application_uri": e.Server.ApplicationUri if e.Server else None,
            "supported": e.SecurityMode == ua.MessageSecurityMode.None_,
        }
        for e in endpoints
    ]
