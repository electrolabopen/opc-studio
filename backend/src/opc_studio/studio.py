"""The application core: the edited address space and the OPC UA server built from it,
the value simulation, the client connections and their monitored items, and the event
stream the WebSocket forwards to the browser.

Everything runs on one event loop. Changes to the address space are serialized with
a lock, so the running server always follows the edited model in order.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from .client.connection import ClientConnection, ClientError, ItemState, discover
from .datatypes import coerce, iso, variant_type
from .models.addressspace import AddressNode, check_tree, to_stored
from .models.client import ConnectionProfile, MonitoredItemConfig
from .models.server import ServerConfig
from .models.workspace import (
    AddressSpaceExport,
    ClientSection,
    ServerSection,
    Workspace,
    check_namespaces,
)
from .server.runtime import ClientWrite, OpcServer
from .sim.generators import Generator

log = logging.getLogger(__name__)

Event = dict[str, Any]
SIM_TICK_S = 0.1
FLUSH_S = 0.2
STATE_POLL_S = 0.5
RETRY_CONNECT_S = 10.0
MAX_WRITES = 500
MAX_LOG = 500


class StudioError(Exception):
    """A request that cannot be done; ``status`` is the HTTP status for the API."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


class NotFound(StudioError):
    def __init__(self, message: str) -> None:
        super().__init__(message, 404)


def now_iso() -> str:
    return iso(datetime.now(timezone.utc)) or ""


