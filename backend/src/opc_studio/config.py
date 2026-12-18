from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings, read from ``OPC_STUDIO_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="OPC_STUDIO_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Web UI and REST API. Loopback by default: exposing the tool on a plant network is
    # an explicit decision (the container sets 0.0.0.0).
    host: str = "127.0.0.1"
    port: int = 8080
    # When set, every API call must send "Authorization: Bearer <token>".
    token: str | None = None
    # Defaults of the OPC UA server for a first run; afterwards they live in the
    # workspace and are edited from the UI. The host is OPC_HOST (0.0.0.0 in the Docker
    # image); OPC_STUDIO_OPCUA_HOST is accepted too.
    opcua_host: str = Field(
        "127.0.0.1", validation_alias=AliasChoices("OPC_HOST", "OPC_STUDIO_OPCUA_HOST")
    )
    opcua_port: int = 4840
    # Where the workspace (address space, server settings, client profiles and
    # subscriptions) is saved after every change and restored at startup.
    state_file: Path | None = None
    # Seed the demo address space when there is no saved workspace yet.
    demo: bool = True
    log_level: str = "info"

    @property
    def is_loopback(self) -> bool:
        return self.host in ("127.0.0.1", "::1", "localhost")


@lru_cache
def get_settings() -> Settings:
    return Settings()
