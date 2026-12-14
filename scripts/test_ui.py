"""Test the running React UI against an isolated local FastAPI database."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

import uvicorn
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="strate-ui-") as folder, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        os.environ.update(STRATE_DATA_DIR=folder, STRATE_MODE="local", STRATE_API_URL=url)
        sys.path.insert(0, str(ROOT / "backend"))
        from atelier import db
        from atelier.main import app

        schema = "strate_ui_test_" + uuid4().hex
        db.namespace = lambda: schema

        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 20
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("L’API de test ne démarre pas.")
                time.sleep(0.1)
            subprocess.run(
                [shutil.which("node") or "node", "tests/upload.cjs"],
                cwd=ROOT / "frontend",
                env={**os.environ, "STRATE_TEST_API": url},
                check=True,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            with db.database() as conn:
                conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))


if __name__ == "__main__":
    main()