class Studio:
    def __init__(self, workspace: Workspace | None = None) -> None:
        ws = workspace or Workspace()
        self.config: ServerConfig = ws.server.config
        self.nodes: list[AddressNode] = list(ws.server.nodes)
        self.values: dict[str, Any] = {
            n.id: n.value for n in self.nodes if n.node_class == "Variable"
        }
        self.server = OpcServer(on_write=self._on_client_write)
        self.writes: deque[ClientWrite] = deque(maxlen=MAX_WRITES)
        self.log: deque[Event] = deque(maxlen=MAX_LOG)
        self.profiles: dict[str, ConnectionProfile] = {p.id: p for p in ws.client.profiles}
        self.autoconnect: set[str] = set(ws.client.autoconnect)
        self.connections: dict[str, ClientConnection] = {
            p.id: ClientConnection(p, self._on_item) for p in ws.client.profiles
        }
        self._items: list[MonitoredItemConfig] = list(ws.client.items)
        self._gens: dict[str, Generator] = {}
        self._t0 = time.monotonic()
        self._lock = asyncio.Lock()
        self._listeners: list[Callable[[Event], None]] = []
        self._change_listeners: list[Callable[[], None]] = []
        self._dirty_values: set[str] = set()
        self._dirty_items: dict[str, ItemState] = {}
        self._sessions: list[dict[str, Any]] = []
        self._tasks: list[asyncio.Task[None]] = []
        self._connecting: dict[str, asyncio.Task[None]] = {}
        for node in self.nodes:
            self._start_sim(node)

    # -- lifecycle ----------------------------------------------------------------------

    async def start(self) -> None:
        """Create the monitored items, start the server and the saved connections."""
        for item in self._items:
            await self.connections[item.connection_id].add_item(item)
        self._tasks = [
            asyncio.create_task(self._sim_loop(), name="sim"),
            asyncio.create_task(self._flush_loop(), name="flush"),
            asyncio.create_task(self._state_loop(), name="state"),
        ]
        if self.config.autostart:
            with contextlib.suppress(StudioError):
                await self.start_server(remember=False)
        for profile_id in list(self.autoconnect):
            self._connect_in_background(profile_id)

    async def close(self) -> None:
        for task in [*self._tasks, *self._connecting.values()]:
            task.cancel()
        for task in [*self._tasks, *self._connecting.values()]:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        for conn in self.connections.values():
            await conn.disconnect()
        await self.server.stop()

    def subscribe(self, listener: Callable[[Event], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def subscribe_changes(self, listener: Callable[[], None]) -> None:
        """Called after every change that must be saved."""
        self._change_listeners.append(listener)

    def _emit(self, event: Event) -> None:
        for listener in list(self._listeners):
            try:
                listener(event)
            except Exception:  # pragma: no cover - a listener must not break the core
                log.exception("event listener failed")

    def _changed(self) -> None:
        for listener in self._change_listeners:
            listener()

    def log_event(self, source: str, level: str, message: str) -> None:
        entry = {"time": now_iso(), "source": source, "level": level, "message": message}
        self.log.append(entry)
        getattr(log, "warning" if level == "warn" else level)("%s: %s", source, message)
        self._emit({"type": "log", "data": entry})

    def export_workspace(self) -> Workspace:
        return Workspace(
            server=ServerSection(config=self.config, nodes=self.nodes),
            client=ClientSection(
                profiles=list(self.profiles.values()),
                items=self._items,
                autoconnect=sorted(self.autoconnect),
            ),
        )

    # -- server ---------------------------------------------------------------------------

    def server_view(self) -> dict[str, Any]:
        running = self.server.running
        active = self.server.config
        return {
            "running": running,
            "endpoint": (active or self.config).endpoint,
            "started_at": self.server.started_at,
            "error": self.server.error,
            "sessions": self._sessions if running else [],
            "restart_required": running and active is not None and _differs(active, self.config),
        }

    async def start_server(self, remember: bool = True) -> None:
        async with self._lock:
            if self.server.running:
                return
            try:
                await self.server.start(self.config, self.nodes, self.values)
            except RuntimeError as exc:
                self.log_event("server", "error", f"cannot start: {exc}")
                self._emit({"type": "server", "data": self.server_view()})
                raise StudioError(str(exc)) from None
            if remember and not self.config.autostart:
                self.config = self.config.model_copy(update={"autostart": True})
                self._changed()
        self.log_event("server", "info", f"started on {self.config.endpoint}")
        self._emit({"type": "server", "data": self.server_view()})

    async def stop_server(self, remember: bool = True) -> None:
        async with self._lock:
            was = self.server.running
            await self.server.stop()
            self._sessions = []
            if remember and self.config.autostart:
                self.config = self.config.model_copy(update={"autostart": False})
                self._changed()
        if was:
            self.log_event("server", "info", "stopped")
        self._emit({"type": "server", "data": self.server_view()})

    async def restart_server(self) -> None:
        await self.stop_server(remember=False)
        await self.start_server()

    def update_config(self, config: ServerConfig) -> ServerConfig:
        # An empty password keeps the saved one (the UI never sees it).
        old = {u.username: u.password for u in self.config.users}
        users = [
            u
            if u.password or u.username not in old
            else u.model_copy(update={"password": old[u.username]})
            for u in config.users
        ]
        config = ServerConfig.model_validate(
            {
                **config.model_dump(),
                "users": [u.model_dump() for u in users],
                "autostart": self.config.autostart,
            }
        )
        try:
            check_namespaces(self.nodes, config)
        except ValueError as exc:
            raise StudioError(str(exc), 422) from None
        self.config = config
        self._changed()
        self._emit({"type": "server", "data": self.server_view()})
        return config

    def _on_client_write(self, write: ClientWrite) -> None:
        self.writes.append(write)
        if write.node is not None:
            node = self._find(write.node)
            if node is not None and node.data_type is not None:
                try:
                    value = to_stored(coerce(write.raw_value, variant_type(node.data_type)))
                except ValueError:
                    value = write.value
                self.values[node.id] = value
                self._dirty_values.add(node.id)
                if node.source != "simulated":
                    node.value = value
                    self._changed()
        self._emit({"type": "write", "data": write_view(write)})

    # -- address space --------------------------------------------------------------------

    def _find(self, node_id: str) -> AddressNode | None:
        return next((n for n in self.nodes if n.id == node_id), None)

    def get_node(self, node_id: str) -> AddressNode:
        node = self._find(node_id)
        if node is None:
            raise NotFound(f"node {node_id} does not exist")
        return node

    def subtree(self, node_id: str) -> list[AddressNode]:
        """The node and its descendants, parents first."""
        ids = {node_id}
        out = []
        for node in self.nodes:
            if node.id in ids or node.parent_id in ids:
                ids.add(node.id)
                out.append(node)
        return out

    def _check(self, nodes: list[AddressNode]) -> None:
        try:
            check_tree(nodes)
            check_namespaces(nodes, self.config)
        except ValueError as exc:
            raise StudioError(str(exc), 422) from None

    def _nodes_changed(self) -> None:
        self._emit({"type": "nodes", "nodes": [n.model_dump(mode="json") for n in self.nodes]})
        self._changed()

    async def add_node(self, node: AddressNode) -> AddressNode:
        async with self._lock:
            if self._find(node.id) is not None:
                raise StudioError(f"node {node.id} already exists")
            self._check([*self.nodes, node])
            self.nodes.append(node)
            if node.node_class == "Variable":
                self.values[node.id] = node.value
            await self._apply(lambda: self.server.add(node, self.values.get(node.id)))
            self._start_sim(node)
        self._nodes_changed()
        return node

    async def update_node(self, node_id: str, new: AddressNode) -> AddressNode:
        async with self._lock:
            old = self.get_node(node_id)
            new = new.model_copy(update={"id": node_id, "parent_id": old.parent_id})
            has_children = any(n.parent_id == node_id for n in self.nodes)
            if new.node_class == "Variable" and has_children:
                raise StudioError("a node with children cannot become a variable", 422)
            index = self.nodes.index(old)
            candidate = [*self.nodes[:index], new, *self.nodes[index + 1 :]]
            self._check(candidate)
            self.nodes = candidate
            if new.node_class == "Variable":
                if (
                    new.source != "simulated"
                    or old.source != "simulated"
                    or new.data_type != old.data_type
                ):
                    self.values[node_id] = new.value
            else:
                self.values.pop(node_id, None)
            await self._apply(
                lambda: self.server.update(
                    new,
                    self.values.get(node_id),
                    lambda: [(n, self.values.get(n.id)) for n in self.subtree(node_id)],
                )
            )
            self._start_sim(new)
            self._dirty_values.add(node_id)
        self._nodes_changed()
        return new

    async def delete_node(self, node_id: str) -> None:
        async with self._lock:
            removed = self.subtree(self.get_node(node_id).id)
            ids = {n.id for n in removed}
            self.nodes = [n for n in self.nodes if n.id not in ids]
            for nid in ids:
                self.values.pop(nid, None)
                self._gens.pop(nid, None)
            await self._apply(lambda: self.server.delete(node_id, [n.id for n in removed[1:]]))
        self._nodes_changed()

    async def set_value(self, node_id: str, raw: Any) -> Any:
        """Set a variable's value from the UI (a simulated one only until its next update)."""
        async with self._lock:
            node = self.get_node(node_id)
            if node.data_type is None:
                raise StudioError("only variables have a value", 422)
            try:
                value = to_stored(coerce(raw, variant_type(node.data_type)))
            except ValueError as exc:
                raise StudioError(str(exc), 422) from None
            self.values[node_id] = value
            if node.source != "simulated":
                node.value = value
                self._changed()
            await self._apply(lambda: self.server.write_value(node_id, value))
            self._dirty_values.add(node_id)
        return value

    async def _apply(self, op: Callable[[], Any]) -> None:
        """Apply a change to the running server; on failure, rebuild it from the model."""
        try:
            await op()
        except Exception as exc:
            log.exception("could not apply the change to the running server")
            self.log_event("server", "warn", f"rebuilding the address space after an error: {exc}")
            await self.server.stop()
            try:
                await self.server.start(self.config, self.nodes, self.values)
            except RuntimeError as err:
                self.log_event("server", "error", f"cannot restart: {err}")
            self._emit({"type": "server", "data": self.server_view()})

    def export_address_space(self) -> AddressSpaceExport:
        return AddressSpaceExport(namespaces=self.config.namespaces, nodes=self.nodes)

    async def import_address_space(self, data: AddressSpaceExport) -> int:
        """Replace the address space (and the namespace list) with ``data``."""
        try:
            config = self.config.model_copy(update={"namespaces": data.namespaces})
            check_namespaces(data.nodes, config)
        except ValueError as exc:
            raise StudioError(str(exc), 422) from None
        running = self.server.running
        await self.stop_server(remember=False)
        async with self._lock:
            self.config = config
            self.nodes = list(data.nodes)
            self.values = {n.id: n.value for n in self.nodes if n.node_class == "Variable"}
            self._gens.clear()
            for node in self.nodes:
                self._start_sim(node)
        self._nodes_changed()
        self.log_event("server", "info", f"address space imported ({len(self.nodes)} nodes)")
        if running:
            await self.start_server(remember=False)
        return len(self.nodes)

    # -- simulation -------------------------------------------------------------------------

    def _start_sim(self, node: AddressNode) -> None:
        if node.source == "simulated" and node.sim is not None and node.data_type is not None:
            self._gens[node.id] = Generator(node.sim, node.data_type)
        else:
            self._gens.pop(node.id, None)

    def step_simulation(self, now: float | None = None) -> list[str]:
        """Advance the simulated variables that are due; returns their ids."""
        t = (time.monotonic() if now is None else now) - self._t0
        due = []
        for node_id, gen in list(self._gens.items()):
            if gen.due(t):
                self.values[node_id] = gen.sample(t)
                due.append(node_id)
        return due

    async def _sim_loop(self) -> None:
        while True:
            await asyncio.sleep(SIM_TICK_S)
            due = self.step_simulation()
            if not due:
                continue
            self._dirty_values.update(due)
            if self.server.running:
                for node_id in due:
                    try:
                        await self.server.write_value(node_id, self.values[node_id])
                    except Exception as exc:  # pragma: no cover - logged, keep simulating
                        log.debug("simulated write %s: %s", node_id, exc)

    # -- event batching -----------------------------------------------------------------------

    async def _flush_loop(self) -> None:
        while True:
            await asyncio.sleep(FLUSH_S)
            self.flush()

    def flush(self) -> None:
        if self._dirty_values:
            ids, self._dirty_values = self._dirty_values, set()
            values = {i: self.values[i] for i in ids if i in self.values}
            if values:
                self._emit({"type": "values", "values": values})
        if self._dirty_items:
            items, self._dirty_items = self._dirty_items, {}
            self._emit({"type": "items", "items": [i.view() for i in items.values()]})

    async def _state_loop(self) -> None:
        tick = 0
        while True:
            await asyncio.sleep(STATE_POLL_S)
            tick += 1
            for conn in self.connections.values():
                previous = conn.state
                if conn.poll_state():
                    level = "warn" if conn.state == "reconnecting" else "info"
                    self.log_event(
                        "client", level, f"{conn.profile.name}: {previous} → {conn.state}"
                    )
                    self._emit({"type": "connection", "data": conn.view()})
            if tick % 2 == 0:
                sessions = self.server.sessions()
                if sessions != self._sessions:
                    self._sessions = sessions
                    self._emit({"type": "server", "data": self.server_view()})

    # -- client: profiles -----------------------------------------------------------------------

    def get_profile(self, profile_id: str) -> ConnectionProfile:
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise NotFound(f"connection {profile_id} does not exist")
        return profile

    def _profiles_changed(self) -> None:
        self._emit(
            {"type": "profiles", "profiles": [profile_view(p) for p in self.profiles.values()]}
        )
        self._changed()

    def create_profile(self, profile: ConnectionProfile) -> ConnectionProfile:
        if profile.id in self.profiles:
            raise StudioError(f"connection {profile.id} already exists")
        self.profiles[profile.id] = profile
        self.connections[profile.id] = ClientConnection(profile, self._on_item)
        self._profiles_changed()
        self._emit({"type": "connection", "data": self.connections[profile.id].view()})
        return profile

    async def update_profile(
        self, profile_id: str, profile: ConnectionProfile
    ) -> ConnectionProfile:
        old = self.get_profile(profile_id)
        update: dict[str, Any] = {"id": profile_id}
        if not profile.password and profile.auth == "username" and old.username == profile.username:
            update["password"] = old.password
        profile = profile.model_copy(update=update)
        conn = self.connections[profile_id]
        was_connected = conn.client is not None
        await conn.disconnect()
        conn.profile = profile
        self.profiles[profile_id] = profile
        self._profiles_changed()
        self._emit({"type": "connection", "data": conn.view()})
        if was_connected:
            with contextlib.suppress(StudioError):
                await self.connect(profile_id)
        return profile

    async def delete_profile(self, profile_id: str) -> None:
        self.get_profile(profile_id)
        self._cancel_connecting(profile_id)
        conn = self.connections.pop(profile_id)
        await conn.disconnect()
        del self.profiles[profile_id]
        self.autoconnect.discard(profile_id)
        self._items = [i for i in self._items if i.connection_id != profile_id]
        self._profiles_changed()
        self._emit({"type": "item_list", "items": self.item_views()})

    def local_profile(self) -> ConnectionProfile:
        """The profile that connects to this tool's own server, created on first use."""
        host = self.config.host
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"
        url = f"opc.tcp://{host}:{self.config.port}/"
        for profile in self.profiles.values():
            if profile.endpoint_url.rstrip("/") == url.rstrip("/"):
                return profile
        data: dict[str, Any] = {"name": "Local server", "endpoint_url": url}
        if "local" not in self.profiles:
            data["id"] = "local"
        if not self.config.allow_anonymous and self.config.users:
            user = self.config.users[0]
            data.update(auth="username", username=user.username, password=user.password)
        return self.create_profile(ConnectionProfile.model_validate(data))

    # -- client: connections ----------------------------------------------------------------------

    def get_connection(self, profile_id: str) -> ClientConnection:
        self.get_profile(profile_id)
        return self.connections[profile_id]

    async def connect(self, profile_id: str, remember: bool = True) -> None:
        conn = self.get_connection(profile_id)
        if remember:
            self._cancel_connecting(profile_id)
        self._emit({"type": "connection", "data": {**conn.view(), "state": "connecting"}})
        try:
            await conn.connect()
        except ClientError as exc:
            self.log_event("client", "error", f"{conn.profile.name}: {exc}")
            self._emit({"type": "connection", "data": conn.view()})
            raise StudioError(str(exc), 502) from None
        self.log_event(
            "client", "info", f"{conn.profile.name}: connected to {conn.profile.endpoint_url}"
        )
        self._emit({"type": "connection", "data": conn.view()})
        if remember and profile_id not in self.autoconnect:
            self.autoconnect.add(profile_id)
            self._changed()

    async def disconnect(self, profile_id: str) -> None:
        conn = self.get_connection(profile_id)
        self._cancel_connecting(profile_id)
        was = conn.client is not None
        await conn.disconnect()
        if was:
            self.log_event("client", "info", f"{conn.profile.name}: disconnected")
        self._emit({"type": "connection", "data": conn.view()})
        if profile_id in self.autoconnect:
            self.autoconnect.discard(profile_id)
            self._changed()

    def _connect_in_background(self, profile_id: str) -> None:
        """Connect a profile that was connected when the tool stopped, retrying until it
        works or the person disconnects it."""

        async def retry() -> None:
            while profile_id in self.autoconnect and profile_id in self.connections:
                try:
                    await self.connect(profile_id, remember=False)
                    return
                except StudioError:
                    await asyncio.sleep(RETRY_CONNECT_S)

        self._connecting[profile_id] = asyncio.create_task(retry(), name=f"connect-{profile_id}")
        self._connecting[profile_id].add_done_callback(
            lambda _t: self._connecting.pop(profile_id, None)
        )

    def _cancel_connecting(self, profile_id: str) -> None:
        task = self._connecting.pop(profile_id, None)
        if task is not None:
            task.cancel()

    async def discover(self, url: str) -> list[dict[str, Any]]:
        try:
            return await discover(url)
        except ClientError as exc:
            raise StudioError(str(exc), 502) from None

    # -- client: monitored items ------------------------------------------------------------------

    def item_views(self) -> list[dict[str, Any]]:
        return [
            self.connections[i.connection_id].items[i.id].view()
            for i in self._items
            if i.id in self.connections[i.connection_id].items
        ]

    def _on_item(self, item: ItemState) -> None:
        self._dirty_items[item.config.id] = item

    async def add_item(self, config: MonitoredItemConfig) -> dict[str, Any]:
        conn = self.get_connection(config.connection_id)
        if any(i.id == config.id for i in self._items):
            raise StudioError(f"monitored item {config.id} already exists")
        if any(
            i.connection_id == config.connection_id and i.node_id == config.node_id
            for i in self._items
        ):
            raise StudioError(f"{config.node_id} is already subscribed on this connection")
        self._items.append(config)
        item = await conn.add_item(config)
        self._emit({"type": "item_list", "items": self.item_views()})
        self._changed()
        return item.view()

    async def update_item(
        self, item_id: str, sampling_interval_ms: int, display_name: str | None
    ) -> dict[str, Any]:
        config = self._get_item(item_id)
        update: dict[str, Any] = {"sampling_interval_ms": sampling_interval_ms}
        if display_name is not None:
            update["display_name"] = display_name
        try:
            new = MonitoredItemConfig.model_validate({**config.model_dump(), **update})
        except ValidationError as exc:
            raise StudioError(str(exc), 422) from None
        conn = self.connections[config.connection_id]
        await conn.remove_item(item_id)
        self._items[self._items.index(config)] = new
        item = await conn.add_item(new)
        self._emit({"type": "item_list", "items": self.item_views()})
        self._changed()
        return item.view()

    async def delete_item(self, item_id: str) -> None:
        config = self._get_item(item_id)
        await self.connections[config.connection_id].remove_item(item_id)
        self._items.remove(config)
        self._dirty_items.pop(item_id, None)
        self._emit({"type": "item_list", "items": self.item_views()})
        self._changed()

    def _get_item(self, item_id: str) -> MonitoredItemConfig:
        config = next((i for i in self._items if i.id == item_id), None)
        if config is None:
            raise NotFound(f"monitored item {item_id} does not exist")
        return config

    def snapshot(self) -> Event:
        return {
            "type": "snapshot",
            "server": self.server_view(),
            "config": config_view(self.config),
            "nodes": [n.model_dump(mode="json") for n in self.nodes],
            "values": self.values,
            "writes": [write_view(w) for w in self.writes],
            "log": list(self.log),
            "profiles": [profile_view(p) for p in self.profiles.values()],
            "connections": [c.view() for c in self.connections.values()],
            "items": self.item_views(),
        }


def _differs(active: ServerConfig, saved: ServerConfig) -> bool:
    """Whether the running server is out of date. ``autostart`` only records whether it
    was running, so it never needs a restart."""
    return active.model_copy(update={"autostart": saved.autostart}) != saved


# -- views: what the API and the WebSocket send (no passwords) ------------------------------------


def config_view(config: ServerConfig) -> dict[str, Any]:
    data = config.model_dump(mode="json")
    data["users"] = [
        {"username": u.username, "has_password": bool(u.password)} for u in config.users
    ]
    data["endpoint"] = config.endpoint
    return data


def profile_view(profile: ConnectionProfile) -> dict[str, Any]:
    data = profile.model_dump(mode="json", exclude={"password"})
    data["has_password"] = bool(profile.password)
    return data


def write_view(write: ClientWrite) -> dict[str, Any]:
    return {
        "time": write.time,
        "node_id": write.node_id,
        "node": write.node,
        "value": write.value,
        "status": write.status,
        "user": write.user,
    }
