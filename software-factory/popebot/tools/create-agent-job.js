import { v4 as uuidv4 } from 'uuid';
import { z } from 'zod';
import { githubApi } from './github.js';
import { callHelperLlmStructured } from '../ai/helper-llm.js';
import { resolveAgentScope } from '../ai/scope.js';
import { buildCodingAgentSystemPrompt } from '../ai/system-prompt.js';
import { PROJECT_ROOT } from '../paths.js';
import { getConfig } from '../config.js';
import { sendMessage } from '../tools/telegram.js';
import { postFactoryCompletion, formatFactoryCompletionMessage } from './factory-completion.js';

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

  const agentJobId = uuidv4();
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
    if (params.channel === 'telegram' && params.chatId) {
      const message = formatFactoryCompletionMessage(completion);
      const token = getConfig('TELEGRAM_BOT_TOKEN');
      if (message && token) await sendMessage(token, params.chatId, message);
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
}

export { createAgentJob };
