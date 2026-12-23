"""Unix soketi üzerinden satır başına bir JSON."""
import asyncio
import json
import os
import socket
from pathlib import Path

LIMIT = 4 * 1024 * 1024


class IpcError(Exception):
    pass


def socket_path() -> Path:
    return Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "logitech-kontrol.sock"


async def serve(path: Path, handler) -> asyncio.Server:
    async def client(reader, writer):
        try:
            while line := await reader.readline():
                try:
                    msg = json.loads(line)
                    reply = {"ok": True, "data": await handler(msg["cmd"], msg.get("args") or {})}
                except Exception as e:  # istemciye hata olarak döner, servis yaşamaya devam eder
                    reply = {"ok": False, "error": str(e) or type(e).__name__}
                writer.write(json.dumps(reply).encode() + b"\n")
                await writer.drain()
        except (ConnectionError, ValueError):
            pass
        finally:
            writer.close()

    path.unlink(missing_ok=True)
    old = os.umask(0o177)
    try:
        server = await asyncio.start_unix_server(client, path=str(path), limit=LIMIT)
    finally:
        os.umask(old)
    os.chmod(path, 0o600)
    return server


def request(path: Path, cmd: str, args: dict | None = None, timeout: float = 60):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(timeout)
        try:
            s.connect(str(path))
            s.sendall(json.dumps({"cmd": cmd, "args": args or {}}).encode() + b"\n")
            with s.makefile("rb") as f:
                line = f.readline()
        except OSError:
            raise IpcError("Arka plan servisine ulaşılamıyor") from None
    if not line:
        raise IpcError("Servis yanıt vermedi")
    reply = json.loads(line)
    if not reply["ok"]:
        raise IpcError(reply["error"])
    return reply["data"]
