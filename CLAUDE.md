# OPC Studio — guía del proyecto

Herramienta open source de PYCMATECH / electrolabopen: **servidor y cliente OPC UA** en una sola imagen Docker, operada desde el navegador. Proyecto hermano de `modbus-studio`: reutilizar su estructura, CI, publicación en PyPI/GHCR y convenciones.

## Arquitectura

```
┌──────────────── contenedor opc-studio ────────────────┐
│  Frontend TypeScript (mismo stack que modbus-studio)  │
│        │  REST + WebSocket (valores en vivo)          │
│  Backend Python (FastAPI)                             │
│   ├─ server/   asyncua Server  → opc.tcp://0.0.0.0:4840│
│   ├─ client/   asyncua Client  → N conexiones a otros │
│   ├─ sim/      generadores de valores                 │
│   └─ store/    config en /data (JSON o SQLite)        │
└───────────────────────────────────────────────────────┘
Puertos: 8080 (web) · 4840 (OPC UA)   Volumen: /data
```

- Librería OPC UA: `asyncua`. Nada de OPC DA/COM: tiene que correr en Linux, x86 y ARM64 (Raspberry Pi 4).
- Monousuario, pensado para un gateway en planta y acceso por navegador (igual que modbus-studio).
- Imagen multi-arch (amd64 + arm64) publicada en GHCR; paquete en PyPI.

## Alcance v0.1

**Servidor**
- Editor del address space en árbol: carpetas, objetos y variables (Boolean, Int16/32, UInt16/32, Float, Double, String, DateTime).
- Por variable: NodeId (ns + string o numérico), BrowseName, DisplayName, Description, AccessLevel (R / RW), unidad (EngineeringUnits).
- Fuente de valor: estático, simulado (seno, rampa, aleatorio, escalón, contador, toggle) o escrito por un cliente.
- Arrancar y detener el servidor, mostrar el endpoint, sesiones conectadas y escrituras recibidas.
- Seguridad: None + usuario/contraseña opcional.
- Exportar e importar el address space (JSON; NodeSet2 XML queda para después).

**Cliente**
- Conexión por endpoint URL con GetEndpoints/discovery; perfiles de conexión guardados.
- Browse del address space remoto (lazy), lectura de atributos del nodo seleccionado.
- Subscriptions: monitored items con sampling interval configurable; tabla en vivo con valor, StatusCode, SourceTimestamp y ServerTimestamp.
- Escritura de valores con validación por DataType.
- Gráfica de tendencia de los items suscritos; exportar CSV.
- Atajo para conectar el cliente al servidor local y probar todo dentro de la misma herramienta.

## Roadmap

- v0.2: gateway Modbus → OPC UA reusando el motor de modbus-studio (mapear registros a nodos) + certificados X.509 (Basic256Sha256, Sign / SignAndEncrypt, gestión de certificados confiables y rechazados).
- v0.3: puente OPC UA ↔ MQTT (report by exception, igual que modbus-studio 0.2), métodos y alarmas básicas.

## Diseño de interfaz — identidad PYCMATECH, NO estética genérica de IA

La interfaz tiene que parecer una herramienta industrial seria (en la línea de UaExpert, Ignition Designer o Kepware), con la identidad de pycmatech.com. **Es una herramienta de trabajo, no una landing page.**

### Tokens (sacados de pycmatech.com)

```css
:root {
  --navy:      #071A3F;  /* barra superior, títulos, texto fuerte */
  --blue:      #0053FF;  /* acción primaria, selección, foco */
  --teal:      #00E8C6;  /* acento: estado "en vivo", conectado, valor cambiando */
  --ink:       #2D3748;  /* texto de cuerpo */
  --ink-soft:  #333333;
  --surface:   #FFFFFF;
  --surface-2: #EAEEF5;  /* paneles, cabeceras de tabla, zebra */
  --line:      #D5DCE8;  /* bordes 1px */
  --ok:   #1F9D55;  --warn: #FFB020;  --bad: #FF5A5F;  /* solo para StatusCode/estados */
}
```

- Tipografía: **Nexa** (la de la web) si la licencia permite incluirla; si no, `Urbanist` como sustituto. Valores, NodeIds y timestamps en `IBM Plex Mono` con `font-variant-numeric: tabular-nums`.
- Etiquetas de sección como en la web: MAYÚSCULAS, 11–12px, peso 700, `letter-spacing: 0.2em`, color `--navy`.
- Tema claro por defecto (como la web); tema oscuro opcional para cuarto de control con fondo `#090B10` y los mismos acentos.
- El logo de PYCMATECH sobre fondos oscuros siempre va dentro de una píldora blanca con 12px de padding.

