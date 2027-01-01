import test from 'node:test';
import assert from 'node:assert/strict';
import { postFactoryCompletion, formatFactoryCompletionMessage, sanitizeFactoryError } from '../factory-completion.js';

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
      if (path.includes('/compare/')) return { files: [{ filename: 'src/main.py' }] };
      if (path.includes('/pulls?')) return [{ html_url: 'https://github.com/yahea365/inventory-app/pull/7', head: { sha: 'a'.repeat(40) } }];
      throw new Error('unexpected GitHub path');
    },
    fetch: async (url, options) => {
      posted = { url: String(url), options, body: JSON.parse(options.body) };
      return { ok: true, status: 202, json: async () => ({ duplicate: false, task: { id: params.factoryTaskId, stage: 'INDEPENDENT_REVIEW', evidence: { implementation_pr_url: posted.body.pr_url } } }) };
    },
  });
  assert.equal(posted.body.has_implementation_changes, true);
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
  assert.match(message, /در انتظار بازبینی مستقل/);
  assert.match(message, /https:\/\/github\.com/);
  assert.doesNotMatch(sanitizeFactoryError('bad token ghp_abcdefghijklmnopqrstuvwxyz1234567890'), /ghp_/);
});
