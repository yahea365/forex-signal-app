import test from 'node:test';
import assert from 'node:assert/strict';
import { postFactoryCompletion, attachFactoryWorkerJob, buildFactoryAuditPrompt, formatFactoryCompletionMessage, sanitizeFactoryError } from '../factory-completion.js';

const params = {
  factoryTaskId: 'task-12345678',
  agentJobId: '12345678-1234-1234-1234-123456789abc',
  repo: 'yahea365/inventory-app',
  repoFullName: 'yahea365/inventory-app',
  branch: 'agent-job/12345678-1234-1234-1234-123456789abc',
  baseBranch: 'main',
};

test('posts completion only after verifying source changes and a matching PR', async () => {
  let posted;
  const result = await postFactoryCompletion(params, 0, '', {
    bridgeUrl: 'http://127.0.0.1:8091',
    tokenFile: '/unused',
    readFile: async () => 'bridge-secret',
    githubApi: async (path) => {
      if (path.includes('/git/ref/heads/')) return { object: { sha: 'a'.repeat(40) } };
      if (path.includes('/compare/')) return { files: [{ filename: 'src/main.py' }, { filename: 'docs/architecture.md' }, { filename: 'docs/implementation-plan.md' }] };
      if (path.includes('/pulls?')) return [{ html_url: 'https://github.com/yahea365/inventory-app/pull/7', head: { sha: 'a'.repeat(40) } }];
      throw new Error('unexpected GitHub path');
    },
    fetch: async (url, options) => {
      posted = { url: String(url), options, body: JSON.parse(options.body) };
      return { ok: true, status: 202, json: async () => ({ duplicate: false, task: { id: params.factoryTaskId, stage: 'INDEPENDENT_REVIEW', evidence: { implementation_pr_url: posted.body.pr_url } } }) };
    },
  });
  assert.equal(posted.body.has_implementation_changes, true);
  assert.equal(posted.body.design_evidence, true);
  assert.equal(posted.body.head_sha, 'a'.repeat(40));
  assert.equal(posted.body.pr_url, 'https://github.com/yahea365/inventory-app/pull/7');
  assert.equal(posted.options.headers.Authorization, 'Bearer bridge-secret');
  assert.equal(result.task.stage, 'INDEPENDENT_REVIEW');
});

test('does not claim successful implementation without source changes and PR', async () => {
  let posted;
  const result = await postFactoryCompletion(params, 0, '', {
    bridgeUrl: 'http://127.0.0.1:8091',
    tokenFile: '/unused',
    readFile: async () => 'bridge-secret',
    githubApi: async (path) => {
      if (path.includes('/git/ref/heads/')) return { object: { sha: 'b'.repeat(40) } };
      if (path.includes('/compare/')) return { files: [{ filename: 'logs/job.jsonl' }] };
      if (path.includes('/pulls?')) return [];
      throw new Error('unexpected GitHub path');
    },
    fetch: async (_url, options) => {
      posted = JSON.parse(options.body);
      return { ok: true, status: 202, json: async () => ({ duplicate: false, task: { id: params.factoryTaskId, stage: 'BLOCKED' } }) };
    },
  });
  assert.equal(posted.has_implementation_changes, false);
  assert.equal(posted.pr_url, '');
  assert.equal(result.task.stage, 'BLOCKED');
});

test('formats a plain Persian completion message and redacts credential-shaped errors', () => {
  const message = formatFactoryCompletionMessage({
    duplicate: false,
    task: { id: params.factoryTaskId, stage: 'INDEPENDENT_REVIEW', evidence: { implementation_pr_url: 'https://github.com/yahea365/inventory-app/pull/7' } },
  });
  assert.match(message, /بازبینی مستقل و آزمون‌های نهایی آغاز می‌شوند/);
  assert.match(message, /https:\/\/github\.com/);
  assert.doesNotMatch(sanitizeFactoryError('bad token ghp_abcdefghijklmnopqrstuvwxyz1234567890'), /ghp_/);
});


