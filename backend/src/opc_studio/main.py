from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import rest, ws
from .config import Settings, get_settings
from .demo import demo_nodes
from .models.server import ServerConfig
from .models.workspace import ServerSection, Workspace
from .store.persistence import AutoSaver, StateFile
from .studio import Studio

log = logging.getLogger("opc_studio")

STATIC_DIR = Path(__file__).parent / "static"


def first_workspace(settings: Settings) -> Workspace:
    """The workspace of a first run: the server defaults from the settings and, unless
    disabled, the demo address space."""
    config = ServerConfig(host=settings.opcua_host, port=settings.opcua_port)
    nodes = demo_nodes() if settings.demo else []
    return Workspace(server=ServerSection(config=config, nodes=nodes))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = app.dependency_overrides.get(get_settings, get_settings)()
    # asyncua logs every session and request at INFO; our own log says what matters.
    logging.getLogger("asyncua").setLevel(logging.WARNING)
    state = StateFile(settings.state_file) if settings.state_file else None
    restored = state.load() if state else None
    if restored is not None:
        log.info("restored workspace from %s", settings.state_file)
    studio = Studio(restored or first_workspace(settings))
    saver = None
    if state is not None:
        saver = AutoSaver(state, studio.export_workspace)
        saver.flush()  # from now on the state file exists and is the source of truth
        studio.subscribe_changes(saver.schedule)
    app.state.studio = studio
    app.state.hub = ws.Hub(studio)
    await studio.start()
    yield
    app.state.hub.close()
    await studio.close()
    if saver is not None:
        saver.flush()


def create_app() -> FastAPI:
    app = FastAPI(title="opc-studio", version=__version__, lifespan=lifespan)

    public = APIRouter(prefix="/api")

    @public.get("/health")
    def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, object]:
        return {"status": "ok", "version": __version__, "auth": bool(settings.token)}

    app.include_router(public)
    app.include_router(rest.router)
    app.include_router(ws.router)
    rest.install_error_handlers(app)

    if STATIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")
    return app


app = create_app()


def run(argv: list[str] | None = None) -> None:
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(
        prog="opc-studio",
        description="OPC UA server and client in the browser. Settings come from "
        "OPC_STUDIO_* environment variables: HOST (default 127.0.0.1), PORT (8080), "
        "TOKEN, OPCUA_PORT (4840), STATE_FILE, DEMO; the OPC UA server's interface is "
        "OPC_HOST (127.0.0.1). "
        "See https://github.com/electrolabopen/opc-studio",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args(argv)

    settings = get_settings()
    # uvicorn only configures its own loggers; without this our INFO messages are dropped.
    logging.basicConfig(level=settings.log_level.upper(), format="%(levelname)s:     %(message)s")
    if not settings.is_loopback and not settings.token:
        log.warning(
            "Listening on %s without OPC_STUDIO_TOKEN: anyone on the network can change "
            "the OPC UA server and write through the client.",
            settings.host,
        )
    uvicorn.run(app, host=settings.host, port=settings.port, log_level=settings.log_level)


if __name__ == "__main__":
    run()
