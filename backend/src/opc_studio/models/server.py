from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEFAULT_NAMESPACE = "urn:electrolabopen:opc-studio"


class ServerUser(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    # Write-only in the API: views carry ``has_password`` instead.
    password: str = Field("", max_length=256)


class ServerConfig(BaseModel):
    """Settings of the OPC UA server. Changes apply on the next start."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field("opc-studio", min_length=1, max_length=128)
    host: str = Field("127.0.0.1", min_length=1, max_length=255)
    port: int = Field(4840, ge=1, le=65535)
    # Namespace URIs in order: the first is ns=2, the next ns=3, ...
    namespaces: list[str] = Field(default_factory=lambda: [DEFAULT_NAMESPACE], min_length=1)
    allow_anonymous: bool = True
    users: list[ServerUser] = []
    # Start the server with the application (it is saved as running/stopped).
    autostart: bool = True

    @field_validator("namespaces")
    @classmethod
    def _namespaces(cls, v: list[str]) -> list[str]:
        v = [uri.strip() for uri in v]
        if any(not uri for uri in v):
            raise ValueError("a namespace URI cannot be empty")
        if len(set(v)) != len(v):
            raise ValueError("namespace URIs must be unique")
        return v

    @model_validator(mode="after")
    def _security(self) -> ServerConfig:
        names = [u.username for u in self.users]
        if len(set(names)) != len(names):
            raise ValueError("user names must be unique")
        if not self.allow_anonymous and not self.users:
            raise ValueError("without anonymous access the server needs at least one user")
        return self

    @property
    def endpoint(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"opc.tcp://{host}:{self.port}/"

    def max_namespace(self) -> int:
        return 1 + len(self.namespaces)
