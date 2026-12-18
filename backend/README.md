# opc-studio

An open-source **OPC UA server and client** in one tool, operated from the browser.
Build an address space with simulated values and serve it, or connect to any OPC UA
server to browse it, read attributes, subscribe, write and trend values. Built on
[asyncua](https://github.com/FreeOpcUa/opcua-asyncio); runs on Linux, Windows and macOS,
x86 and ARM64.

```bash
pip install opc-studio
opc-studio            # http://127.0.0.1:8080, OPC UA on opc.tcp://127.0.0.1:4840
```

Or with Docker (amd64 and arm64):

```bash
docker run -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio
```

![opc-studio client](https://raw.githubusercontent.com/electrolabopen/opc-studio/main/docs/screenshots/client.png)

- Server: address space editor (folders, objects, variables of the common data types),
  NodeId, BrowseName, DisplayName, Description, AccessLevel, EngineeringUnits; static,
  simulated or client-written values; sessions and received writes; anonymous access
  and/or users.
- Client: connection profiles, GetEndpoints, lazy browse, attributes, monitored items
  with value, StatusCode and timestamps, validated writes, trend chart with CSV export.
- Spanish and English UI, light and dark themes.

Pre-alpha. Security Policy None only in v0.1 (X.509 certificates in v0.2).

Documentation, source and issues: <https://github.com/electrolabopen/opc-studio>.
