import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';

const child = spawn(process.execPath, ['build/index.js'], { stdio: ['pipe', 'pipe', 'inherit'] });
const lines = createInterface({ input: child.stdout });
const responses = lines[Symbol.asyncIterator]();
const timer = setTimeout(() => child.kill('SIGKILL'), 20000);
function send(message) {
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', ...message }) + '\n');
}
async function request(id, method, params) {
  send({ id, method, params });
  for (;;) {
    const { value, done } = await responses.next();
    assert.ok(!done, 'MCP exited before ' + method);
    const reply = JSON.parse(value);
    if (reply.id === undefined && reply.method) continue;
    assert.equal(reply.jsonrpc, '2.0');
    assert.equal(reply.id, id);
    assert.ok(reply.result, JSON.stringify(reply.error));
    return reply.result;
  }
}
try {
  const init = await request(1, 'initialize', {
    protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 'image-smoke', version: '1' }
  });
  assert.ok(init.protocolVersion && init.serverInfo.name && init.capabilities.tools);
  send({ method: 'notifications/initialized' });
  const { tools } = await request(2, 'tools/list', {});
  assert.ok(Array.isArray(tools) && tools.length && tools.every(t => t.name && t.inputSchema));
  console.log('MCP stdio initialized with', tools.length, 'tools');
} finally {
  clearTimeout(timer);
  lines.close();
  child.stdin.end();
  child.kill('SIGKILL');
}
