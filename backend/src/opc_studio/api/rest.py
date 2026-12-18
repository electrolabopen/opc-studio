"""REST API: the same one the browser UI uses. OpenAPI at /docs.

Every endpoint is ``async``: FastAPI runs plain functions in a thread pool, and the
studio (and its autosave timer) must only be touched from the event loop.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..client.connection import ClientError
from ..models.addressspace import AddressNode
from ..models.client import ConnectionProfile, MonitoredItemConfig, check_endpoint
from ..models.server import ServerConfig
from ..models.workspace import AddressSpaceExport
from ..studio import Studio, StudioError, config_view, profile_view, write_view
from .auth import require_token

router = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


def get_studio(request: Request) -> Studio:
    studio: Studio = request.app.state.studio
    return studio


StudioDep = Annotated[Studio, Depends(get_studio)]


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StudioError)
    async def _studio_error(_request: Request, exc: StudioError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)


# -- server -------------------------------------------------------------------------------


@router.get("/server")
async def get_server(studio: StudioDep) -> dict[str, Any]:
    return {**studio.server_view(), "config": config_view(studio.config)}


@router.put("/server/config")
async def put_server_config(config: ServerConfig, studio: StudioDep) -> dict[str, Any]:
    studio.update_config(config)
    return {**studio.server_view(), "config": config_view(studio.config)}


@router.post("/server/start")
async def start_server(studio: StudioDep) -> dict[str, Any]:
    await studio.start_server()
    return studio.server_view()


@router.post("/server/stop")
async def stop_server(studio: StudioDep) -> dict[str, Any]:
    await studio.stop_server()
    return studio.server_view()


@router.post("/server/restart")
async def restart_server(studio: StudioDep) -> dict[str, Any]:
    await studio.restart_server()
    return studio.server_view()


@router.get("/server/nodes")
async def list_nodes(studio: StudioDep) -> list[dict[str, Any]]:
    return [n.model_dump(mode="json") for n in studio.nodes]


@router.post("/server/nodes", status_code=201)
async def create_node(node: AddressNode, studio: StudioDep) -> dict[str, Any]:
    return (await studio.add_node(node)).model_dump(mode="json")


@router.get("/server/nodes/{node_id}")
async def get_node(node_id: str, studio: StudioDep) -> dict[str, Any]:
    return studio.get_node(node_id).model_dump(mode="json")


@router.put("/server/nodes/{node_id}")
async def update_node(node_id: str, node: AddressNode, studio: StudioDep) -> dict[str, Any]:
    return (await studio.update_node(node_id, node)).model_dump(mode="json")


@router.delete("/server/nodes/{node_id}", status_code=204)
async def delete_node(node_id: str, studio: StudioDep) -> Response:
    await studio.delete_node(node_id)
    return Response(status_code=204)


class ValueBody(BaseModel):
    value: Any


@router.put("/server/nodes/{node_id}/value")
async def set_node_value(node_id: str, body: ValueBody, studio: StudioDep) -> dict[str, Any]:
    return {"value": await studio.set_value(node_id, body.value)}


@router.get("/server/values")
async def get_values(studio: StudioDep) -> dict[str, Any]:
    return studio.values


@router.get("/server/writes")
async def get_writes(
    studio: StudioDep, limit: Annotated[int, Query(ge=1, le=500)] = 200
) -> list[dict[str, Any]]:
    """Writes received from OPC UA clients, newest first."""
    return [write_view(w) for w in list(studio.writes)[::-1][:limit]]


@router.get("/server/address-space")
async def export_address_space(studio: StudioDep) -> dict[str, Any]:
    return studio.export_address_space().model_dump(mode="json")


@router.post("/server/address-space")
async def import_address_space(data: AddressSpaceExport, studio: StudioDep) -> dict[str, int]:
    return {"nodes": await studio.import_address_space(data)}


@router.get("/log")
async def get_log(studio: StudioDep) -> list[dict[str, Any]]:
    return list(studio.log)[::-1]


# -- client -------------------------------------------------------------------------------


@router.get("/client/profiles")
async def list_profiles(studio: StudioDep) -> list[dict[str, Any]]:
    return [profile_view(p) for p in studio.profiles.values()]


@router.post("/client/profiles", status_code=201)
async def create_profile(profile: ConnectionProfile, studio: StudioDep) -> dict[str, Any]:
    return profile_view(studio.create_profile(profile))


@router.put("/client/profiles/{profile_id}")
async def update_profile(
    profile_id: str, profile: ConnectionProfile, studio: StudioDep
) -> dict[str, Any]:
    return profile_view(await studio.update_profile(profile_id, profile))


@router.delete("/client/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: str, studio: StudioDep) -> Response:
    await studio.delete_profile(profile_id)
    return Response(status_code=204)


@router.post("/client/local-profile")
async def local_profile(studio: StudioDep) -> dict[str, Any]:
    """The profile for this tool's own server (created on first use)."""
    return profile_view(studio.local_profile())


