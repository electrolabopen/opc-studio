# syntax=docker/dockerfile:1

# The UI is plain static files, so build it once on the build host's
# architecture even when producing images for other platforms.
FROM --platform=$BUILDPLATFORM node:24-alpine AS ui
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.title="opc-studio" \
      org.opencontainers.image.description="Open-source OPC UA server and client in the browser" \
      org.opencontainers.image.source="https://github.com/electrolabopen/opc-studio" \
      org.opencontainers.image.url="https://github.com/electrolabopen/opc-studio" \
      org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY backend/ ./backend/
COPY --from=ui /src/backend/src/opc_studio/static ./backend/src/opc_studio/static
RUN pip install ./backend && rm -rf ./backend

RUN useradd --system --create-home opcstudio
# /data holds the workspace (address space, server settings, client profiles). A new
# named volume mounted here copies this directory, ownership included, so the
# non-root user can write to it.
RUN mkdir /data && chown opcstudio:opcstudio /data
VOLUME /data
USER opcstudio

# Inside the container both the web UI and the OPC UA server listen on all
# interfaces; restrict exposure with the published ports instead.
ENV OPC_STUDIO_HOST=0.0.0.0 \
    OPC_STUDIO_PORT=8080 \
    OPC_HOST=0.0.0.0 \
    OPC_STUDIO_OPCUA_PORT=4840 \
    OPC_STUDIO_STATE_FILE=/data/workspace.json
EXPOSE 8080 4840
# Probe every second while starting so `docker compose up --wait` returns quickly.
HEALTHCHECK --interval=30s --timeout=3s --start-period=30s --start-interval=1s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health')"
CMD ["opc-studio"]
