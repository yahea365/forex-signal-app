import { readFile as defaultReadFile } from 'node:fs/promises';

const SHA_RE = /^[0-9a-f]{40,64}$/i;

export function sanitizeFactoryError(value) {
  return String(value || 'Agent execution failed')
    .replace(/(?:ghp_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|bot\d+:[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{20,})/g, '[REDACTED]')
    .slice(0, 1200);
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

  const readFile = dependencies.readFile || defaultReadFile;
  const fetchImpl = dependencies.fetch || globalThis.fetch;
  const githubApi = dependencies.githubApi;
  const bridgeUrl = dependencies.bridgeUrl || process.env.FACTORY_BRIDGE_URL;
  const tokenFile = dependencies.tokenFile || process.env.FACTORY_BRIDGE_TOKEN_FILE;
  if (!bridgeUrl || !tokenFile || typeof fetchImpl !== 'function') {
    throw new Error('Factory completion Bridge configuration is unavailable');
  }
  const token = String(await readFile(tokenFile, 'utf8')).trim();
  if (!token) throw new Error('Factory completion Bridge token is empty');

  let headSha = '';
  let prUrl = '';
  let hasImplementationChanges = false;
  let verificationError = '';
  if (exitCode === 0 && typeof githubApi === 'function') {
    try {
      const ref = await githubApi('/repos/' + owner + '/' + repo + '/git/ref/heads/' + params.branch);
      headSha = String(ref?.object?.sha || '');
      if (!SHA_RE.test(headSha)) throw new Error('Agent branch SHA is unavailable');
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
    } catch (error) {
      verificationError = sanitizeFactoryError(error?.message || error);
      hasImplementationChanges = false;
      prUrl = '';
    }
  }

  const safeError = sanitizeFactoryError(errorMessage || verificationError);
  const payload = {
    agent_job_id: agentJobId,
    branch: params.branch,
    repo_full_name: repoFullName,
    exit_code: Number.isInteger(exitCode) ? exitCode : null,
    head_sha: headSha,
    has_implementation_changes: hasImplementationChanges,
    pr_url: prUrl,
    summary: exitCode === 0 ? 'Implementation agent finished.' : '',
    error_message: exitCode === 0 ? verificationError : safeError,
  };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetchImpl(
      new URL('/tasks/' + encodeURIComponent(taskId) + '/agent-completion', bridgeUrl),
      {
        method: 'POST',
        headers: {
          Authorization: 'Bearer ' + token,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
        signal: controller.signal,
      },
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.message || data.error || ('Factory Bridge HTTP ' + response.status));
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export function formatFactoryCompletionMessage(result) {
  if (!result || result.duplicate || result.skipped) return '';
  const task = result.task || {};
  const taskId = String(task.id || '').slice(0, 8);
  if (task.stage === 'INDEPENDENT_REVIEW') {
    const pr = task.evidence?.implementation_pr_url;
    return [
      'پیاده‌سازی پروژه به پایان رسید.',
      'وظیفه: ' + taskId,
      'وضعیت: در انتظار بازبینی مستقل و آزمون نهایی.',
      pr ? 'درخواست تغییرات: ' + pr : '',
      'هیچ ادغامی انجام نشده است؛ تأیید Chief همچنان الزامی است.',
    ].filter(Boolean).join('\n');
  }
  if (task.stage === 'BLOCKED') {
    return [
      'اجرای پروژه متوقف شد و به وضعیت BLOCKED رفت.',
      'وظیفه: ' + taskId,
      'برای مشاهده علت و گزارش اجرا از /factory logs استفاده کن.',
    ].join('\n');
  }
  return 'وضعیت وظیفه ' + taskId + ': ' + (task.stage || 'نامشخص');
}
