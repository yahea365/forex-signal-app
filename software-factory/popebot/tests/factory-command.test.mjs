import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createServer } from 'node:http';

import { factoryCommand } from '../commands/factory.js';
import { normalizeFactoryIntent } from '../telegram-response.js';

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

test('create provisions a private project repo and starts the native agent job', async () => {
  const agentJobId = '12345678-1234-1234-1234-123456789abc';
  let attached = false;
  await withBridge((req, res, body) => {
    assert.equal(req.headers.authorization, 'Bearer test-bridge-token');
    assert.equal(req.headers['x-popebot-user-id'], 'owner-user');
    assert.equal(req.headers['x-popebot-channel'], 'telegram');
    assert.equal(req.headers['x-popebot-chat-id'], '123456789');
    if (req.url === '/chief/status') {
      assert.equal(req.method, 'GET');
      json(res, 200, { is_chief: true });
      return;
    }
    if (req.url === '/intake') {
      assert.equal(req.method, 'POST');
      assert.equal(body.scope, 'FACTORY_PROJECT');
      assert.equal(body.project_id, 'inventory-app');
      assert.equal(body.repo_full_name, 'yahea365/inventory-app');
      json(res, 202, {
        status: 'accepted',
        task: {
          id: 'task-12345678', project_id: 'inventory-app',
          repo_full_name: 'yahea365/inventory-app', stage: 'INTAKE',
          title: 'Build inventory-app', version: 1,
        },
      });
      return;
    }
    if (req.url === '/tasks/task-12345678/agent-job') {
      assert.equal(req.method, 'POST');
      assert.equal(body.agent_job_id, agentJobId);
      assert.equal(body.branch, `agent-job/${agentJobId}`);
      attached = true;
      json(res, 200, {
        task: {
          id: 'task-12345678', project_id: 'inventory-app',
          repo_full_name: 'yahea365/inventory-app', stage: 'SPECIFICATION',
          title: 'Build inventory-app', version: 2,
          agent_job_id: agentJobId, agent_job_branch: `agent-job/${agentJobId}`,
        },
      });
      return;
    }
    json(res, 404, { error: 'unexpected_path' });
  }, async () => {
    let created = false;
    let started = false;
    const dependencies = {
      repoOwner: 'yahea365',
      defaultRepo: 'forex-signal-app',
      getDefaultBranch: async () => null,
      createRepository: async (name) => ({
        full_name: `yahea365/${name}`, default_branch: 'main',
      }),
      createAgentJob: async (prompt, options) => {
        created = true;
        assert.match(prompt, /Factory task ID: task-12345678/);
        assert.equal(options.repoFullName, 'yahea365/inventory-app');
        assert.equal(options.baseBranch, 'main');
        assert.equal(options.factoryTaskId, 'task-12345678');
        assert.equal(options.projectId, 'inventory-app');
        assert.equal(options.scope, 'agents/software-factory');
        assert.equal(options.deferLaunch, true);
        assert.equal(options.channel, 'telegram');
        assert.equal(options.chatId, '123456789');
        return { agent_job_id: agentJobId, branch: `agent-job/${agentJobId}`, start: async () => { assert.equal(attached, true); started = true; } };
      },
      github: {},
      docker: {},
    };
    const result = await factoryCommand({
      args: ['create', 'inventory-app', 'Build a stock management system'],
      normalized: { metadata: { messageId: 77 } },
      ctx,
      dependencies,
    });
    assert.equal(created, true);
    assert.equal(attached, true);
    assert.equal(started, true);
    assert.match(result.reply, /عامل اجرایی شروع به کار کرد/);
    assert.match(result.reply, /inventory-app/);
  });
});

test('create refuses non-Chief users before creating a GitHub repository', async () => {
  let repositoryCreated = false;
  await withBridge((req, res) => {
    assert.equal(req.url, '/chief/status');
    json(res, 200, { is_chief: false });
  }, async () => {
    const result = await factoryCommand({
      args: ['create', 'unauthorized-app', 'Build a private application'],
      ctx,
      dependencies: {
        repoOwner: 'yahea365',
        defaultRepo: 'forex-signal-app',
        createRepository: async () => { repositoryCreated = true; throw new Error('must not run'); },
        getDefaultBranch: async () => null,
      },
    });
    assert.equal(repositoryCreated, false);
    assert.match(result.reply, /Chief authorization is required/);
  });
});

