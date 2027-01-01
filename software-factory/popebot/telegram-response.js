/**
 * Reduce Popebot's async chat stream to the user-facing Telegram response.
 * Tool activity is intentionally private: Telegram receives only assistant
 * text or an explicit error/fallback, never workspace/tool status or reactions.
 */
export async function collectTelegramResponse(chunks) {
  const text = [];
  let error = "";
  let toolResultError = "";
  let sawToolCall = false;

  for await (const chunk of chunks) {
    if (!chunk || typeof chunk !== "object") continue;
    if (chunk.type === "text" && typeof chunk.text === "string") {
      text.push(chunk.text);
      continue;
    }
    if (chunk.type === "tool-call") {
      sawToolCall = true;
      continue;
    }
    if (chunk.type === "tool-result") {
      const result = String(chunk.result ?? "");
      if (/\b(?:setup failed|error|failed)\b/i.test(result)) {
        toolResultError = result.slice(0, 1200);
      }
      continue;
    }
    if (chunk.type === "error") {
      error = String(chunk.message || chunk.error || "Unknown execution error").slice(0, 1200);
    }
  }

  return {
    text: text.join("").trim(),
    error: error || toolResultError,
    sawToolCall,
  };
}


/**
 * Convert explicit natural-language Factory requests to the existing native
 * command registry. Ordinary chat remains untouched.
 */
export function normalizeFactoryIntent(text, messageId) {
  const value = String(text || '').trim();
  if (!value || value.startsWith('/')) return value;
  const lower = value.toLocaleLowerCase('fa');
  if (
    /(وضعیت|گزارش|آخرین مرحله|مرحله بعدی)/.test(lower)
    && /(کارخانه|factory)/i.test(lower)
  ) return '/factory status';
  if (
    /(فهرست|لیست|نمایش)/.test(lower)
    && /(پروژه|پروژه‌ها|factory)/i.test(lower)
  ) return '/factory projects';

  const build = value.match(/^(?:کارخانه|factory)\s*(?:[:：]\s*)?(?:بساز|ساخت|ایجاد)\s*[:：-]?\s*(.+)$/i);
  if (build && messageId !== undefined && messageId !== null) {
    const numericId = String(messageId).replace(/\D/g, '').slice(-12);
    if (!numericId) return value;
    return '/factory create tg-' + numericId + ' ' + build[1].trim();
  }
  return value;
}
