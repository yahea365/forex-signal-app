import { readFile as defaultReadFile } from 'node:fs/promises';

const SHA_RE = /^[0-9a-f]{40,64}$/i;

export function sanitizeFactoryError(value) {
  return String(value || 'Agent execution failed')
    .replace(/(?:ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|bot\d+:[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,})/g, '[REDACTED]')
    .slice(0, 1200);
}

async function bridgeRequest(params, path, body, dependencies = {}) {
  const readFile = dependencies.readFile || defaultReadFile;
  const fetchImpl = dependencies.fetch || globalThis.fetch;
  const bridgeUrl = dependencies.bridgeUrl || process.env.FACTORY_BRIDGE_URL;
  const tokenFile = dependencies.tokenFile || process.env.FACTORY_BRIDGE_TOKEN_FILE;
  if (!bridgeUrl || !tokenFile || typeof fetchImpl !== 'function') {
    throw new Error('Factory Bridge configuration is unavailable');
  }
  const token = String(await readFile(tokenFile, 'utf8')).trim();
  if (!token) throw new Error('Factory Bridge token is empty');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetchImpl(new URL(path, bridgeUrl), {
      method: 'POST',
      headers: {
        Authorization: 'Bearer ' + token,
        'Content-Type': 'application/json',
        'X-Popebot-User-Id': String(params.userId || ''),
        'X-Popebot-Channel': String(params.channel || ''),
        'X-Popebot-Chat-Id': String(params.chatId || ''),
      },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || data.error || ('Factory Bridge HTTP ' + response.status));
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export async function attachFactoryWorkerJob(params, job, jobRole = 'audit', dependencies = {}) {
  const taskId = params.factoryTaskId;
  if (!taskId || !job?.agent_job_id || !job?.branch) throw new Error('Factory worker attachment data is incomplete');
  return bridgeRequest(params, '/tasks/' + encodeURIComponent(taskId) + '/worker-job', {
    job_role: jobRole,
    agent_job_id: job.agent_job_id,
    branch: job.branch,
    repo_full_name: params.repoFullName || params.repo,
  }, dependencies);
}

export async function blockFactoryTask(params, reason, dependencies = {}) {
  const taskId = params.factoryTaskId;
  if (!taskId) return { skipped: true };
  return bridgeRequest(params, '/tasks/' + encodeURIComponent(taskId) + '/block', {
    reason: sanitizeFactoryError(reason),
  }, dependencies);
}

export async function postFactoryCompletion(params, exitCode, errorMessage = '', dependencies = {}) {
  const taskId = params.factoryTaskId;
  const agentJobId = params.agentJobId;
  if (!taskId || !agentJobId) return { skipped: true };

  const repoFullName = params.repoFullName || params.repo;
  const parts = String(repoFullName || '').split('/');
  const owner = parts[0];
  const repo = parts[1];
  if (!owner || !repo || parts.length !== 2) throw new Error('Factory completion repository is invalid');

  const githubApi = dependencies.githubApi;
  const jobRole = params.factoryStage || 'implementation';
  let headSha = '';
  let prUrl = '';
  let hasImplementationChanges = false;
  let verificationError = '';
  let report = null;
  let testRunUrl = '';

  if (exitCode === 0 && typeof githubApi === 'function') {
    try {
      const ref = await githubApi('/repos/' + owner + '/' + repo + '/git/ref/heads/' + params.branch);
      headSha = String(ref?.object?.sha || '');
      if (!SHA_RE.test(headSha)) throw new Error('Agent branch SHA is unavailable');

      if (jobRole === 'implementation') {
        const base = encodeURIComponent(params.baseBranch || 'main');
        const compare = await githubApi('/repos/' + owner + '/' + repo + '/compare/' + base + '...' + encodeURIComponent(headSha));
        hasImplementationChanges = Array.isArray(compare?.files)
          && compare.files.some((file) => typeof file.filename === 'string' && !file.filename.startsWith('logs/'));
        const head = encodeURIComponent(owner + ':' + params.branch);
        const pulls = await githubApi('/repos/' + owner + '/' + repo + '/pulls?state=open&head=' + head + '&per_page=5');
        const pr = Array.isArray(pulls)
          ? pulls.find((item) => item.head?.sha === headSha) || pulls[0]
          : null;
        prUrl = String(pr?.html_url || '');
      } else if (jobRole === 'audit') {
        const baseSha = String(params.implementationSha || '');
        if (!SHA_RE.test(baseSha)) throw new Error('Implementation SHA is unavailable to the auditor');
        const compare = await githubApi('/repos/' + owner + '/' + repo + '/compare/' + encodeURIComponent(baseSha) + '...' + encodeURIComponent(headSha));
        const changedFiles = Array.isArray(compare?.files) ? compare.files : [];
        hasImplementationChanges = changedFiles.some((file) => typeof file.filename === 'string' && !file.filename.startsWith('logs/'));
        const reportPath = 'logs/' + agentJobId + '/audit-report.json';
        if (!changedFiles.some((file) => file.filename === reportPath)) throw new Error('Independent audit report was not committed');
        const file = await githubApi('/repos/' + owner + '/' + repo + '/contents/' + reportPath + '?ref=' + encodeURIComponent(params.branch));
        const decoded = Buffer.from(String(file?.content || '').replace(/\s/g, ''), 'base64').toString('utf8');
        report = JSON.parse(decoded);
        testRunUrl = 'https://github.com/' + repoFullName + '/blob/' + params.branch + '/' + reportPath;
      } else {
        throw new Error('Unsupported Factory job role: ' + jobRole);
      }
    } catch (error) {
      verificationError = sanitizeFactoryError(error?.message || error);
      hasImplementationChanges = jobRole === 'audit';
      report = null;
      prUrl = '';
      testRunUrl = '';
    }
  }

  const safeError = sanitizeFactoryError(errorMessage || verificationError);
  const payload = {
    agent_job_id: agentJobId,
    job_role: jobRole,
    branch: params.branch,
    repo_full_name: repoFullName,
    exit_code: Number.isInteger(exitCode) ? exitCode : null,
    head_sha: headSha,
    has_implementation_changes: hasImplementationChanges,
    pr_url: prUrl,
    summary: report?.summary || (exitCode === 0 ? 'Implementation agent finished.' : ''),
    error_message: exitCode === 0 ? verificationError : safeError,
    report,
    test_run_url: testRunUrl,
  };
  return bridgeRequest(params, '/tasks/' + encodeURIComponent(taskId) + '/agent-completion', payload, dependencies);
}

export function formatFactoryCompletionMessage(result) {
  if (!result || result.duplicate || result.skipped) return '';
  const task = result.task || {};
  const taskId = String(task.id || '').slice(0, 8);
  if (task.stage === 'INDEPENDENT_REVIEW') {
    return [
      'پیاده‌سازی پروژه به پایان رسید.',
      'وظیفه: ' + taskId,
      'بازبینی مستقل و آزمون‌های نهایی آغاز می‌شوند.',
      'هیچ ادغامی انجام نشده است.',
    ].join('\n');
  }
  if (task.stage === 'CHIEF_APPROVAL') {
    const pr = task.evidence?.implementation_pr_url;
    return [
      'بازبینی مستقل و آزمون‌های نهایی با موفقیت PASS شدند.',
      'وظیفه: ' + taskId,
      pr ? 'درخواست تغییرات: ' + pr : '',
      'وضعیت: در انتظار تصمیم Chief؛ ادغام خودکار انجام نشده است.',
      '/factory approve ' + task.id + ' <approval_ref>',
    ].filter(Boolean).join('\n');
  }
  if (task.stage === 'BLOCKED') {
    return [
      'اجرای پروژه یا ممیزی مستقل متوقف شد و به وضعیت BLOCKED رفت.',
      'وظیفه: ' + taskId,
      'برای مشاهده علت و گزارش اجرا از /factory logs استفاده کن.',
    ].join('\n');
  }
  return 'وضعیت وظیفه ' + taskId + ': ' + (task.stage || 'نامشخص');
}