test('posts an independent audit and QA report against the exact implementation SHA', async () => {
  const auditId = '12345678-1234-1234-1234-123456789abc';
  const auditParams = {
    ...params,
    agentJobId: auditId,
    branch: 'agent-job/' + auditId,
    baseBranch: 'agent-job/implementation',
    factoryStage: 'audit',
    implementationSha: 'c'.repeat(40),
  };
  const report = {
    schema_version: 1,
    design_status: 'PASS',
    reviewed_sha: auditParams.implementationSha,
    tested_sha: auditParams.implementationSha,
    review_status: 'PASS',
    qa_status: 'PASS',
    summary: 'Independent review and QA passed.',
    findings: [],
    blockers: [],
    commands: ['npm test'],
    results: [{ command: 'npm test', status: 'PASS' }],
  };
  let posted;
  const result = await postFactoryCompletion(auditParams, 0, '', {
    bridgeUrl: 'http://127.0.0.1:8091',
    tokenFile: '/unused',
    readFile: async () => 'bridge-secret',
    githubApi: async (path) => {
      if (path.includes('/git/ref/heads/')) return { object: { sha: 'd'.repeat(40) } };
      if (path.includes('/compare/')) return { files: [{ filename: 'logs/' + auditId + '/agent-job.config.json' }, { filename: 'logs/' + auditId + '/audit-report.json' }] };
      if (path.includes('/contents/')) return { content: Buffer.from(JSON.stringify(report)).toString('base64') };
      throw new Error('unexpected GitHub path');
    },
    fetch: async (_url, options) => {
      posted = JSON.parse(options.body);
      return { ok: true, status: 202, json: async () => ({ duplicate: false, task: { id: params.factoryTaskId, stage: 'CHIEF_APPROVAL' } }) };
    },
  });
  assert.equal(posted.job_role, 'audit');
  assert.equal(posted.has_implementation_changes, false);
  assert.equal(posted.report.reviewed_sha, auditParams.implementationSha);
  assert.match(posted.test_run_url, /audit-report\.json$/);
  assert.equal(result.task.stage, 'CHIEF_APPROVAL');
});

test('attaches an audit worker using the existing owner-scoped Bridge route', async () => {
  let posted;
  const job = { agent_job_id: '22345678-1234-1234-1234-123456789abc', branch: 'agent-job/22345678-1234-1234-1234-123456789abc' };
  await attachFactoryWorkerJob(params, job, 'audit', {
    bridgeUrl: 'http://127.0.0.1:8091',
    tokenFile: '/unused',
    readFile: async () => 'bridge-secret',
    fetch: async (_url, options) => {
      posted = { headers: options.headers, body: JSON.parse(options.body) };
      return { ok: true, status: 202, json: async () => ({ task: { stage: 'INDEPENDENT_REVIEW' } }) };
    },
  });
  assert.equal(posted.headers['X-Popebot-User-Id'], '');
  assert.equal(posted.body.job_role, 'audit');
  assert.equal(posted.body.agent_job_id, job.agent_job_id);
});

test('completion notification identifies Chief approval as the final gate', () => {
  const message = formatFactoryCompletionMessage({
    duplicate: false,
    task: { id: 'task-12345678', stage: 'CHIEF_APPROVAL', evidence: { implementation_pr_url: 'https://github.com/yahea365/inventory-app/pull/7' } },
  });
  assert.match(message, /در انتظار تصمیم Chief/);
  assert.match(message, /factory approve/);
});


test('builds a strict read-only audit prompt bound to the implementation SHA and report path', () => {
  const jobId = '32345678-1234-1234-1234-123456789abc';
  const prompt = buildFactoryAuditPrompt(
    { implementation_sha: 'e'.repeat(40), evidence: { implementation: { branch: 'agent-job/impl-branch' } } },
    { repoFullName: 'yahea365/inventory-app', baseBranch: 'main' },
    jobId,
  );
  assert.match(prompt, /read-only/i);
  assert.match(prompt, new RegExp('e'.repeat(40)));
  assert.ok(prompt.includes('logs/' + jobId + '/audit-report.json'));
  assert.match(prompt, /do not edit/i);
  assert.match(prompt, /docs\/architecture\.md/);
  assert.match(prompt, /docs\/implementation-plan\.md/);
  assert.match(prompt, /design_status/);
});
