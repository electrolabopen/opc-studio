# Contributing

## Clean-room rule

opc-studio is implemented from the public OPC UA specifications (IEC 62541 / OPC
Foundation, Parts 3, 4, 5 and 6) on top of the open-source asyncua library. Do not
contribute code, decompiled logic, icons, screenshots, documentation text or UI copy
taken from proprietary OPC UA tools. Matching a common workflow is fine; copying an
implementation or its assets is not.

## Reporting issues

Open an issue at <https://github.com/electrolabopen/opc-studio/issues>. For a problem with
another server or client, include its product and version, the endpoint's Security
Policy and the StatusCode shown in the UI.

## Development setup

```bash
git clone https://github.com/electrolabopen/opc-studio.git && cd opc-studio
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
cd ../frontend && npm install
```

Run the backend with `opc-studio` (port 8080) and the UI with `npm run dev` in
`frontend/` (Vite proxies `/api` to the backend; `OPC_STUDIO_BACKEND` changes where).

## Checks (the same ones CI runs)

```bash
# backend/
ruff check . && ruff format --check . && mypy && pytest -q
# frontend/
npm run lint && npm test && npm run build
```

Integration tests start the real OPC UA server on free ports and test it with
opc-studio's own client and with a plain asyncua client. They need no hardware and no
Docker.

## Guidelines

- OPC UA behaviour lives in `backend/src/opc_studio/server`, `client` and `sim`, with no
  FastAPI imports; `studio.py` ties them together and the API layer is a thin wrapper.
- Values are validated and converted in the backend only, so the UI, the REST API and
  OPC UA clients always agree.
- The UI follows the design rules in [CLAUDE.md](CLAUDE.md): an industrial tool, dense,
  1 px borders, 4 px radius at most, one icon set, correct OPC UA terms.
- Use conventional commit messages (`feat:`, `fix:`, `docs:`…).
- Open pull requests against `main`; CI must be green.
