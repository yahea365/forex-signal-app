import { v4 as uuidv4 } from 'uuid';
import { z } from 'zod';
import { githubApi } from './github.js';
import { callHelperLlmStructured } from '../ai/helper-llm.js';
import { resolveAgentScope } from '../ai/scope.js';
import { buildCodingAgentSystemPrompt } from '../ai/system-prompt.js';
import { PROJECT_ROOT } from '../paths.js';
import { getConfig } from '../config.js';
import { sendMessage } from '../tools/telegram.js';
import { postFactoryCompletion, attachFactoryWorkerJob, blockFactoryTask, buildFactoryAuditPrompt, formatFactoryCompletionMessage } from './factory-completion.js';

async function generateAgentJobTitle(agentJobDescription) {
  try {
    const result = await callHelperLlmStructured({
      system: 'Generate a descriptive ~10 word title for this agent job. The title should clearly describe what the job will do.',
      user: agentJobDescription,
      schema: z.object({ title: z.string() }),
      maxTokens: 100,
    });
    return result?.title?.trim() || agentJobDescription.slice(0, 80);
  } catch {
    const firstLine = agentJobDescription.split('\n').find(l => l.trim()) || agentJobDescription;
    return firstLine.replace(/^#+\s*/, '').trim().split(/\s+/).slice(0, 10).join(' ');
  }
}

/**
 * Native Popebot agent-job launcher with explicit multi-repository support.
 * Existing callers retain the GH_OWNER/GH_REPO + main defaults.
 */
async function createAgentJob(agentJobDescription, options = {}) {
  const { GH_OWNER, GH_REPO } = process.env;
  const repoFullName = options.repoFullName || `${GH_OWNER}/${GH_REPO}`;
  const [repoOwner, repoName, ...extra] = String(repoFullName).split('/');
  if (!repoOwner || !repoName || extra.length || !/^[A-Za-z0-9_.-]+$/.test(repoOwner) || !/^[A-Za-z0-9_.-]+$/.test(repoName)) {
    throw new Error('Invalid agent-job repository; expected owner/repo');
  }
  const baseBranch = options.baseBranch || 'main';
  if (!/^[A-Za-z0-9._/-]{1,120}$/.test(baseBranch) || baseBranch.startsWith('/') || baseBranch.includes('..')) {
    throw new Error('Invalid agent-job base branch');
  }

  const agentJobId = options.agentJobId || uuidv4();
  const branch = `agent-job/${agentJobId}`;
  const repo = `/repos/${repoOwner}/${repoName}`;
  const title = await generateAgentJobTitle(agentJobDescription);

  const baseRef = await githubApi(`${repo}/git/ref/heads/${baseBranch}`);
  const baseSha = baseRef.object.sha;
  const baseCommit = await githubApi(`${repo}/git/commits/${baseSha}`);
  const baseTreeSha = baseCommit.tree.sha;

  const config = {
    title,
    job: agentJobDescription,
    repo_full_name: repoFullName,
    base_branch: baseBranch,
  };
  if (options.llmModel) config.llm_model = options.llmModel;
  if (options.agentBackend) config.agent_backend = options.agentBackend;
  if (options.userId) config.user_id = options.userId;
  if (options.scope) {
    config.scope = options.scope;
    const { skillsDir } = resolveAgentScope(PROJECT_ROOT, options.scope);
    config.system_prompt = buildCodingAgentSystemPrompt('agent', skillsDir, options.scope);
  }
  if (options.factoryTaskId) config.factory_task_id = options.factoryTaskId;
  if (options.projectId) config.project_id = options.projectId;
  if (options.factoryStage) config.factory_stage = options.factoryStage;
  if (options.implementationSha) config.implementation_sha = options.implementationSha;

  const tree = await githubApi(`${repo}/git/trees`, {
    method: 'POST',
    body: JSON.stringify({
      base_tree: baseTreeSha,
      tree: [{
        path: `logs/${agentJobId}/agent-job.config.json`,
        mode: '100644',
        type: 'blob',
        content: JSON.stringify(config, null, 2),
      }],
    }),
  });

  const commit = await githubApi(`${repo}/git/commits`, {
    method: 'POST',
    body: JSON.stringify({
      message: `🤖 Agent Job: ${title}`,
      tree: tree.sha,
      parents: [baseSha],
    }),
  });

  await githubApi(`${repo}/git/refs`, {
    method: 'POST',
    body: JSON.stringify({ ref: `refs/heads/${branch}`, sha: commit.sha }),
  });

  const repoSlug = `${repoOwner}/${repoName}`;
  const launchParams = {
    agentJobId,
    repo: repoSlug,
    repoFullName,
    branch,
    baseBranch,
    title,
    description: agentJobDescription,
    codingAgent: options.agentBackend,
    llmModel: options.llmModel,
    scope: options.scope,
    userId: options.userId,
    channel: options.channel,
    chatId: options.chatId,
    factoryTaskId: options.factoryTaskId,
    projectId: options.projectId,
    factoryStage: options.factoryStage || 'implementation',
    implementationSha: options.implementationSha,
  };
  let started = false;
  const start = () => {
    if (started) return Promise.resolve({ alreadyStarted: true });
    started = true;
    return launchAgentJobContainer(launchParams);
  };
  if (!options.deferLaunch) {
    start().catch(err => {
      console.error('[agent-job] Failed to launch container for ' + agentJobId + ':', err.message);
    });
  }

  return {
    agent_job_id: agentJobId, branch, title, repo_full_name: repoFullName,
    base_branch: baseBranch, start,
  };
}

async function launchAgentJobContainer(params) {
  const { runAgentJobContainer, waitForContainer, removeVolume } = await import('./docker.js');
  let containerName = '';
  let volumeName = '';
  let exitCode = null;
  let errorMessage = '';

  try {
    ({ containerName, volumeName } = await runAgentJobContainer(params));
    exitCode = await waitForContainer(containerName);
    console.log('[agent-job] ' + params.agentJobId.slice(0, 8) + ' exited with code ' + exitCode);
  } catch (err) {
    errorMessage = err?.message || 'Agent container execution failed';
    console.error('[agent-job] execution error for ' + params.agentJobId.slice(0, 8) + ':', errorMessage);
  }

  try {
    const completion = await postFactoryCompletion(params, exitCode, errorMessage, { githubApi });
    let notification = formatFactoryCompletionMessage(completion);
    if (
      !completion?.duplicate
      && params.factoryStage === 'implementation'
      && completion?.task?.stage === 'INDEPENDENT_REVIEW'
    ) {
      try {
        await startFactoryAuditWorker(completion.task, params);
        notification = 'پیاده‌سازی تکمیل شد؛ ممیزی مستقل و آزمون‌های نهایی به‌صورت خودکار آغاز شدند.';
      } catch (auditError) {
        const reason = 'Independent audit worker could not be started: ' + (auditError?.message || 'unknown error');
        try { await blockFactoryTask(params, reason); } catch (blockError) {
          console.error('[agent-job] Failed to block task after audit launch error:', blockError?.message || blockError);
        }
        notification = 'پیاده‌سازی انجام شد اما ممیزی مستقل شروع نشد؛ وظیفه به BLOCKED منتقل شد. از /factory logs علت را ببین.';
        console.error('[agent-job] Audit worker launch failed:', auditError?.message || auditError);
      }
    }
    if (params.channel === 'telegram' && params.chatId) {
      const token = getConfig('TELEGRAM_BOT_TOKEN');
      if (notification && token) await sendMessage(token, params.chatId, notification);
    }
  } catch (err) {
    console.error('[agent-job] Factory completion callback failed for ' + params.agentJobId.slice(0, 8) + ':', err?.message || err);
  } finally {
    if (volumeName) {
      try {
        await removeVolume(volumeName);
        console.log('[agent-job] volume ' + volumeName + ' removed');
      } catch (err) {
        console.error('[agent-job] failed to remove volume ' + volumeName + ':', err.message);
      }
    }
  }
}


async function startFactoryAuditWorker(task, params) {
  const implementation = task?.evidence?.implementation || {};
  const implementationSha = task?.implementation_sha || implementation.head_sha || '';
  const implementationBranch = implementation.branch || '';
  if (!implementationSha || !implementationBranch) {
    throw new Error('Implementation SHA or branch is missing from Factory evidence');
  }
  const auditJobId = uuidv4();
  const prompt = buildFactoryAuditPrompt(task, {
    ...params,
    baseBranch: implementation.base_branch || params.baseBranch || 'main',
    implementationSha,
    implementationBranch,
  }, auditJobId);
  const repoFullName = params.repoFullName || params.repo;
  const job = await createAgentJob(prompt, {
    repoFullName,
    baseBranch: implementationBranch,
    agentBackend: params.codingAgent,
    llmModel: params.llmModel,
    scope: 'agents/software-factory-auditor',
    userId: params.userId,
    channel: params.channel,
    chatId: params.chatId,
    factoryTaskId: task.id,
    projectId: params.projectId || task.project_id,
    factoryStage: 'audit',
    implementationSha,
    agentJobId: auditJobId,
    deferLaunch: true,
  });
  await attachFactoryWorkerJob({
    ...params,
    factoryTaskId: task.id,
    repoFullName,
  }, job, 'audit');
  job.start().catch((error) => {
    console.error('[agent-job] Independent audit worker failed to start:', error?.message || error);
  });
  return job;
}

export { createAgentJob, startFactoryAuditWorker };