test('duplicate Telegram intake never launches a second agent job', async () => {
  let launched = false;
  await withBridge((req, res) => {
    if (req.url === '/chief/status') {
      json(res, 200, { is_chief: true });
      return;
    }
    if (req.url === '/intake') {
      json(res, 200, {
        status: 'duplicate',
        task: { id: 'task-duplicate', project_id: 'inventory-app', repo_full_name: 'yahea365/inventory-app', stage: 'INTAKE', title: 'Inventory app', version: 1 },
      });
      return;
    }
    json(res, 404, { error: 'unexpected_path' });
  }, async () => {
    const result = await factoryCommand({
      args: ['create', 'inventory-app', 'Build a stock management system'],
      normalized: { metadata: { messageId: 77 } },
      ctx,
      dependencies: {
        repoOwner: 'yahea365',
        defaultRepo: 'forex-signal-app',
        getDefaultBranch: async () => 'main',
        createAgentJob: async () => { launched = true; throw new Error('duplicate job launched'); },
      },
    });
    assert.equal(launched, false);
    assert.match(result.reply, /قبلاً ثبت شده است/);
  });
});

test('Chief cancel stops both implementation and independent audit containers', async () => {
  const stopped = [];
  const task = {
    id: 'task-12345678',
    stage: 'INDEPENDENT_REVIEW',
    version: 3,
    agent_job_id: '12345678-1234-1234-1234-123456789abc',
    evidence: { audit_job: { agent_job_id: '22345678-1234-1234-1234-123456789abc' } },
  };
  await withBridge((req, res) => {
    if (req.method === 'GET') {
      json(res, 200, { task });
      return;
    }
    json(res, 200, { task: { ...task, stage: 'CANCELLED', version: 4 } });
  }, async () => {
    const result = await factoryCommand({
      args: ['cancel', 'task-12345678', 'owner stop'],
      ctx,
      dependencies: {
        createAgentJob: async () => ({}),
        github: {
          getAgentJobStatus: async (id) => ({
            agent_jobs: [{ agent_job_id: id, container_name: id + '-container' }],
          }),
        },
        docker: { stopContainer: async (name) => { stopped.push(name); } },
      },
    });
    assert.equal(stopped.length, 2);
    assert.match(result.reply, /توقف عامل‌های مرتبط درخواست شد/);
  });
});

