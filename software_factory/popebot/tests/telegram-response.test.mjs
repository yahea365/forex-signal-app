import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  collectTelegramResponse,
  normalizeFactoryIntent,
} from '../custom-event-handler/telegram-response.js';

test('Persian product-build request routes to the existing Factory create command', () => {
  const input = 'یک نرم‌افزار مدیریت فروش حرفه‌ای با پنل مدیریت، پایگاه داده و گزارش‌گیری بساز';
  assert.equal(normalizeFactoryIntent(input, 12345), '/factory create tg-12345 ' + input);
});

test('Explicit Persian Factory build request remains compatible', () => {
  assert.equal(
    normalizeFactoryIntent('کارخانه بساز یک سامانه مدیریت فروش', 12345),
    '/factory create tg-12345 یک سامانه مدیریت فروش',
  );
});

test('English product-build request routes to Factory create', () => {
  const input = 'Build a professional sales management software with admin panel and reporting';
  assert.equal(normalizeFactoryIntent(input, 98765), '/factory create tg-98765 ' + input);
});

test('Ordinary chat is not intercepted', () => {
  const input = 'سلام، امروز بازار چه خبر؟';
  assert.equal(normalizeFactoryIntent(input, 12345), input);
});

test('Native slash commands are preserved', () => {
  assert.equal(normalizeFactoryIntent('/factory status', 12345), '/factory status');
});

test('Natural build without a message id is not rewritten', () => {
  const input = 'یک نرم‌افزار مدیریت فروش بساز';
  assert.equal(normalizeFactoryIntent(input, null), input);
});

test('Persian status and project-list intents map to existing commands', () => {
  assert.equal(normalizeFactoryIntent('گزارش وضعیت کارخانه را بده', 12345), '/factory status');
  assert.equal(normalizeFactoryIntent('فهرست پروژه‌های کارخانه را نشان بده', 12345), '/factory projects');
});

test('Telegram response collector suppresses tool activity and returns assistant text', async () => {
  async function* chunks() {
    yield { type: 'text', text: 'نتیجه ' };
    yield { type: 'tool-call', name: 'factory' };
    yield { type: 'tool-result', result: 'completed' };
    yield { type: 'text', text: 'آماده است' };
  }
  const result = await collectTelegramResponse(chunks());
  assert.deepEqual(result, { text: 'نتیجه آماده است', error: '', sawToolCall: true });
});

test('Telegram response collector exposes explicit execution errors without tool payloads', async () => {
  async function* chunks() {
    yield { type: 'tool-call', name: 'factory' };
    yield { type: 'tool-result', result: 'internal token=must-not-be-returned' };
    yield { type: 'error', message: 'agent failed' };
  }
  const result = await collectTelegramResponse(chunks());
  assert.equal(result.error, 'agent failed');
  assert.equal(result.text, '');
  assert.equal(result.sawToolCall, true);
});
