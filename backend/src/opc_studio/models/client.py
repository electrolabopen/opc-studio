from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .addressspace import new_id


def check_endpoint(url: str) -> str:
    url = url.strip()
    parsed = urlparse(url)
    if parsed.scheme != "opc.tcp" or not parsed.hostname:
        raise ValueError("the endpoint must look like opc.tcp://host:4840")
    try:
        parsed.port  # noqa: B018 - raises on a bad port
    except ValueError:
        raise ValueError("the endpoint has an invalid port") from None
    return url


class ConnectionProfile(BaseModel):
    """A saved connection to an OPC UA server. Only Security Policy None in v0.1."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_id, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    name: str = Field(min_length=1, max_length=128)
    endpoint_url: str
    auth: Literal["anonymous", "username"] = "anonymous"
    username: str = Field("", max_length=128)
    # Write-only in the API: views carry ``has_password`` instead.
    password: str = Field("", max_length=256)
    timeout_s: float = Field(4.0, ge=0.5, le=60)

    @field_validator("endpoint_url")
    @classmethod
    def _endpoint(cls, v: str) -> str:
        return check_endpoint(v)


class MonitoredItemConfig(BaseModel):
    """A monitored item (Value attribute) of one connection."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=new_id, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    connection_id: str
    node_id: str = Field(min_length=1, max_length=4096)
    display_name: str = Field("", max_length=256)
    sampling_interval_ms: int = Field(500, ge=0, le=3_600_000)
