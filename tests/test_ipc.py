import asyncio, stat
import pytest
from lgk import ipc


def run_with_server(tmp_path, handler, client):
    async def main():
        path = tmp_path / "s.sock"
        server = await ipc.serve(path, handler)
        try:
            return await asyncio.to_thread(client, path)
        finally:
            server.close()
    return asyncio.run(main())


def test_ipc_error(tmp_path):
    async def handler(cmd, args):
        raise ValueError("olmaz")

    with pytest.raises(ipc.IpcError, match="olmaz"):
        run_with_server(tmp_path, handler, lambda p: ipc.request(p, "x"))


def test_socket_mode(tmp_path):
    async def handler(cmd, args):
        return args

    mode, echo = run_with_server(
        tmp_path, handler,
        lambda p: (stat.S_IMODE(p.stat().st_mode), ipc.request(p, "e", {"a": 1})))
    assert mode == 0o600 and echo == {"a": 1}
