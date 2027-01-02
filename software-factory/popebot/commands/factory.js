import { randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';

const DEFAULT_BRIDGE_URL = 'http://172.18.0.1:8091';
const DEFAULT_TOKEN_FILE = '/run/secrets/imi-factory-bridge-token';
const RETRY_STAGES = new Set([
  'INTAKE', 'SPECIFICATION', 'ARCHITECTURE',
  'IMPLEMENTATION', 'INDEPENDENT_REVIEW', 'TESTING',
]);

class BridgeError extends Error {
  constructor(code, message, status) {
    super(message || code);
    this.code = code || 'bridge_error';
    this.status = status || 500;
  }
}

async function bridgeRequest(path, ctx, options = {}) {
  const baseUrl = process.env.FACTORY_BRIDGE_URL || DEFAULT_BRIDGE_URL;
  const tokenFile = process.env.FACTORY_BRIDGE_TOKEN_FILE || DEFAULT_TOKEN_FILE;
  let token;
  try {
    token = (await readFile(tokenFile, 'utf8')).trim();
  } catch {
    throw new BridgeError('bridge_not_connected', 'Factory Bridge is not connected.');
  }
  if (!token) throw new BridgeError('bridge_not_connected', 'Factory Bridge is not connected.');

  const headers = {
    Authorization: `Bearer ${token}`,
    'Content-Type': 'application/json',
    'X-Popebot-User-Id': String(ctx.userId || ''),
    'X-Popebot-Channel': String(ctx.channel || ''),
    'X-Popebot-Chat-Id': String(ctx.channelChatId || ''),
  };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(new URL(path, baseUrl), {
      method: options.method || 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new BridgeError(data.error || 'bridge_error', data.message || data.error || `HTTP ${response.status}`, response.status);
    }
    return data;
  } catch (error) {
    if (error instanceof BridgeError) throw error;
    throw new BridgeError('bridge_unreachable', 'Factory Bridge is temporarily unreachable.');
  } finally {
    clearTimeout(timer);
  }
}

async function loadTools(dependencies = {}) {
  const githubCall = (name) => async (...args) => {
    const github = dependencies.github || await import('../../tools/github.js');
    const fn = dependencies[name] || github[name];
    if (typeof fn !== 'function') throw new BridgeError('github_tool_unavailable', `GitHub tool ${name} is unavailable.`);
    return fn(...args);
  };
  const createAgentJob = dependencies.createAgentJob || (async (...args) => {
    const mod = await import('../../tools/create-agent-job.js');
    return mod.createAgentJob(...args);
  });
  const stopContainer = dependencies.stopContainer || (async (...args) => {
    const docker = dependencies.docker || await import('../../tools/docker.js');
    if (typeof docker.stopContainer !== 'function') throw new BridgeError('docker_tool_unavailable');
    return docker.stopContainer(...args);
  });
  return {
    createAgentJob,
    startFactoryAuditWorker: dependencies.startFactoryAuditWorker || null,
    createRepository: dependencies.createRepository || githubCall('createRepository'),
    getDefaultBranch: dependencies.getDefaultBranch || githubCall('getDefaultBranch'),
    getAgentJobStatus: dependencies.getAgentJobStatus || githubCall('getAgentJobStatus'),
    githubApi: dependencies.githubApi || githubCall('githubApi'),
    stopContainer,
  };
}

async function resolveRepo(projectId, tools, dependencies = {}) {
  const owner = dependencies.repoOwner || process.env.GH_OWNER;
  const defaultRepo = dependencies.defaultRepo || process.env.GH_REPO;
  if (!owner || !defaultRepo) throw new BridgeError('github_repo_unconfigured');

  if (projectId === 'imi' || projectId === 'software-factory') {
    const repoFullName = `${owner}/${defaultRepo}`;
    const baseBranch = projectId === 'software-factory'
      ? (dependencies.factoryBaseBranch || process.env.FACTORY_BASE_BRANCH || 'main')
      : ((await tools.getDefaultBranch(repoFullName)) || 'main');
    return { repoFullName, baseBranch };
  }

  let repoFullName = `${owner}/${projectId}`;
  let baseBranch = await tools.getDefaultBranch(repoFullName);
  if (!baseBranch) {
    const created = await tools.createRepository(projectId);
    repoFullName = created.full_name;
    baseBranch = created.default_branch;
  }
  if (!baseBranch) throw new BridgeError('github_repository_unavailable');
  return { repoFullName, baseBranch };
}

function buildAgentPrompt(task, baseBranch = 'main') {
  return [
    '# Software Factory execution task',
    `Factory task ID: ${task.id}`,
    `Project ID: ${task.project_id}`,
    `Repository: ${task.repo_full_name}`,
    `Base branch: ${baseBranch}`,
    `Task title: ${task.title}`,
    '',
    '## Goal',
    task.goal,
    '',
    '## Required execution',
    '1. Inspect the repository and its existing conventions before editing.',
    '2. Build the requested product as a complete, maintainable software project.',
    '3. Add automated tests, validation, setup documentation, and a concise delivery guide.',
    '4. Run the tests and report exact commands and results; never claim an unrun test passed.',
    '5. Keep changes scoped to this project. Do not change unrelated repositories or credentials.',
    '6. Do not merge the branch. Create a pull request against the supplied base branch and include evidence.',
    '7. Do not create another dispatcher, task database, or alternate Factory control plane.',
    '8. Preserve existing components and make changes additive unless the task explicitly requires otherwise.',
    '',
    '## Completion report',
    'Include implementation summary, changed paths, test evidence, known limitations, and the pull-request URL.',
  ].join('\n');
}

function helpText() {
  return [
    'دستورهای کارخانه:',
    '/factory projects',
    '/factory create <project_id> <goal>',
    '/factory status [task_id]',
    '/factory logs <task_id>',
    '/factory cancel <task_id> <reason>',
    '/factory retry <task_id> [stage] <reason>',
    '/factory approve <task_id> <approval_ref>',
    '/factory whoami',
    '/factory register-chief <one-time-code>',
  ].join('\n');
}

function shortId(id) {
  return String(id || '').slice(0, 8);
}

function nextStepForStage(stage) {
  return ({
    INTAKE: 'تکمیل مشخصات و تعیین دامنه',
    SPECIFICATION: 'تکمیل مشخصات فنی و آماده‌سازی پیاده‌سازی',
    ARCHITECTURE: 'تکمیل معماری و شروع پیاده‌سازی',
    IMPLEMENTATION: 'اجرای عامل پیاده‌سازی و ساخت PR',
    INDEPENDENT_REVIEW: 'ممیزی مستقل کد و اجرای آزمون‌های نهایی',
    TESTING: 'تکمیل QA و ثبت شواهد آزمون',
    CHIEF_APPROVAL: 'تصمیم Chief درباره PR و مدارک QA',
    READY_FOR_MERGE: 'تحویل PR؛ ادغام فقط با مجوز صریح',
    BLOCKED: 'بررسی لاگ‌ها و تلاش مجدد توسط Chief',
    CANCELLED: 'وظیفه متوقف شده است',
  })[stage] || 'بررسی مرحله و تعیین اقدام بعدی';
}

function lastStepForAction(action) {
  return ({
    TASK_CREATED: 'درخواست پروژه ثبت شد',
    AGENT_JOB_ATTACHED: 'عامل پیاده‌سازی به وظیفه متصل شد',
    AGENT_IMPLEMENTATION_COMPLETED: 'پیاده‌سازی تکمیل و PR ثبت شد',
    AGENT_IMPLEMENTATION_FAILED: 'اجرای پیاده‌سازی ناموفق بود',
    AUDIT_JOB_ATTACHED: 'عامل مستقل ممیزی و QA آغاز شد',
    INDEPENDENT_AUDIT_AND_QA_COMPLETED: 'بازبینی مستقل و آزمون‌ها PASS شدند',
    INDEPENDENT_AUDIT_AND_QA_FAILED: 'بازبینی مستقل یا QA ناموفق بود',
    CHIEF_APPROVED: 'Chief مدارک را تأیید کرد',
    TASK_RETRIED: 'تلاش مجدد ثبت شد',
  })[action] || String(action || 'اقدام ثبت‌شده');
}

function formatTask(task) {
  const evidence = task.evidence || {};
  const pr = evidence.implementation_pr_url || '';
  const auditJob = evidence.audit_job;
  const lines = [
    'شناسه: ' + shortId(task.id),
    'پروژه: ' + (task.project_id || 'نامشخص'),
    'مرحله: ' + task.stage,
    'عنوان: ' + task.title,
    task.repo_full_name ? 'مخزن: ' + task.repo_full_name : '',
    task.agent_job_id ? 'عامل پیاده‌سازی: ' + shortId(task.agent_job_id) : 'عامل پیاده‌سازی: هنوز شروع نشده',
    task.agent_job_branch ? 'شاخه پیاده‌سازی: ' + task.agent_job_branch : '',
    auditJob?.agent_job_id ? 'عامل ممیزی: ' + shortId(auditJob.agent_job_id) + ' (' + (auditJob.status || 'queued') + ')' : '',
    pr ? 'PR: ' + pr : '',
    'گام بعدی: ' + nextStepForStage(task.stage),
    'نسخه: ' + task.version,
  ];
  return lines.filter(Boolean).join('\n');
}

function errorReply(error) {
  switch (error.code) {
    case 'bridge_not_connected':
      return 'اتصال Factory Bridge هنوز برقرار نیست.';
    case 'bridge_unreachable':
      return 'Factory Bridge فعلاً در دسترس نیست.';
    case 'unauthorized':
      return 'احراز هویت اتصال Factory ناموفق بود.';
    case 'chief_authorization_required':
      return 'این عملیات فقط برای Chief ثبت‌شده مجاز است.';
    case 'task_owner_required':
      return 'این وظیفه متعلق به حساب شما نیست.';
    case 'chief_already_registered':
      return 'Chief قبلاً ثبت شده است.';
    case 'registration_code_invalid':
    case 'registration_not_available':
      return 'کد ثبت Chief نامعتبر یا منقضی شده است.';
    case 'task_not_found':
      return 'وظیفه پیدا نشد.';
    case 'task_not_blocked':
      return 'فقط وظایف BLOCKED قابل تلاش مجدد هستند.';
    case 'approval_evidence_incomplete':
      return 'مدارک QA و بازبینی مستقل برای تأیید کامل نیست.';
    case 'task_not_ready_for_approval':
      return 'وظیفه هنوز در مرحله تأیید Chief نیست.';
    case 'stale_task_version':
      return 'وضعیت وظیفه تغییر کرده؛ دوباره status بگیر.';
    case 'github_repo_unconfigured':
      return 'اتصال GitHub برای ساخت مخزن پروژه پیکربندی نشده است.';
    case 'github_repository_unavailable':
      return 'مخزن GitHub پروژه در دسترس نیست.';
    default:
      return `خطای کارخانه: ${error.code || 'unknown'}`;
  }
}

async function launchTaskAgent(task, ctx, request, dependencies = {}) {
  const tools = await loadTools(dependencies);
  const baseBranch = task.project_id === 'software-factory'
    ? (dependencies.factoryBaseBranch || process.env.FACTORY_BASE_BRANCH || 'main')
    : ((await tools.getDefaultBranch(task.repo_full_name)) || 'main');
  const job = await tools.createAgentJob(buildAgentPrompt(task, baseBranch), {
    scope: 'agents/software-factory',
    userId: ctx.userId,
    repoFullName: task.repo_full_name,
    baseBranch,
    factoryTaskId: task.id,
    projectId: task.project_id,
  });
  const attached = await request(`/tasks/${encodeURIComponent(task.id)}/agent-job`, ctx, {
    method: 'POST',
    body: { agent_job_id: job.agent_job_id, branch: job.branch },
  });
  return { job, task: attached.task || task };
}

async function getAgentLog(task, tools) {
  if (!task.agent_job_id || !task.repo_full_name || !task.agent_job_branch) return '';
  const [owner, repo] = task.repo_full_name.split('/');
  try {
    const ref = await tools.githubApi(`/repos/${owner}/${repo}/git/ref/heads/${task.agent_job_branch}`);
    const sha = ref?.object?.sha;
    if (!sha) return '';
    const directory = await tools.githubApi(
      `/repos/${owner}/${repo}/contents/logs/${task.agent_job_id}?ref=${encodeURIComponent(sha)}`
    );
    if (!Array.isArray(directory)) return '';
    const file = directory.find((item) =>
      typeof item.path === 'string'
      && item.path.startsWith(`logs/${task.agent_job_id}/`)
      && item.path.endsWith('.jsonl')
    );
    if (!file) return '';
    const encodedPath = file.path.split('/').map(encodeURIComponent).join('/');
    const detail = await tools.githubApi(
      `/repos/${owner}/${repo}/contents/${encodedPath}?ref=${encodeURIComponent(sha)}`
    );
    if (typeof detail?.content !== 'string' || !detail.content) return '';
    return Buffer.from(detail.content.replace(/\s/g, ''), 'base64').toString('utf8');
  } catch {
    return '';
  }
}

async function getTaskPullRequest(task, tools) {
  if (!task.repo_full_name || !task.agent_job_branch) return null;
  const [owner, repo] = task.repo_full_name.split('/');
  try {
    const prs = await tools.githubApi(
      `/repos/${owner}/${repo}/pulls?state=open&head=${owner}:${task.agent_job_branch}&per_page=5`
    );
    return Array.isArray(prs) ? prs[0] || null : null;
  } catch {
    return null;
  }
}

async function stopTaskAgentContainers(task, tools) {
  const ids = [...new Set([
    task?.agent_job_id,
    task?.evidence?.audit_job?.agent_job_id,
  ].filter(Boolean).map(String))];
  let stopped = 0;
  let failed = 0;
  for (const id of ids) {
    try {
      const status = await tools.getAgentJobStatus(id);
      const jobs = Array.isArray(status?.agent_jobs) ? status.agent_jobs : [];
      const job = jobs.find((item) => String(item.agent_job_id || item.id || '') === id)
        || (jobs.length === 1 ? jobs[0] : null);
      if (job?.container_name) {
        await tools.stopContainer(job.container_name);
        stopped += 1;
      }
    } catch {
      failed += 1;
    }
  }
  return { stopped, failed };
}

export async function factoryCommand({ args = [], normalized = {}, ctx = {}, dependencies = {} }) {
  if (ctx.channel !== 'telegram') {
    return { handled: true, reply: 'این دستور فقط از کانال Telegram فعال است.' };
  }
  if (!ctx.userId || !ctx.channelChatId) {
    return { handled: true, reply: 'ابتدا حساب Telegram را با /verify متصل کن.' };
  }

  const request = dependencies.bridgeRequest || bridgeRequest;
  const sub = String(args[0] || 'help').toLowerCase();
  const rest = args.slice(1);

  try {
    if (sub === 'help') return { handled: true, reply: helpText() };

    if (sub === 'whoami') {
      return {
        handled: true,
        reply: [
          'Telegram identity:',
          `user_id: ${ctx.userId}`,
          `channel: ${ctx.channel}`,
          `chat_id: ${ctx.channelChatId}`,
          'برای ثبت Chief، از کد یک‌بارمصرف استفاده کن.',
        ].join('\n'),
      };
    }

    if (sub === 'register-chief') {
      const code = rest[0];
      if (!code) return { handled: true, reply: 'Usage: /factory register-chief <one-time-code>' };
      await request('/chief/register', ctx, { method: 'POST', body: { code } });
      return { handled: true, reply: 'هویت Chief این حساب Telegram ثبت شد.' };
    }

    if (sub === 'projects') {
      const data = await request('/projects', ctx);
      const projects = (data.projects || []).map((p) =>
        `• ${p.project_id}${p.repo_full_name ? ` — ${p.repo_full_name}` : ''}`
      );
      return { handled: true, reply: projects.length ? `پروژه‌ها:\n${projects.join('\n')}` : 'هنوز پروژه‌ای ثبت نشده است.' };
    }

    if (sub === 'create') {
      const projectId = String(rest[0] || '').toLowerCase();
      const goal = rest.slice(1).join(' ').trim();
      if (!projectId || !goal) {
        return { handled: true, reply: 'Usage: /factory create <project_id> <goal>' };
      }
      if (!/^[a-z0-9][a-z0-9_-]{0,39}$/.test(projectId)) {
        return { handled: true, reply: 'project_id باید با حروف کوچک، عدد، خط تیره یا زیرخط باشد.' };
      }
      const authorization = await request('/chief/status', ctx);
      if (authorization.is_chief !== true) {
        throw new BridgeError('chief_authorization_required', 'Chief authorization is required.', 403);
      }
      const tools = await loadTools(dependencies);
      const { repoFullName, baseBranch } = await resolveRepo(projectId, tools, dependencies);
      const messageId = normalized.metadata?.messageId || normalized.messageId || randomUUID();
      const requestId = `telegram-${ctx.channelChatId}-${messageId}`.replace(/[^A-Za-z0-9._-]/g, '-').slice(0, 80);
      const data = await request('/intake', ctx, {
        method: 'POST',
        body: {
          operation: 'create_task',
          scope: projectId === 'imi' ? 'IMI_ONLY' : 'FACTORY_PROJECT',
          project_id: projectId,
          repo_full_name: repoFullName,
          request_id: requestId,
          title: `Build ${projectId}`,
          goal,
        },
      });
      const task = data.task;
      if (data.status === 'duplicate' || task.agent_job_id) {
        return { handled: true, reply: `این درخواست قبلاً ثبت شده است؛ برای جلوگیری از اجرای تکراری عامل دوباره راه‌اندازی نشد.\n${formatTask(task)}` };
      }
      try {
        const job = await tools.createAgentJob(buildAgentPrompt(task, baseBranch), {
          scope: 'agents/software-factory',
          userId: ctx.userId,
          repoFullName,
          baseBranch,
          factoryTaskId: task.id,
          projectId,
          channel: ctx.channel,
          chatId: ctx.channelChatId,
          deferLaunch: true,
        });
        const attached = await request(`/tasks/${encodeURIComponent(task.id)}/agent-job`, ctx, {
          method: 'POST', body: { agent_job_id: job.agent_job_id, branch: job.branch },
        });
        if (typeof job.start === 'function') {
          job.start().catch((launchError) => console.error('[factory] Agent start failed:', launchError?.message || launchError));
        }
        return {
          handled: true,
          reply: `پروژه ثبت شد و عامل اجرایی شروع به کار کرد.\n${formatTask(attached.task || task)}`,
        };
      } catch (error) {
        await request(`/tasks/${encodeURIComponent(task.id)}/block`, ctx, {
          method: 'POST', body: { reason: `Agent launch failed: ${String(error.message || error).slice(0, 700)}` },
        }).catch(() => {});
        return {
          handled: true,
          reply: `وظیفه ثبت شد، اما اجرای عامل شروع نشد.\nTask: ${shortId(task.id)}\nعلت: ${String(error.message || error).slice(0, 300)}`,
        };
      }
    }

    if (sub === 'status') {
      const taskId = rest[0];
      if (taskId) {
        const [data, events] = await Promise.all([
          request('/tasks/' + encodeURIComponent(taskId), ctx),
          request('/tasks/' + encodeURIComponent(taskId) + '/events', ctx),
        ]);
        const task = data.task;
        const tools = await loadTools(dependencies);
        let jobLine = 'عامل: هنوز شروع نشده';
        const auditJob = task.evidence?.audit_job;
        const activeJobId = auditJob?.agent_job_id || task.agent_job_id;
        if (activeJobId) {
          try {
            const status = await tools.getAgentJobStatus(activeJobId);
            const job = (status.agent_jobs || [])[0];
            jobLine = 'وضعیت عامل: ' + (job?.status || auditJob?.status || 'پایان‌یافته یا خارج از صف');
          } catch {
            jobLine = 'وضعیت عامل: اطلاعات زنده در دسترس نیست';
          }
        }
        const latest = (events.events || [])[0];
        const pr = task.evidence?.implementation_pr_url;
        return {
          handled: true,
          reply: [
            'گزارش وضعیت کارخانه',
            formatTask(task),
            'آخرین مرحله تکمیل‌شده: ' + (latest ? lastStepForAction(latest.action) : 'هنوز رویدادی ثبت نشده'),
            jobLine,
            pr ? 'لینک تحویل فعلی: ' + pr : '',
          ].filter(Boolean).join('\n'),
        };
      }
      const data = await request('/tasks?limit=20', ctx);
      const tasks = data.tasks || [];
      if (!tasks.length) return { handled: true, reply: 'هنوز هیچ پروژه‌ای در دفتر کارخانه ثبت نشده است.' };
      const task = tasks[0];
      const events = await request('/tasks/' + encodeURIComponent(task.id) + '/events', ctx);
      const latest = (events.events || [])[0];
      const lines = [
        'گزارش وضعیت کارخانه',
        formatTask(task),
        'آخرین مرحله تکمیل‌شده: ' + (latest ? lastStepForAction(latest.action) : 'هنوز رویدادی ثبت نشده'),
        'پروژه‌های اخیر:',
        ...tasks.slice(0, 5).map((item) => shortId(item.id) + ' | ' + item.stage + ' | ' + item.title),
      ];
      return { handled: true, reply: lines.join('\n') };
    }

    if (sub === 'logs') {
      const taskId = rest[0];
      if (!taskId) return { handled: true, reply: 'Usage: /factory logs <task_id>' };
      const [data, events] = await Promise.all([
        request('/tasks/' + encodeURIComponent(taskId), ctx),
        request('/tasks/' + encodeURIComponent(taskId) + '/events', ctx),
      ]);
      const task = data.task;
      const eventLines = (events.events || []).slice(0, 12).map((e) => e.action + ' — ' + e.created_at);
      const tools = await loadTools(dependencies);
      const implementationLog = await getAgentLog(task, tools);
      const audit = task.evidence?.audit_job;
      const auditLog = audit?.agent_job_id
        ? await getAgentLog({ ...task, agent_job_id: audit.agent_job_id, agent_job_branch: audit.branch }, tools)
        : '';
      return {
        handled: true,
        reply: [
          'وظیفه ' + shortId(taskId) + ' — ' + task.stage,
          'رویدادها:',
          eventLines.length ? eventLines.join('\n') : 'رویدادی ثبت نشده است.',
          'گزارش عامل پیاده‌سازی:',
          implementationLog ? implementationLog.split('\n').slice(-20).join('\n') : 'گزارشی موجود نیست.',
          'گزارش ممیزی مستقل و QA:',
          auditLog ? auditLog.split('\n').slice(-20).join('\n') : 'گزارش ممیزی موجود نیست.',
        ].join('\n'),
      };
    }

    if (sub === 'cancel') {
      const taskId = rest[0];
      const reason = rest.slice(1).join(' ').trim();
      if (!taskId || !reason) return { handled: true, reply: 'Usage: /factory cancel <task_id> <reason>' };
      const current = await request(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      const data = await request(`/tasks/${encodeURIComponent(taskId)}/cancel`, ctx, {
        method: 'POST', body: { reason, expected_version: current.task.version },
      });
      let stopped = '';
      if (current.task.agent_job_id || current.task.evidence?.audit_job?.agent_job_id) {
        const tools = await loadTools(dependencies);
        const result = await stopTaskAgentContainers(current.task, tools);
        if (result.stopped) stopped = '\nتوقف عامل‌های مرتبط درخواست شد.';
        if (result.failed) stopped += '\nتوقف یک یا چند عامل قابل تأیید نبود.';
      }
      return { handled: true, reply: `وظیفه لغو شد.\n${formatTask(data.task)}${stopped}` };
    }

    if (sub === 'retry') {
      const taskId = rest[0];
      if (!taskId || rest.length < 2) return { handled: true, reply: 'Usage: /factory retry <task_id> [stage] <reason>' };
      const hasStage = RETRY_STAGES.has(String(rest[1]).toUpperCase());
      const target = hasStage ? String(rest[1]).toUpperCase() : 'INTAKE';
      const reason = (hasStage ? rest.slice(2) : rest.slice(1)).join(' ').trim();
      if (!reason) return { handled: true, reply: 'علت تلاش مجدد را وارد کن.' };
      const current = await request(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      if (current.task.agent_job_id || current.task.evidence?.audit_job?.agent_job_id) {
        try {
          const tools = await loadTools(dependencies);
          await stopTaskAgentContainers(current.task, tools);
        } catch {
          // A stopped or already-finished job must not prevent a Chief retry.
        }
      }
      const data = await request(`/tasks/${encodeURIComponent(taskId)}/retry`, ctx, {
        method: 'POST', body: { reason, target_stage: target, expected_version: current.task.version },
      });
      const tools = await loadTools(dependencies);
      if (!data.task.repo_full_name) {
        return { handled: true, reply: 'برای این وظیفه مخزن GitHub ثبت نشده است؛ باید یک وظیفه جدید با /factory create بسازی.' };
      }
      const implementation = data.task.evidence?.implementation || {};
      const baseBranch = data.task.project_id === 'software-factory'
        ? (dependencies.factoryBaseBranch || process.env.FACTORY_BASE_BRANCH || 'main')
        : ((await tools.getDefaultBranch(data.task.repo_full_name)) || 'main');
      try {
        if (target === 'INDEPENDENT_REVIEW') {
          const startAuditWorker = tools.startFactoryAuditWorker
            || (await import('../../tools/create-agent-job.js')).startFactoryAuditWorker;
          if (typeof startAuditWorker !== 'function') {
            throw new BridgeError('audit_worker_unavailable', 'Independent audit worker is not available.');
          }
          await startAuditWorker(data.task, {
            repo: data.task.repo_full_name,
            repoFullName: data.task.repo_full_name,
            baseBranch: implementation.base_branch || baseBranch,
            factoryTaskId: data.task.id,
            projectId: data.task.project_id,
            userId: ctx.userId,
            channel: ctx.channel,
            chatId: ctx.channelChatId,
          });
          return { handled: true, reply: 'ممیزی مستقل و آزمون‌های نهایی دوباره آغاز شدند.\n' + formatTask(data.task) };
        }
        const job = await tools.createAgentJob(buildAgentPrompt(data.task, baseBranch), {
          scope: 'agents/software-factory',
          userId: ctx.userId,
          repoFullName: data.task.repo_full_name,
          baseBranch,
          factoryTaskId: data.task.id,
          projectId: data.task.project_id,
          channel: ctx.channel,
          chatId: ctx.channelChatId,
          deferLaunch: true,
        });
        const attached = await request('/tasks/' + encodeURIComponent(taskId) + '/agent-job', ctx, {
          method: 'POST', body: { agent_job_id: job.agent_job_id, branch: job.branch },
        });
        if (typeof job.start === 'function') {
          job.start().catch((launchError) => console.error('[factory] Retry agent start failed:', launchError?.message || launchError));
        }
        return { handled: true, reply: 'عامل دوباره اجرا شد.\n' + formatTask(attached.task || data.task) };
      } catch (error) {
        await request('/tasks/' + encodeURIComponent(taskId) + '/block', ctx, {
          method: 'POST', body: { reason: 'Retry agent launch failed: ' + String(error.message || error).slice(0, 700) },
        }).catch(() => {});
        return { handled: true, reply: 'تلاش مجدد ثبت شد اما عامل اجرا نشد: ' + String(error.message || error).slice(0, 250) };
      }
    }

    if (sub === 'approve') {
      const taskId = rest[0];
      const approvalRef = rest[1];
      if (!taskId || !approvalRef) return { handled: true, reply: 'Usage: /factory approve <task_id> <approval_ref>' };
      const current = await request(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      const data = await request(`/tasks/${encodeURIComponent(taskId)}/approve`, ctx, {
        method: 'POST', body: { approval_ref: approvalRef, expected_version: current.task.version },
      });
      return { handled: true, reply: `تأیید Chief ثبت شد.\n${formatTask(data.task)}` };
    }

    return { handled: true, reply: helpText() };
  } catch (error) {
    return { handled: true, reply: errorReply(error) };
  }
}
