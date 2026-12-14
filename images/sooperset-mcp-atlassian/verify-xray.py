"""Offline regressions for the two source backports."""
import asyncio
import hashlib
import sysconfig
import tempfile
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import anyio
from fastmcp.server.auth.oauth_proxy.proxy import OAuthProxy, TokenError


async def check():
    with tempfile.TemporaryDirectory() as directory:
        executable = Path(directory) / "literal command"
        executable.symlink_to(sys.executable)
        result = await anyio.run_process(executable, input=b"print(42)\n")
        assert result.stdout.strip() == b"42"

    store = SimpleNamespace(
        get=AsyncMock(return_value=SimpleNamespace(idp_tokens={})),
        delete=AsyncMock(return_value=False),
    )
    proxy = SimpleNamespace(
        _code_store=store,
        _translate_scopes_from_idp=lambda scopes: scopes,
    )
    code = SimpleNamespace(code="already-consumed", scopes=[])
    try:
        await OAuthProxy.exchange_authorization_code(proxy, None, code)
    except TokenError as error:
        assert error.error == "invalid_grant"
        store.delete.assert_awaited_once_with(key=code.code)
    else:
        raise AssertionError("Duplicate authorization code was accepted")


asyncio.run(check())


async def verify_race():
    # Force both calls to read the same record before either can delete it.
    barrier = asyncio.Barrier(2)
    pending = {"race"}

    async def read(*, key):
        assert key in pending
        await barrier.wait()
        return SimpleNamespace(idp_tokens={})

    async def consume(*, key):
        if key not in pending:
            return False
        pending.remove(key)
        return True

    proxy = SimpleNamespace(
        _code_store=SimpleNamespace(get=read, delete=consume),
        _translate_scopes_from_idp=lambda scopes: scopes,
    )
    code = SimpleNamespace(code="race", scopes=[])

    class ReachedTokenGeneration(Exception):
        pass

    with patch("fastmcp.server.auth.oauth_proxy.proxy.secrets.token_urlsafe",
               side_effect=ReachedTokenGeneration):
        async with asyncio.timeout(5):
            results = await asyncio.gather(
                *(OAuthProxy.exchange_authorization_code(proxy, None, code)
                  for _ in range(2)), return_exceptions=True)
    assert sum(isinstance(x, ReachedTokenGeneration) for x in results) == 1, results
    assert sum(isinstance(x, TokenError) and x.error == "invalid_grant"
               for x in results) == 1, results


asyncio.run(verify_race())

# Independently reproduced from upstream release tags plus patches/SHA256SUMS.
root = Path(sysconfig.get_path("purelib"))
expected = {
    "anyio/_backends/_asyncio.py": "0bcb520c39709a18bfb511d07a2d3d55a27a64062ad5fe57ecfed4af31156836",
    "anyio/_backends/_trio.py": "cae1d3663ee8b3212f840bd5b31bbca3040dc5af2564ebca0955808efe677ed4",
    "fastmcp/server/auth/oauth_proxy/proxy.py": "a648cff1b8f4e4bbf22b1378e50e4dd1ab08565bc2b9fcb0973805c37e5754dc",
}
for name, digest in expected.items():
    actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
    if actual != digest:
        raise RuntimeError(f"Unexpected patched module {name}: {actual}")
    print("Verified patched module", name, actual)
