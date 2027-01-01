import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { spawn, spawnSync } from "node:child_process";

const entrypoint = "/usr/local/bin/agentmemory-entrypoint.sh";
const baseUrl = "http://127.0.0.1:3111";

const offline = spawnSync(entrypoint, ["--offline-embedding-test"], {
  stdio: "inherit",
  env: process.env,
});
if (offline.status !== 0) {
  throw new Error(`offline embedding smoke failed with status ${offline.status}`);
}

// 0.9.31 starts Worker Compose as a detached daemon, so the CLI exits 0 once
// the engine is up. Only a non-zero exit is a startup failure. The entrypoint
// then holds PID 1 open; unref so this child does not keep Node alive.
function startServer(autoExtractEnabled) {
  const child = spawn(entrypoint, [], {
    stdio: "inherit",
    env: {
      ...process.env,
      GRAPH_EXTRACTION_ENABLED: autoExtractEnabled,
      AGENTMEMORY_GRAPH_AUTO_EXTRACT: autoExtractEnabled,
    },
  });
  child.unref();
  return child;
}
let server = startServer("false");

async function stopServer() {
  const stopped = spawnSync(entrypoint, ["stop"], { stdio: "inherit", env: process.env });
  if (stopped.status !== 0) throw new Error(`agentmemory stop failed with status ${stopped.status}`);
  const deadline = Date.now() + 20_000;
  while (Date.now() < deadline) {
    try {
      await fetch(`${baseUrl}/agentmemory/livez`);
    } catch {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("agentmemory did not stop cleanly for persistence test");
}

async function waitForHealth() {
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    if (server.exitCode !== null && server.exitCode !== 0) {
      throw new Error(`agentmemory exited before health check: ${server.exitCode}`);
    }
    try {
      const response = await fetch(`${baseUrl}/agentmemory/livez`);
      if (response.ok) return;
    } catch {
      // Startup is still in progress.
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("agentmemory did not become healthy within 90 seconds");
}

async function mcpRequest(message, secret) {
  const response = await fetch(`${baseUrl}/agentmemory/mcp`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${secret}`,
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
    },
    body: JSON.stringify(message),
  });
  const body = await response.text();
  assert.equal(response.status, 200, `MCP ${message.method} must succeed: ${body}`);
  return JSON.parse(body);
}

async function checkMcp(secret, expectedVersion) {
  const initialized = await mcpRequest({
    jsonrpc: "2.0",
    id: 1,
    method: "initialize",
    params: {
      protocolVersion: "2025-06-18",
      capabilities: {},
      clientInfo: { name: "agentmemory-runtime-smoke", version: "1.0.0" },
    },
  }, secret);
  assert.ok(initialized.result?.serverInfo, "MCP initialize must return serverInfo");
  assert.equal(initialized.result.serverInfo.version, expectedVersion, "MCP server must report the expected application version");
  const notification = await fetch(`${baseUrl}/agentmemory/mcp`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${secret}`,
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
    },
    body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }),
  });
  assert.equal(notification.status, 202, "MCP initialized notification must be accepted");
  const listed = await mcpRequest({ jsonrpc: "2.0", id: 2, method: "tools/list", params: {} }, secret);
  assert.ok(Array.isArray(listed.result?.tools) && listed.result.tools.length > 0, "MCP tools/list must return tools");
  console.log(`MCP initialization and tool discovery OK: version=${initialized.result.serverInfo.version}, tools=${listed.result.tools.length}`);
}

async function status(secret) {
  const response = await fetch(`${baseUrl}/agentmemory/status`, { headers: { Authorization: `Bearer ${secret}` } });
  assert.equal(response.status, 200, "status must be readable with the bearer");
  return response.json();
}

// Liveness is registered before the initial keyword/vector recovery finishes.
// A write racing that rebuild can have its in-flight vector revision replaced.
// Wait for startup recovery, then exercise an ordinary save and its embedding.
async function waitForIndexReady(secret) {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    const current = await status(secret);
    if (current.index?.keywordRebuildRunning === false &&
        current.index?.bm25Incomplete === false && current.indexPersistence) return;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("startup indexing did not finish within 60 seconds");
}

// The compose-launched worker only gets an allowlisted environment, so this proves the
// offline model loader reaches it and the vector checkpoint loads (no fetch or state race).
async function waitForVectors(secret, minimum) {
  const deadline = Date.now() + 60_000;
  let last;
  while (Date.now() < deadline) {
    last = await status(secret);
    if ((last.index?.vectorDocuments ?? 0) >= minimum && !last.indexPersistence?.vector?.lastError) return last;
    await new Promise((resolve) => setTimeout(resolve, 1_000));
  }
  console.error("Vector smoke diagnostics:", JSON.stringify({
    index: last?.index,
    persistence: last?.indexPersistence,
    embeddingProvider: last?.embeddingProvider,
  }));
  // Compose detaches the worker, so its errors otherwise disappear with the
  // failed disposable container. This test uses generated credentials only;
  // redact the bearer before emitting a bounded diagnostic tail.
  const daemonLog = await readFile("/data/compose/compose-daemon.log", "utf8").catch(() => "");
  console.error(daemonLog.slice(-16000).replaceAll(secret, "[redacted]"));
  throw new Error(`worker did not embed offline: vectorDocuments=${last?.index?.vectorDocuments} lastError=${last?.indexPersistence?.vector?.lastError}`);
}

