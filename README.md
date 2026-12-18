# opc-studio

[![CI](https://github.com/electrolabopen/opc-studio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/electrolabopen/opc-studio/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Container image](https://img.shields.io/badge/image-ghcr.io-2496ED?logo=docker&logoColor=white)](https://github.com/electrolabopen/opc-studio/pkgs/container/opc-studio)

**English** · [Español](README.es.md)

An open-source **OPC UA server and client** in one tool, operated from the browser.
Build an address space with simulated values and serve it on `opc.tcp://…:4840`, or
connect to any OPC UA server to browse it, read attributes, subscribe to values, write
and trend them. It runs on Linux, Windows and macOS, on x86 and ARM64 (Raspberry Pi 4),
as one Docker image or a Python package. Built on [asyncua](https://github.com/FreeOpcUa/opcua-asyncio).

A sibling of [modbus-studio](https://github.com/electrolabopen/modbus-studio), by
PYCMATECH / electrolabopen.

```bash
docker run -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio
```

Open <http://localhost:8080>. The server is already running with a demo address space
(a pump and a tank with simulated values) on `opc.tcp://<host>:4840`.

The server: the address space being edited, live values, and the writes received from OPC UA clients.

![opc-studio server: address space tree, variable editor and writes received from clients](docs/screenshots/server.png)

The client connected to the local server: browse, attributes, monitored items with StatusCode and timestamps, and the trend.

![opc-studio client: remote browse, attributes, monitored items and trend](docs/screenshots/client.png)

> **Status: pre-alpha, version 0.1.0.dev0.** See the [roadmap](docs/ROADMAP.md) and the
> [changelog](CHANGELOG.md).

## Features (v0.1)

| Area | What works |
|---|---|
| Address space | Tree editor of folders, objects and variables under Objects; right-click menu, F2 to rename, Del to delete, Ctrl+S to save |
| Variables | Boolean, Int16/32, UInt16/32, Float, Double, String, DateTime; NodeId (namespace + string or numeric), BrowseName, DisplayName, Description, AccessLevel R/RW, EngineeringUnits |
| Values | Static, simulated (sine, ramp, random, step, counter, toggle, each with its own update interval) or written by a client; changes apply to the running server without restarting it |
| Server | Start/stop, endpoint, connected sessions, writes received from clients (with user and StatusCode), event log |
| Security | Security Policy None, anonymous access and/or users with passwords |
| Import/export | The address space as JSON |
| Client | Connection profiles, GetEndpoints, lazy browse of the remote address space, every attribute of the selected node |
| Subscriptions | Monitored items with a sampling interval per item: value, StatusCode (with its description), SourceTimestamp and ServerTimestamp, live |
| Writes | Value validated against the node's DataType (scalars and arrays) before it is sent; the server's StatusCode is shown |
| Trend | Real-time chart of subscribed values, pause, zoom, CSV export |
| Local shortcut | Connect the client to the tool's own server in one click, or subscribe straight from the server's tree |
| UI | Spanish and English, light and dark themes, local time or UTC with milliseconds |
| API | REST + WebSocket, the same API the UI uses; OpenAPI at `/docs` |

## Install

**Docker** (amd64 and arm64):

```bash
docker run -d --name opc-studio --restart unless-stopped \
  -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio
```

Or `docker compose up --build` from a clone. Everything you change (address space,
server settings, connection profiles, subscriptions) is saved in `/data` and restored
on restart.

**Python 3.10+**:

```bash
pip install opc-studio
opc-studio            # http://127.0.0.1:8080, OPC UA on opc.tcp://127.0.0.1:4840
```

Outside Docker both the UI and the OPC UA server listen on 127.0.0.1 only; set
`OPC_STUDIO_HOST=0.0.0.0` and `OPC_HOST=0.0.0.0` (or the interface in the
server settings) to reach them from the network.

## Settings

| Variable | Default | |
|---|---|---|
| `OPC_STUDIO_HOST` / `OPC_STUDIO_PORT` | `127.0.0.1` / `8080` | Web UI and API (`0.0.0.0` in the image) |
| `OPC_STUDIO_TOKEN` | — | When set, the UI and the API ask for this token |
| `OPC_HOST` / `OPC_STUDIO_OPCUA_PORT` | `127.0.0.1` / `4840` | Interface and port of the OPC UA server on a first run (`0.0.0.0` in the image); afterwards they are saved in the workspace and edited in the UI |
| `OPC_STUDIO_STATE_FILE` | — | Where the workspace is saved (`/data/workspace.json` in the image) |
| `OPC_STUDIO_DEMO` | `true` | Start a first run with the demo address space |

**Security.** v0.1 supports Security Policy None only: traffic, including user names
and passwords, is not encrypted. Use it on trusted networks. If you expose the web UI
beyond localhost, set `OPC_STUDIO_TOKEN`. X.509 certificates (Basic256Sha256, Sign and
SignAndEncrypt) come in v0.2.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). Releases: [docs/releasing.md](docs/releasing.md).

## License

[MIT](LICENSE).
