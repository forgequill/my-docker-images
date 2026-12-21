"""Offline regression for the XRAY-1170984 AnyIO backport."""
import hashlib
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

import anyio

# A PathLike command must run as one literal path. Unpatched AnyIO hands it to
# the shell, which splits "literal command" at the space and fails.
with tempfile.TemporaryDirectory() as directory:
    executable = Path(directory) / "literal command"
    executable.symlink_to(sys.executable)

    async def run():
        return await anyio.run_process(executable, stdin=subprocess.DEVNULL)

    assert anyio.run(run).returncode == 0

# Trio is not installed here, so its backend is proven by content.
# Hashes are the AnyIO 4.14.2 PyPI wheel plus patches/anyio.
root = Path(sysconfig.get_path("purelib")) / "anyio/_backends"
expected = {
    "_asyncio.py": "a9386cd429b8c7ec58ae8a55ab6def4c4daf34a1af88334531a8a43e176863e4",
    "_trio.py": "a29ebb1365722c54d7092390400737d7204032b358f870b61b49296b2aed2269",
}
for name, digest in expected.items():
    actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
    assert actual == digest, (name, actual)
print("XRAY-1170984: AnyIO PathLike regression and patched-file hashes passed")