async function call(path, secret, body) {
  const response = await fetch(`${baseUrl}${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      Authorization: `Bearer ${secret}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  const responseBody = await response.text();
  if (!response.ok) {
    throw new Error(`${path} returned ${response.status}: ${responseBody}`);
  }
  return responseBody;
}

async function graphStats(secret) {
  return JSON.parse(await call("/agentmemory/graph/stats", secret));
}

async function startAndStopGraphSession(secret, mode) {
  const sessionId = `graph-gate-smoke-${mode}-${Date.now()}`;
  const project = "/tmp/graph-gate-smoke";
  const session = { sessionId, project, cwd: project };
  const files = [`${project}/${mode}-one.js`, `${project}/${mode}-two.js`];
  await call("/agentmemory/session/start", secret, session);
  await call("/agentmemory/observe", secret, {
    ...session,
    hookType: "post_tool_use",
    timestamp: new Date().toISOString(),
    data: { tool_name: "Edit", tool_input: { file_path: files[0], filepath: files[1] } },
  });
  const observationsPath = `/agentmemory/observations?sessionId=${sessionId}`;
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const { observations } = JSON.parse(await call(observationsPath, secret));
    const observation = observations.find((item) => item.title && files.every((file) => item.files?.includes(file)));
    if (observation) {
      const result = JSON.parse(await call("/agentmemory/session/end", secret, { sessionId }));
      assert.equal(result.ended, true, "session stop must trigger extraction decision");
      return observation;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`no graph-ready observation captured in ${mode} mode`);
}

async function checkGraphGateDisabled(secret) {
  const initial = await graphStats(secret);
  if (!initial.available) {
    // Some releases leave the index uninitialized until the first explicit migration.
    await call("/agentmemory/graph/index/migrate", secret, { allowLegacyScan: true });
    const deadline = Date.now() + 15_000;
    while (Date.now() < deadline && !(await graphStats(secret)).available) {
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
  }
  const baseline = await graphStats(secret);
  assert.deepEqual([baseline.totalNodes, baseline.totalEdges], [0, 0], "smoke needs a fresh graph");
  const observation = await startAndStopGraphSession(secret, "disabled");
  // Session stop dispatches an asynchronous SDK event. Sample the graph for changes.
  for (let sample = 0; sample < 20; sample++) {
    const stats = await graphStats(secret);
    assert.deepEqual([stats.totalNodes, stats.totalEdges], [0, 0], "disabled session stop must leave graph empty");
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  console.log("AGENTMEMORY_GRAPH_AUTO_EXTRACT=false: automatic extraction left 0 nodes and 0 edges");
  const result = JSON.parse(await call("/agentmemory/graph/extract", secret, { observations: [observation] }));
  assert.equal(result.success, true, "explicit extraction must succeed with the gate disabled");
  assert.ok(result.nodesAdded > 0 && result.edgesAdded > 0, "explicit extraction must write nodes and edges");
  const stats = await graphStats(secret);
  assert.ok(stats.totalNodes > 0 && stats.totalEdges > 0, "explicit extraction must grow the graph index");
  console.log(`Manual extraction with flag false: nodes=${stats.totalNodes}, edges=${stats.totalEdges}`);
}

async function checkGraphGateEnabled(secret) {
  const before = await graphStats(secret);
  await startAndStopGraphSession(secret, "enabled");
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    const stats = await graphStats(secret);
    if (stats.totalNodes > before.totalNodes && stats.totalEdges > before.totalEdges) {
      console.log(`AGENTMEMORY_GRAPH_AUTO_EXTRACT=true: nodes ${before.totalNodes} -> ${stats.totalNodes}, edges ${before.totalEdges} -> ${stats.totalEdges}`);
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("enabled session stop did not grow the graph");
}

try {
  await waitForHealth();
  // Worker Compose writes the state worker config into its project directory.
  const composeFile = await readFile("/data/compose/worker-compose.yaml", "utf8");
  assert.ok(composeFile.includes("/data/state_store.db"), "state must stay on the persistent volume");
  const secret = (await readFile("/data/.hmac", "utf8")).trim();
  if (secret.length < 32) throw new Error("generated HMAC secret is unexpectedly short");
  const installedVersion = JSON.parse(await readFile("/opt/agentmemory/node_modules/@agentmemory/agentmemory/package.json", "utf8")).version;
  assert.equal(installedVersion, process.env.AGENTMEMORY_VERSION, "installed AgentMemory package must match the image version");
  await checkMcp(secret, installedVersion);
  await waitForIndexReady(secret);

  const unauthorized = await fetch(`${baseUrl}/agentmemory/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: "authentication-smoke", limit: 1 }),
  });
  assert.equal(unauthorized.status, 401, "REST requests must require authentication");

  const marker = `runtime-security-smoke-${Date.now()}`;
  await call("/agentmemory/remember", secret, {
    content: marker,
    type: "security-smoke",
    concepts: ["runtime-security-smoke"],
    project: "/tmp/runtime-security-smoke",
  });
  const results = await call("/agentmemory/search", secret, {
    query: marker,
    limit: 1,
    format: "compact",
  });
  assert.ok(results.includes(marker), "saved memory must be returned by search");
  await waitForVectors(secret, 1);
  await checkGraphGateDisabled(secret);
  // File stores flush every 2000ms; allow a full interval plus scheduling margin.
  await new Promise((resolve) => setTimeout(resolve, 4_000));
  await stopServer();
  server = startServer("true");
  await waitForHealth();
  await waitForIndexReady(secret);
  assert.equal((await readFile("/data/.hmac", "utf8")).trim(), secret, "restart must preserve authentication secret");
  const persisted = await call("/agentmemory/search", secret, {
    query: marker,
    limit: 1,
    format: "compact",
  });
  assert.ok(persisted.includes(marker), "saved memory must survive a server restart");
  // The vector checkpoint is saved on an interval; the pending log must restore the vector after restart.
  await waitForVectors(secret, 1);
  await checkGraphGateEnabled(secret);
  console.log("AgentMemory runtime, health, auth, offline embeddings, and restart persistence smoke OK");
} finally {
  await stopServer().catch(() => {});
}
