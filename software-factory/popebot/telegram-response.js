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
