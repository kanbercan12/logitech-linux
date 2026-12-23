import asyncio


async def run(args: list[str], timeout: float = 60) -> str:
    """Komutu çalıştırır, çıktısını verir; başarısızsa OSError."""
    p = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(p.communicate(), timeout)
    except TimeoutError:
        p.kill()
        raise OSError(f"{args[0]} yanıt vermedi") from None
    if p.returncode != 0:
        raise OSError(f"{args[0]}: {(err or out).decode(errors='replace').strip()[-300:]}")
    return out.decode(errors="replace")
