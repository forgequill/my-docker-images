"""Exercise Bifrost Skills in a throwaway image-owned data volume."""
import io
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def check(container, token):
    port = 18080
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as directory:
        config = Path(directory) / "config.json"
        config.write_text(json.dumps({"client": {"skills_external_client_url": base}}))
        config.chmod(0o644)
        docker("cp", str(config), container + ":/app/data/config.json")
    docker("start", container)
    print(docker("exec", container, "git", "--version"), flush=True)
    for _ in range(75):
        state = docker("inspect", "-f", "{{.State.Health.Status}}", container)
        if state == "healthy":
            break
        time.sleep(1)
    else:
        raise RuntimeError("Bifrost health check failed")
    logs = subprocess.check_output(["docker", "logs", container], stderr=subprocess.STDOUT)
    if b"git binary not found" in logs or b"marketplace routes disabled" in logs:
        raise RuntimeError("Marketplace disabled at startup")

    # The SKILL.md editor must be fully same-origin for air-gapped Worklab.
    # Prove the Monaco AMD loader was embedded into Bifrost's static UI.
    with urllib.request.urlopen(base + "/monaco-editor/vs/loader.js", timeout=15) as response:
        loader = response.read()
        if response.status != 200 or len(loader) < 1000:
            raise RuntimeError("Embedded Monaco loader is unavailable")
        print("Monaco loader HTTP 200", len(loader), "bytes")

    name = "marketplace-smoke"
    version = "1.2.3"
    body = "Reply with MARKETPLACE_SMOKE_OK."
    payload = dict(name=name, description="Disposable CI skill", version=version, skill_md_body=body)
    request = urllib.request.Request(base + "/api/skills", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json", "X-Bifrost-Setup-Token": token})
    with urllib.request.urlopen(request, timeout=15) as response:
        print("Skill creation", response.status)
    serve = base + "/api/skills/serve/"
    with urllib.request.urlopen(serve + "claude-code/.claude-plugin/marketplace.json", timeout=15) as response:
        if response.status != 200 or not any(
            p["name"] == "bifrost-" + name and p["version"] == version
            for p in json.load(response)["plugins"]
        ):
            raise RuntimeError("Expected marketplace plugin/version missing")
        print("Marketplace HTTP 200", name, version)
    with urllib.request.urlopen(serve + name + "/download.zip", timeout=15) as response:
        with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
            if response.status != 200 or body not in archive.read(name + "/SKILL.md").decode().splitlines():
                raise RuntimeError("Incorrect archived skill body")
            print("ZIP HTTP 200 and SKILL.md verified")


if __name__ == "__main__":
    token = os.environ["BIFROST_SETUP_TOKEN"] = secrets.token_hex(32)
    container = docker("create", "-p", "127.0.0.1:18080:8080", "-e", "BIFROST_SETUP_TOKEN", sys.argv[1])
    try:
        check(container, token)
    finally:
        docker("rm", "-fv", container)
