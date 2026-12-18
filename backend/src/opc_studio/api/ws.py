"""WebSocket push channel (/api/ws).

Server -> client messages (JSON objects with a ``type``):

- ``snapshot``: the whole state (server status and settings, address space, values,
  writes, log, client profiles, connections and monitored items). Sent on connect.
- ``server``: status of the OPC UA server and its sessions.
- ``nodes``: the address space, after a change.
- ``values``: new values of server variables (only the ones that changed), batched.
- ``write``: a write received from an OPC UA client.
- ``log``: one entry of the event log.
- ``profiles``: the connection profiles, after a change.
- ``connection``: state of one client connection.
- ``item_list``: the monitored items, after one is added, changed or removed.
- ``items``: new values and StatusCodes of monitored items, batched.

Client -> server: ``{"type": "auth", "token": "..."}`` must be the first message when
the server has a token. The token is not sent in the URL so it does not end up in
access logs.
"""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from ..config import Settings, get_settings
from ..studio import Studio

AUTH_TIMEOUT_S = 5.0

Message = dict[str, Any]


class Client:
    def __init__(self, maxsize: int = 2000) -> None:
        self.queue: asyncio.Queue[Message] = asyncio.Queue(maxsize=maxsize)

    def offer(self, message: Message) -> None:
        """Queue a message; a client that cannot keep up loses the oldest ones."""
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            with contextlib.suppress(asyncio.QueueEmpty):
                self.queue.get_nowait()
            self.queue.put_nowait(message)


class Hub:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.clients: set[Client] = set()
        self._unsubscribe = studio.subscribe(self._publish)

    def close(self) -> None:
        self._unsubscribe()

    def _publish(self, message: Message) -> None:
        for client in self.clients:
            client.offer(message)


router = APIRouter(prefix="/api")


async def _authenticate(websocket: WebSocket, settings: Settings) -> bool:
    if not settings.token:
        return True
    try:
        message = await asyncio.wait_for(websocket.receive_json(), AUTH_TIMEOUT_S)
    except (asyncio.TimeoutError, ValueError, WebSocketDisconnect):
        return False
    token = message.get("token") if isinstance(message, dict) else None
    return (
        isinstance(message, dict)
        and message.get("type") == "auth"
        and isinstance(token, str)
        and secrets.compare_digest(token.encode(), settings.token.encode())
    )


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket, settings: Annotated[Settings, Depends(get_settings)]
) -> None:
    hub: Hub = websocket.app.state.hub
    await websocket.accept()
    if not await _authenticate(websocket, settings):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="invalid token")
        return

    client = Client()
    client.offer(hub.studio.snapshot())
    hub.clients.add(client)

    async def sender() -> None:
        while True:
            await websocket.send_json(await client.queue.get())

    send_task = asyncio.create_task(sender())
    try:
        while True:
            await websocket.receive_json()  # nothing to receive after auth; detect close
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        hub.clients.discard(client)
        send_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await send_task