### Layout

- Barra superior navy de 44px: logo, pestañas **Servidor | Cliente**, estado del servidor (punto teal + endpoint) y botón de tema.
- Tres paneles redimensionables: árbol a la izquierda (address space), detalle o atributos al centro, y abajo un panel de log, sesiones y escrituras que se puede colapsar.
- Densidad alta: filas de tabla de 28–32px y controles de 28px de alto. Nada de padding gigante ni cards flotando en un mar de espacio vacío.
- Menús contextuales con clic derecho en el árbol (Agregar carpeta, Agregar variable, Renombrar, Eliminar, Suscribir).
- Atajos de teclado (Supr, F2, Ctrl+S) mostrados en los menús.

### Prohibido (los clichés que delatan una UI hecha por IA)

- Degradados morado/azul, fondos con blobs o mesh y glassmorphism (`backdrop-blur`).
- `rounded-2xl` en todo: el radio máximo es 4px (2px en inputs y chips).
- Sombras grandes y difusas para separar bloques. Se separa con bordes de 1px `--line` y fondos `--surface-2`.
- Emojis como íconos. Usar un solo set de íconos de línea (Lucide o Tabler) a 16px, stroke 1.5.
- Hero, saludos ("¡Bienvenido!") o tarjetas de KPIs decorativas. La pantalla inicial ya es la herramienta.
- Texto gris claro sobre blanco con contraste bajo: mínimo WCAG AA.
- Animaciones decorativas. Solo un *flash* teal de 300ms en la celda cuando cambia un valor suscrito.
- Copy genérico ("Potencia tu industria con IA"). Usar términos OPC UA correctos: NodeId, BrowseName, StatusCode, Sampling Interval, Endpoint, Security Policy.

### Detalles que la hacen sentir profesional

- StatusCode con chip de color y el nombre completo en tooltip (`Good`, `BadNodeIdUnknown`, …).
- Timestamps ISO con milisegundos y opción para cambiar entre hora local y UTC.
- Tipo de dato como etiqueta mono pequeña junto a cada variable del árbol (`Float`, `Int32`).
- Estados vacíos útiles: "Sin conexiones. Agrega un endpoint (opc.tcp://host:4840)" con botón, no ilustraciones.
- Interfaz en español con opción a inglés (i18n desde el inicio).

## Convenciones

- Mismo layout de repo, linters, tests y workflows de release que modbus-studio.
- Tests de integración: levantar el servidor propio y probarlo con el cliente propio, más un test contra `asyncua` como cliente externo.
- README con `docker run -p 8080:8080 -p 4840:4840 -v opcdata:/data ghcr.io/electrolabopen/opc-studio`.

## Notas de trabajo

- **Nunca sin preguntar:** comandos destructivos de Docker o del sistema (`prune`, `docker volume rm`, `docker rmi`/`rm` de lo que no creaste en la sesión, `docker compose down -v` del stack del usuario). En esta máquina hay volúmenes e imágenes de otros proyectos. Para pruebas usa un proyecto aparte: `docker compose -p opctest ...`.
- Solo los formatters y linters configurados (ruff, mypy, oxlint, los scripts de `package.json`); nunca otros como `npx prettier`.
- `main` protegida (igual que modbus-studio): todo cambio va en una rama (`feat/...`, `fix/...`, `docs/...`) y Pull Request con `gh pr create --base main`; el usuario revisa y hace el merge (squash). `electrolabopen` es una cuenta personal, no una organización.
- Código: el comportamiento OPC UA vive en `backend/src/opc_studio/{server,client,sim}` sin FastAPI; `studio.py` los une; `api/` es una capa delgada y todos sus endpoints son `async` (el estado solo se toca desde el event loop).

### Checks

```bash
# backend/ (Windows: .venv/Scripts/python -m ...)
ruff check . && ruff format --check . && mypy && pytest -q
# frontend/
npm run lint && npm test && npm run build
# workflows
docker run --rm -v "$PWD:/repo:ro" -w /repo rhysd/actionlint:1.7.7
# stack completo (lo mismo que el job docker del CI)
docker compose -p opctest up -d --build --wait && python docker/smoke_test.py && docker compose -p opctest down -v
```
