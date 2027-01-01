import test from 'node:test';
import assert from 'node:assert/strict';
import { collectTelegramResponse } from '../telegram-response.js';

async function* chunks(items) {
  for (const item of items) yield item;
}

test('returns assistant text and suppresses workspace tool activity', async () => {
  const result = await collectTelegramResponse(chunks([
    { type: 'tool-call', toolName: 'workspace', args: { repo: 'private/repo' } },
    { type: 'tool-result', result: 'Workspace ready' },
    { type: 'text', text: 'وضعیت کارخانه آماده بررسی است.' },
  ]));
  assert.equal(result.text, 'وضعیت کارخانه آماده بررسی است.');
  assert.equal(result.error, '');
  assert.equal(result.sawToolCall, true);
});

test('preserves explicit stream errors for Telegram delivery', async () => {
  const result = await collectTelegramResponse(chunks([
    { type: 'tool-call', toolName: 'workspace', args: {} },
    { type: 'tool-result', result: 'Setup failed: git clone failed' },
    { type: 'error', message: 'Workspace setup failed: permission denied' },
  ]));
  assert.equal(result.error, 'Workspace setup failed: permission denied');
  assert.equal(result.text, '');
});

test('uses a text fallback when tools ran but no final answer was generated', async () => {
  const result = await collectTelegramResponse(chunks([
    { type: 'tool-call', toolName: 'workspace', args: {} },
    { type: 'tool-result', result: 'Workspace ready' },
  ]));
  assert.equal(result.sawToolCall, true);
  assert.equal(result.text, '');
  assert.equal(result.error, '');
});

test('does not fabricate output for an empty stream', async () => {
  const result = await collectTelegramResponse(chunks([]));
  assert.deepEqual(result, { text: '', error: '', sawToolCall: false });
});