test('factory logs fetches the JSONL file after listing its directory', async () => {
  const task = {
    id: 'task-12345678',
    stage: 'IMPLEMENTATION',
    version: 2,
    repo_full_name: 'yahea365/inventory-app',
    agent_job_id: '32345678-1234-1234-1234-123456789abc',
    agent_job_branch: 'agent-job/32345678-1234-1234-1234-123456789abc',
    evidence: {},
  };
  const logText = '{"type":"text","text":"build completed"}';
  const logRequests = [];
  await withBridge((req, res) => {
    if (req.url === '/tasks/task-12345678') {
      json(res, 200, { task });
      return;
    }
    if (req.url === '/tasks/task-12345678/events') {
      json(res, 200, { events: [] });
      return;
    }
    json(res, 404, { error: 'unexpected_path' });
  }, async () => {
    const result = await factoryCommand({
      args: ['logs', 'task-12345678'],
      ctx,
      dependencies: {
        createAgentJob: async () => ({}),
        githubApi: async (path) => {
          logRequests.push(path);
          if (path.includes('/git/ref/heads/')) return { object: { sha: 'a'.repeat(40) } };
          if (path.includes('/contents/logs/32345678-1234-1234-1234-123456789abc?')) {
            return [{ path: 'logs/32345678-1234-1234-1234-123456789abc/agent.jsonl', name: 'agent.jsonl' }];
          }
          if (path.includes('/contents/logs/32345678-1234-1234-1234-123456789abc/agent.jsonl?')) {
            return { content: Buffer.from(logText).toString('base64') };
          }
          throw new Error('unexpected GitHub API path: ' + path);
        },
      },
    });
    assert.equal(logRequests.length, 3);
    assert.match(result.reply, /build completed/);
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


test('native command registry imports and registers Factory after authentication', async () => {
  const source = await readFile(new URL('../commands/index.js', import.meta.url), 'utf8');
  assert.match(source, /import \{ factoryCommand \} from '\.\/factory\.js'/);
  assert.match(source, /POST_AUTH\s*=\s*\{[\s\S]*factory:\s*factoryCommand/);
  assert.match(source, /dispatchCommand/);
});

test('Factory command refuses to operate before Telegram identity verification', async () => {
  const result = await factoryCommand({
    args: ['help'],
    ctx: { userId: null, channel: 'telegram', channelChatId: '123456789' },
  });
  assert.equal(result.handled, true);
  assert.match(result.reply, /با \/verify/);
});


test('natural-language status request returns last completed step and next executable action', async () => {
  const task = {
    id: 'task-12345678',
    project_id: 'inventory-app',
    repo_full_name: 'yahea365/inventory-app',
    stage: 'INDEPENDENT_REVIEW',
    title: 'Build inventory app',
    version: 4,
    agent_job_id: '12345678-1234-1234-1234-123456789abc',
    agent_job_branch: 'agent-job/12345678-1234-1234-1234-123456789abc',
    evidence: { implementation_pr_url: 'https://github.com/yahea365/inventory-app/pull/7' },
  };
  await withBridge((req, res) => {
    if (req.url === '/tasks/task-12345678' && req.method === 'GET') {
      json(res, 200, { task });
      return;
    }
    if (req.url === '/tasks/task-12345678/events' && req.method === 'GET') {
      json(res, 200, { events: [{ action: 'AGENT_IMPLEMENTATION_COMPLETED', created_at: '2027-01-01T08:00:00Z' }] });
      return;
    }
    json(res, 404, { error: 'unexpected_path' });
  }, async () => {
    const normalized = normalizeFactoryIntent('لطفاً وضعیت کارخانه و آخرین مرحله تکمیل‌شده را گزارش بده.', 905);
    assert.equal(normalized, '/factory status');
    const result = await factoryCommand({
      args: ['status', 'task-12345678'],
      ctx,
      dependencies: {
        createAgentJob: async () => ({}),
        github: {
          getAgentJobStatus: async () => ({ agent_jobs: [{ status: 'completed' }] }),
          getDefaultBranch: async () => 'main',
          githubApi: async () => ({}),
        },
        docker: { stopContainer: async () => {} },
      },
    });
    assert.match(result.reply, /آخرین مرحله تکمیل‌شده: پیاده‌سازی تکمیل و PR ثبت شد/);
    assert.match(result.reply, /گام بعدی: ممیزی مستقل کد و اجرای آزمون‌های نهایی/);
    assert.match(result.reply, /وضعیت عامل: completed/);
    assert.match(result.reply, /https:\/\/github\.com\/yahea365\/inventory-app\/pull\/7/);
  });
});

test('Chief retry at INDEPENDENT_REVIEW restarts the separate audit worker, not implementation', async () => {
  let started = false;
  const task = {
    id: 'task-12345678',
    project_id: 'inventory-app',
    repo_full_name: 'yahea365/inventory-app',
    stage: 'BLOCKED',
    title: 'Build inventory app',
    version: 5,
    agent_job_id: null,
    evidence: {
      implementation_sha: 'e'.repeat(40),
      implementation: {
        head_sha: 'e'.repeat(40),
        branch: 'agent-job/implementation-branch',
        base_branch: 'main',
      },
      implementation_pr_url: 'https://github.com/yahea365/inventory-app/pull/7',
    },
  };
  await withBridge((req, res, body) => {
    if (req.url === '/tasks/task-12345678' && req.method === 'GET') {
      json(res, 200, { task });
      return;
    }
    if (req.url === '/tasks/task-12345678/retry' && req.method === 'POST') {
      assert.equal(body.target_stage, 'INDEPENDENT_REVIEW');
      assert.equal(body.reason, 'rerun audit');
      json(res, 200, { task: { ...task, stage: 'INDEPENDENT_REVIEW', version: 6 } });
      return;
    }
    json(res, 404, { error: 'unexpected_path' });
  }, async () => {
    const result = await factoryCommand({
      args: ['retry', 'task-12345678', 'INDEPENDENT_REVIEW', 'rerun', 'audit'],
      ctx,
      dependencies: {
        createAgentJob: async () => ({}),
        getDefaultBranch: async () => 'main',
        startFactoryAuditWorker: async (retriedTask, params) => {
          assert.equal(retriedTask.stage, 'INDEPENDENT_REVIEW');
          assert.equal(params.baseBranch, 'main');
          assert.equal(params.repoFullName, 'yahea365/inventory-app');
          started = true;
          return { agent_job_id: 'audit-job' };
        },
        github: { getDefaultBranch: async () => 'main', getAgentJobStatus: async () => ({ agent_jobs: [] }), githubApi: async () => ({}) },
        docker: { stopContainer: async () => {} },
      },
    });
    assert.equal(started, true);
    assert.match(result.reply, /ممیزی مستقل و آزمون‌های نهایی دوباره آغاز شدند/);
  });
});
