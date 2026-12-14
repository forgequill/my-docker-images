"""Offline regressions for the two source backports."""
import asyncio
import tempfile
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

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
