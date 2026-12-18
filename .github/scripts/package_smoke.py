"""Check an installed opc-studio package: the command runs, the UI is served, the OPC UA
server starts and the built-in client reads it.

    pip install dist/opc_studio-*.whl
    python .github/scripts/package_smoke.py 0.1.0

Run it outside the source tree, so the installed package is the one imported.
Standard library only; works on Linux, Windows and macOS.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def http(method: str, url: str, body: Any = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as res:
        raw = res.read()
    return raw.decode() if "json" not in res.headers.get("Content-Type", "") else json.loads(raw)


def wait_until(what: str, check, timeout: float = 60.0) -> Any:
    deadline = time.monotonic() + timeout
    error: Exception | None = None
    while time.monotonic() < deadline:
        try:
            if result := check():
                print(f"ok   {what}")
                return result
        except (OSError, urllib.error.URLError, ValueError, KeyError) as exc:
            error = exc
        time.sleep(0.5)
    raise SystemExit(f"FAIL {what} (last error: {error})")


def exe(name: str) -> str:
    """A console script of the package, looked up next to this Python first (where pip
    installed it), then on PATH."""
    path = os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])
    found = shutil.which(name, path=path)
    if not found:
        raise SystemExit(f"FAIL {name} is not installed")
    return found


def main() -> None:
    expected = sys.argv[1] if len(sys.argv) > 1 else None
    out = subprocess.run([exe("opc-studio"), "--version"], capture_output=True, text=True,
                         timeout=60, check=True)  # fmt: skip
    version = out.stdout.strip()
    print(f"ok   {version}")
    if expected and version != f"opc-studio {expected}":
        raise SystemExit(f"FAIL expected version {expected}, got {version!r}")

    app_port, ua_port = free_port(), free_port()
    base = f"http://127.0.0.1:{app_port}/api"
    env = {k: v for k, v in os.environ.items() if not k.startswith("OPC_STUDIO_")}
    env.update(OPC_STUDIO_PORT=str(app_port), OPC_STUDIO_OPCUA_PORT=str(ua_port))
    with tempfile.TemporaryDirectory() as workdir:
        app = subprocess.Popen([exe("opc-studio")], cwd=workdir, env=env)
        try:
            health = wait_until("the server answers", lambda: http("GET", f"{base}/health"))
            assert health["status"] == "ok", health
            page = http("GET", f"http://127.0.0.1:{app_port}/")
            assert "<title>opc-studio</title>" in page, page[:200]
            print("ok   the UI is served from the package")
            wait_until("the OPC UA server runs", lambda: http("GET", f"{base}/server")["running"])

            pid = http("POST", f"{base}/client/local-profile")["id"]
            http("POST", f"{base}/client/connections/{pid}/connect")
            attrs = http(
                "GET",
                f"{base}/client/connections/{pid}/attributes"
                "?node_id=ns%3D2%3Bs%3DPlanta.Bomba01.Temperatura",
            )
            value = next(a for a in attrs if a["attribute"] == "Value")
            assert value["status"]["name"] == "Good", value
            print(f"ok   the client reads the server: Temperatura = {value['value']}")
        finally:
            app.terminate()
            try:
                app.wait(timeout=15)
            except subprocess.TimeoutExpired:
                app.kill()
    print("package smoke test passed")


if __name__ == "__main__":
    main()
