# Changelog

## [Unreleased]

## [0.1.0] - 2026-12-18

First release. An OPC UA server and client in one tool, operated from the browser:
build an address space with simulated values and serve it, or connect to any OPC UA
server to browse it, read attributes, subscribe, write and trend values. Install it with
`pip install opc-studio` or run `ghcr.io/electrolabopen/opc-studio:0.1.0` (amd64 and
arm64).

### Added
- OPC UA server (asyncua) with an address space edited from the browser: folders,
  objects and variables (Boolean, Int16, Int32, UInt16, UInt32, Float, Double, String,
  DateTime) with NodeId, BrowseName, DisplayName, Description, AccessLevel (R/RW) and
  EngineeringUnits. Changes apply to the running server.
- Variable values: static, simulated (sine, ramp, random, step, counter, toggle) or
  written by a client; values written by clients are saved.
- Server start/stop, endpoint, sessions, writes received from clients and an event log.
- Security Policy None with anonymous access and/or users with passwords.
- Address space export and import (JSON).
- OPC UA client: connection profiles, GetEndpoints, lazy browse, attributes of the
  selected node, monitored items with a sampling interval each (value, StatusCode,
  SourceTimestamp, ServerTimestamp), writes validated against the DataType,
  automatic reconnection.
- Trend chart of monitored items with pause, zoom and CSV export.
- Shortcut to connect the client to the tool's own server.
- Workspace saved in `/data` and restored at startup, including the server's
  running/stopped state and the open connections.
- REST API and WebSocket; optional API token.
- Spanish and English UI; light and dark themes; local time or UTC.
- Python package (PyPI) and multi-arch image (linux/amd64, linux/arm64) on ghcr.io;
  in the image the OPC UA server listens on all interfaces (`OPC_HOST=0.0.0.0`).
- Works with asyncua 2.1 and 2.2 (`asyncua>=2.1,<3`).

[Unreleased]: https://github.com/electrolabopen/opc-studio/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/electrolabopen/opc-studio/releases/tag/v0.1.0
