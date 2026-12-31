import { verifyCommand } from './verify.js';
import { sessionCommand } from './session.js';
import { factoryCommand } from './factory.js';

const PRE_AUTH = {
  verify: verifyCommand,
};

const POST_AUTH = {
  session: sessionCommand,
  factory: factoryCommand,
};

function parse(text) {
  const trimmed = (text || '').trim();
  if (!trimmed.startsWith('/')) return null;
  const [head, ...rest] = trimmed.slice(1).split(/\s+/);
  return { name: head.toLowerCase(), args: rest };
}

/** Dispatch a pre-auth command. Only /verify is available before binding. */
export async function dispatchPreAuthCommand(normalized, ctx) {
  const parsed = parse(normalized.text);
  if (!parsed) return null;
  const handler = PRE_AUTH[parsed.name];
  if (!handler) return null;
  return handler({ args: parsed.args, normalized, ctx });
}

/** ctx must include { userId, channel, channelChatId }. */
export async function dispatchCommand(normalized, ctx) {
  const parsed = parse(normalized.text);
  if (!parsed) return null;
  const handler = POST_AUTH[parsed.name];
  if (!handler) return null;
  return handler({ args: parsed.args, normalized, ctx });
}