class DiscoverBody(BaseModel):
    endpoint_url: str


@router.post("/client/discover")
async def discover(body: DiscoverBody, studio: StudioDep) -> list[dict[str, Any]]:
    """GetEndpoints of a server."""
    try:
        url = check_endpoint(body.endpoint_url)
    except ValueError as exc:
        raise StudioError(str(exc), 422) from None
    return await studio.discover(url)


@router.get("/client/connections")
async def list_connections(studio: StudioDep) -> list[dict[str, Any]]:
    return [c.view() for c in studio.connections.values()]


@router.post("/client/connections/{profile_id}/connect")
async def connect(profile_id: str, studio: StudioDep) -> dict[str, Any]:
    await studio.connect(profile_id)
    return studio.get_connection(profile_id).view()


@router.post("/client/connections/{profile_id}/disconnect")
async def disconnect(profile_id: str, studio: StudioDep) -> dict[str, Any]:
    await studio.disconnect(profile_id)
    return studio.get_connection(profile_id).view()


def _client_error(exc: ClientError) -> StudioError:
    status = exc.status
    code = 404 if status in ("BadNodeIdUnknown", "BadNodeIdInvalid") else 502
    if status == "BadNotConnected":
        code = 409
    return StudioError(str(exc), code)


@router.get("/client/connections/{profile_id}/browse")
async def browse(profile_id: str, studio: StudioDep, node_id: str = "i=85") -> list[dict[str, Any]]:
    """Children of a node (hierarchical references). Default: the Objects folder."""
    try:
        return await studio.get_connection(profile_id).browse(node_id)
    except ClientError as exc:
        raise _client_error(exc) from None


@router.get("/client/connections/{profile_id}/attributes")
async def attributes(profile_id: str, node_id: str, studio: StudioDep) -> list[dict[str, Any]]:
    try:
        return await studio.get_connection(profile_id).read_attributes(node_id)
    except ClientError as exc:
        raise _client_error(exc) from None


class WriteBody(BaseModel):
    node_id: str
    value: Any


@router.post("/client/connections/{profile_id}/write")
async def write(profile_id: str, body: WriteBody, studio: StudioDep) -> dict[str, Any]:
    """Write the Value attribute; the answer is the server's StatusCode."""
    conn = studio.get_connection(profile_id)
    try:
        status = await conn.write(body.node_id, body.value)
    except ClientError as exc:
        if exc.status == "BadTypeMismatch":
            raise StudioError(str(exc), 422) from None
        raise _client_error(exc) from None
    level = "info" if status["severity"] == "good" else "warn"
    studio.log_event(
        "client",
        level,
        f"{conn.profile.name}: write {body.node_id} = {body.value!r} → {status['name']}",
    )
    return {"status": status}


@router.get("/client/items")
async def list_items(studio: StudioDep) -> list[dict[str, Any]]:
    return studio.item_views()


@router.post("/client/items", status_code=201)
async def create_item(item: MonitoredItemConfig, studio: StudioDep) -> dict[str, Any]:
    return await studio.add_item(item)


class ItemPatch(BaseModel):
    sampling_interval_ms: int = Field(ge=0, le=3_600_000)
    display_name: str | None = None


@router.patch("/client/items/{item_id}")
async def patch_item(item_id: str, patch: ItemPatch, studio: StudioDep) -> dict[str, Any]:
    return await studio.update_item(item_id, patch.sampling_interval_ms, patch.display_name)


@router.delete("/client/items/{item_id}", status_code=204)
async def delete_item(item_id: str, studio: StudioDep) -> Response:
    await studio.delete_item(item_id)
    return Response(status_code=204)
