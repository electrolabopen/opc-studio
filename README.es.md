# opc-studio

[![CI](https://github.com/electrolabopen/opc-studio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/electrolabopen/opc-studio/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Imagen](https://img.shields.io/badge/image-ghcr.io-2496ED?logo=docker&logoColor=white)](https://github.com/electrolabopen/opc-studio/pkgs/container/opc-studio)

[English](README.md) · **Español**

**Servidor y cliente OPC UA** open source en una sola herramienta, operada desde el
navegador. Arma un address space con valores simulados y sírvelo en
`opc.tcp://…:4840`, o conéctate a cualquier servidor OPC UA para explorarlo, leer
atributos, suscribirte a valores, escribir y graficar tendencias. Corre en Linux,
Windows y macOS, en x86 y ARM64 (Raspberry Pi 4), como imagen Docker o paquete de
Python. Usa [asyncua](https://github.com/FreeOpcUa/opcua-asyncio).

Proyecto hermano de [modbus-studio](https://github.com/electrolabopen/modbus-studio), de
PYCMATECH / electrolabopen.

```bash
docker run -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio
```

Abre <http://localhost:8080>. El servidor ya está en marcha con un address space de
demostración (una bomba y un tanque con valores simulados) en `opc.tcp://<host>:4840`.

El servidor: el address space en edición, valores en vivo y las escrituras recibidas de clientes OPC UA.

![Servidor de opc-studio: árbol del address space, editor de variables y escrituras recibidas de clientes](docs/screenshots/server.png)

El cliente conectado al servidor local: browse, atributos, monitored items con StatusCode y timestamps, y la tendencia.

![Cliente de opc-studio: browse remoto, atributos, monitored items y tendencia](docs/screenshots/client.png)

> **Estado: pre-alfa, versión 0.1.0.dev0.** Ver el [roadmap](docs/ROADMAP.md) y el
> [changelog](CHANGELOG.md).

## Funciones (v0.1)

| Área | Qué funciona |
|---|---|
| Address space | Editor en árbol de carpetas, objetos y variables bajo Objects; menú con clic derecho, F2 para renombrar, Supr para eliminar, Ctrl+S para guardar |
| Variables | Boolean, Int16/32, UInt16/32, Float, Double, String, DateTime; NodeId (namespace + string o numérico), BrowseName, DisplayName, Description, AccessLevel R/RW, EngineeringUnits |
| Valores | Estático, simulado (seno, rampa, aleatorio, escalón, contador, toggle, cada uno con su intervalo) o escrito por un cliente; los cambios se aplican al servidor en marcha sin reiniciarlo |
| Servidor | Arrancar/detener, endpoint, sesiones conectadas, escrituras recibidas de clientes (con usuario y StatusCode), log de eventos |
| Seguridad | Security Policy None, acceso anónimo y/o usuarios con contraseña |
| Importar/exportar | El address space en JSON |
| Cliente | Perfiles de conexión, GetEndpoints, browse lazy del address space remoto, todos los atributos del nodo seleccionado |
| Suscripciones | Monitored items con Sampling Interval por item: valor, StatusCode (con su descripción), SourceTimestamp y ServerTimestamp en vivo |
| Escritura | El valor se valida contra el DataType del nodo (escalares y arreglos) antes de enviarlo; se muestra el StatusCode del servidor |
| Tendencia | Gráfica en tiempo real de los valores suscritos, pausa, zoom, exportación CSV |
| Atajo local | Conecta el cliente al servidor propio con un clic, o suscríbete directo desde el árbol del servidor |
| Interfaz | Español e inglés, tema claro y oscuro, hora local o UTC con milisegundos |
| API | REST + WebSocket, la misma API que usa la interfaz; OpenAPI en `/docs` |

## Instalación

**Docker** (amd64 y arm64):

```bash
docker run -d --name opc-studio --restart unless-stopped \
  -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio
```

O `docker compose up --build` desde un clon. Todo lo que cambies (address space,
configuración del servidor, perfiles de conexión, suscripciones) se guarda en `/data`
y se restaura al reiniciar.

**Python 3.10+**:

```bash
pip install opc-studio
opc-studio            # http://127.0.0.1:8080, OPC UA en opc.tcp://127.0.0.1:4840
```

Fuera de Docker la interfaz y el servidor OPC UA escuchan solo en 127.0.0.1; usa
`OPC_STUDIO_HOST=0.0.0.0` y `OPC_HOST=0.0.0.0` (o la interfaz en la
configuración del servidor) para llegar desde la red.

## Configuración

| Variable | Por defecto | |
|---|---|---|
| `OPC_STUDIO_HOST` / `OPC_STUDIO_PORT` | `127.0.0.1` / `8080` | Interfaz web y API (`0.0.0.0` en la imagen) |
| `OPC_STUDIO_TOKEN` | — | Si se define, la interfaz y la API piden este token |
| `OPC_HOST` / `OPC_STUDIO_OPCUA_PORT` | `127.0.0.1` / `4840` | Interfaz y puerto del servidor OPC UA en el primer arranque (`0.0.0.0` en la imagen); después se guardan en el workspace y se editan en la interfaz |
| `OPC_STUDIO_STATE_FILE` | — | Dónde se guarda el workspace (`/data/workspace.json` en la imagen) |
| `OPC_STUDIO_DEMO` | `true` | Arrancar la primera vez con el address space de demostración |

**Seguridad.** La v0.1 solo soporta Security Policy None: el tráfico, incluidos
usuarios y contraseñas, no va cifrado. Úsala en redes de confianza. Si expones la
interfaz web fuera de localhost, define `OPC_STUDIO_TOKEN`. Los certificados X.509
(Basic256Sha256, Sign y SignAndEncrypt) llegan en la v0.2.

## Desarrollo

Ver [CONTRIBUTING.md](CONTRIBUTING.md). Publicación: [docs/releasing.md](docs/releasing.md).

## Licencia

[MIT](LICENSE).
