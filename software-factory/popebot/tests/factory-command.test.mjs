import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createServer } from 'node:http';

import { factoryCommand } from '../commands/factory.js';

const ctx = { userId: 'owner-user', channel: 'telegram', channelChatId: '123456789' };

async function withBridge(handler, run) {
  const dir = await mkdtemp(join(tmpdir(), 'popebot-factory-'));
  const tokenFile = join(dir, 'token');
  await writeFile(tokenFile, 'test-bridge-token', { mode: 0o600 });
  const server = createServer(async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    const parsed = body ? JSON.parse(body) : {};
    handler(req, res, parsed);
  });
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  const oldUrl = process.env.FACTORY_BRIDGE_URL;
  const oldToken = process.env.FACTORY_BRIDGE_TOKEN_FILE;
  process.env.FACTORY_BRIDGE_URL = `http://127.0.0.1:${port}`;
  process.env.FACTORY_BRIDGE_TOKEN_FILE = tokenFile;
  try {
    await run();
  } finally {
    if (oldUrl === undefined) delete process.env.FACTORY_BRIDGE_URL; else process.env.FACTORY_BRIDGE_URL = oldUrl;
    if (oldToken === undefined) delete process.env.FACTORY_BRIDGE_TOKEN_FILE; else process.env.FACTORY_BRIDGE_TOKEN_FILE = oldToken;
    await new Promise((resolve) => server.close(resolve));
    await rm(dir, { recursive: true, force: true });
  }
}

function json(res, status, data) {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(data));
}

test('help is local and does not call Bridge', async () => {
  const result = await factoryCommand({ args: ['help'], ctx });
  assert.equal(result.handled, true);
  assert.match(result.reply, /\/factory create/);
});

test('create sends a multi-project manifest with Telegram identity', async () => {
  await withBridge((req, res, body) => {
    assert.equal(req.method, 'POST');
    assert.equal(req.url, '/intake');
    assert.equal(req.headers.authorization, 'Bearer test-bridge-token');
    assert.equal(req.headers['x-popebot-user-id'], 'owner-user');
    assert.equal(req.headers['x-popebot-channel'], 'telegram');
    assert.equal(req.headers['x-popebot-chat-id'], '123456789');
    assert.equal(body.scope, 'FACTORY_PROJECT');
    assert.equal(body.project_id, 'inventory-app');
    json(res, 202, {
      status: 'accepted',
      task: { id: '12345678-aaaa', project_id: 'inventory-app', stage: 'INTAKE', title: 'Create project inventory-app', version: 1 },
    });
  }, async () => {
    const result = await factoryCommand({
      args: ['create', 'inventory-app', 'Build a stock management system'],
      normalized: { metadata: { messageId: 77 } },
      ctx,
    });
    assert.match(result.reply, /درخواست کارخانه ثبت شد/);
    assert.match(result.reply, /inventory-app/);
  });
});

test('Chief cancel reads version before posting the transition', async () => {
  let calls = 0;
  await withBridge((req, res, body) => {
    calls += 1;
    if (req.method === 'GET') {
      json(res, 200, { task: { id: 'task-12345678', version: 3, stage: 'IMPLEMENTATION' } });
    } else {
      assert.equal(req.url, '/tasks/task-12345678/cancel');
      assert.equal(body.expected_version, 3);
      assert.equal(body.reason, 'owner stop');
      json(res, 200, { task: { id: 'task-12345678', project_id: 'imi', stage: 'CANCELLED', title: 'x', version: 4 } });
    }
  }, async () => {
    const result = await factoryCommand({ args: ['cancel', 'task-12345678', 'owner', 'stop'], ctx });
    assert.equal(calls, 2);
    assert.match(result.reply, /وظیفه لغو شد/);
  });
});

test('unverified channels cannot invoke Factory commands', async () => {
  const result = await factoryCommand({
    args: ['projects'],
    ctx: { userId: 'u', channel: 'web', channelChatId: '1' },
  });
  assert.match(result.reply, /فقط از کانال Telegram/);
});
