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
  const timer = setTimeout(() => controller.abort(), 8000);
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

function formatTask(task) {
  return [
    `ID: ${shortId(task.id)}`,
    `Project: ${task.project_id || 'imi'}`,
    `Stage: ${task.stage}`,
    `Title: ${task.title}`,
    `Version: ${task.version}`,
  ].join('\n');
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
    default:
      return `خطای کارخانه: ${error.code || 'unknown'}`;
  }
}

export async function factoryCommand({ args = [], normalized = {}, ctx = {} }) {
  if (ctx.channel !== 'telegram') {
    return { handled: true, reply: 'این دستور فقط از کانال Telegram فعال است.' };
  }
  if (!ctx.userId || !ctx.channelChatId) {
    return { handled: true, reply: 'ابتدا حساب Telegram را با /verify متصل کن.' };
  }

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
      await bridgeRequest('/chief/register', ctx, { method: 'POST', body: { code } });
      return { handled: true, reply: 'هویت Chief این حساب Telegram ثبت شد.' };
    }

    if (sub === 'projects') {
      const data = await bridgeRequest('/projects', ctx);
      const projects = (data.projects || []).map((p) => `• ${p.project_id}`);
      return { handled: true, reply: projects.length ? `پروژه‌های ثبت‌شده:\n${projects.join('\n')}` : 'هنوز پروژه‌ای ثبت نشده است.' };
    }

    if (sub === 'create') {
      const projectId = String(rest[0] || '').toLowerCase();
      const goal = rest.slice(1).join(' ').trim();
      if (!projectId || !goal) {
        return { handled: true, reply: 'Usage: /factory create <project_id> <goal>' };
      }
      const messageId = normalized.metadata?.messageId || normalized.messageId || randomUUID();
      const requestId = `telegram-${ctx.channelChatId}-${messageId}`.replace(/[^A-Za-z0-9._-]/g, '-').slice(0, 80);
      const data = await bridgeRequest('/intake', ctx, {
        method: 'POST',
        body: {
          operation: 'create_task',
          scope: projectId === 'imi' ? 'IMI_ONLY' : 'FACTORY_PROJECT',
          project_id: projectId,
          request_id: requestId,
          title: `Create project ${projectId}`,
          goal,
        },
      });
      return { handled: true, reply: `درخواست کارخانه ثبت شد.\n${formatTask(data.task)}\nوضعیت: ${data.status}` };
    }

    if (sub === 'status') {
      if (rest[0]) {
        const data = await bridgeRequest(`/tasks/${encodeURIComponent(rest[0])}`, ctx);
        return { handled: true, reply: formatTask(data.task) };
      }
      const data = await bridgeRequest('/tasks?limit=20', ctx);
      const tasks = data.tasks || [];
      const lines = tasks.map((t) => `${shortId(t.id)} | ${t.project_id} | ${t.stage} | ${t.title}`);
      return { handled: true, reply: lines.length ? `وظایف اخیر:\n${lines.join('\n')}` : 'وظیفه‌ای ثبت نشده است.' };
    }

    if (sub === 'logs') {
      const taskId = rest[0];
      if (!taskId) return { handled: true, reply: 'Usage: /factory logs <task_id>' };
      const [events, logs] = await Promise.all([
        bridgeRequest(`/tasks/${encodeURIComponent(taskId)}/events`, ctx),
        bridgeRequest(`/tasks/${encodeURIComponent(taskId)}/logs`, ctx),
      ]);
      const eventLines = (events.events || []).slice(0, 12).map((e) => `${e.action} — ${e.created_at}`);
      const logLines = (logs.lines || []).slice(-30);
      return {
        handled: true,
        reply: [
          `Task ${shortId(taskId)}`,
          'Events:',
          eventLines.length ? eventLines.join('\n') : 'No events.',
          'Build log:',
          logLines.length ? logLines.join('\n') : 'No build log yet.',
        ].join('\n'),
      };
    }

    if (sub === 'cancel') {
      const taskId = rest[0];
      const reason = rest.slice(1).join(' ').trim();
      if (!taskId || !reason) return { handled: true, reply: 'Usage: /factory cancel <task_id> <reason>' };
      const current = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      const data = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}/cancel`, ctx, {
        method: 'POST', body: { reason, expected_version: current.task.version },
      });
      return { handled: true, reply: `وظیفه لغو شد.\n${formatTask(data.task)}` };
    }

    if (sub === 'retry') {
      const taskId = rest[0];
      if (!taskId || rest.length < 2) return { handled: true, reply: 'Usage: /factory retry <task_id> [stage] <reason>' };
      const target = RETRY_STAGES.has(String(rest[1]).toUpperCase()) ? String(rest[1]).toUpperCase() : 'INTAKE';
      const reason = (target === 'INTAKE' && !RETRY_STAGES.has(String(rest[1]).toUpperCase())
        ? rest.slice(1) : rest.slice(2)).join(' ').trim();
      if (!reason) return { handled: true, reply: 'علت تلاش مجدد را وارد کن.' };
      const current = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      const data = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}/retry`, ctx, {
        method: 'POST', body: { reason, target_stage: target, expected_version: current.task.version },
      });
      return { handled: true, reply: `تلاش مجدد ثبت شد.\n${formatTask(data.task)}` };
    }

    if (sub === 'approve') {
      const taskId = rest[0];
      const approvalRef = rest[1];
      if (!taskId || !approvalRef) return { handled: true, reply: 'Usage: /factory approve <task_id> <approval_ref>' };
      const current = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}`, ctx);
      const data = await bridgeRequest(`/tasks/${encodeURIComponent(taskId)}/approve`, ctx, {
        method: 'POST', body: { approval_ref: approvalRef, expected_version: current.task.version },
      });
      return { handled: true, reply: `تأیید Chief ثبت شد.\n${formatTask(data.task)}` };
    }

    return { handled: true, reply: helpText() };
  } catch (error) {
    return { handled: true, reply: errorReply(error) };
  }
}
