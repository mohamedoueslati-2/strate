"""Start the dedicated loopback-only PostgreSQL cluster on Windows."""

import os
import secrets
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

root = Path(__file__).resolve().parents[1]
load_dotenv(root / ".env")
if os.getenv("STRATE_DATABASE_URL"):
    sys.exit(0)

folder = Path(os.environ["LOCALAPPDATA"]) / "Strate" / "postgres"
folder.mkdir(parents=True, exist_ok=True)
cluster = folder / "db"
binary = Path(os.getenv("STRATE_PG_BIN", r"C:\Program Files\PostgreSQL\18\bin"))
secret = root / ".runtime" / "postgres-password"


def run(tool, *args, check=True):
    return subprocess.run(
        [binary / (tool + ".exe"), *args], check=check, cwd=folder, stdout=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL if "start" in args else None,
    ).returncode


if not (cluster / "PG_VERSION").exists():
    if not secret.exists():
        secret.write_text(secrets.token_urlsafe(32), encoding="ascii")
    run(
        "initdb",
        "-D",
        cluster,
        "-U",
        "strate",
        "--pwfile",
        secret,
        "--auth=scram-sha-256",
        "--locale=C",
        "-E",
        "UTF8",
    )
    with (cluster / "postgresql.conf").open("a") as f:
        f.write("\nport = 55432\nlisten_addresses = '127.0.0.1'\n")
if not secret.is_file():
    raise SystemExit("Mot de passe PostgreSQL local manquant dans .runtime.")
running = run("pg_ctl", "-D", cluster, "status", check=False) == 0
if "stop" in sys.argv:
    if running:
        run("pg_ctl", "-D", cluster, "stop", "-m", "fast", "-w")
elif not running:
    run("pg_ctl", "-D", cluster, "-l", folder / "server.log", "start", "-w")
