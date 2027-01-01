import { ChannelAdapter } from './base.js';
import {
  sendMessage,
  downloadFile,
  startTypingIndicator,
} from '../tools/telegram.js';
import { isAssemblyAIEnabled, transcribeAudio } from '../tools/assemblyai.js';
import { getConfig } from '../config.js';
import { collectTelegramResponse, normalizeFactoryIntent } from './telegram-response.js';

class TelegramAdapter extends ChannelAdapter {
  constructor(botToken) {
    super();
    this.botToken = botToken;
  }

  async receive(request) {
    const webhookSecret = getConfig('TELEGRAM_WEBHOOK_SECRET');
    if (!webhookSecret) {
      console.error('[telegram] TELEGRAM_WEBHOOK_SECRET not configured — rejecting webhook');
      return null;
    }
    if (request.headers.get('x-telegram-bot-api-secret-token') !== webhookSecret) return null;

    const update = await request.json();
    const message = update.message || update.edited_message;
    if (!message || !message.chat || !this.botToken) return null;

    const chatId = String(message.chat.id);
    let text = message.text || null;
    const attachments = [];

    if (message.voice) {
      if (!isAssemblyAIEnabled()) {
        await sendMessage(this.botToken, chatId, 'پیام صوتی فعال نیست؛ لطفاً متن بفرست.');
        return null;
      }
      try {
        const { buffer } = await downloadFile(this.botToken, message.voice.file_id);
        text = await transcribeAudio(buffer);
      } catch (err) {
        console.error('[telegram] Voice transcription failed:', err);
        await sendMessage(this.botToken, chatId, 'تبدیل پیام صوتی به متن ناموفق بود.');
        return null;
      }
    }

    if (message.audio && !text) {
      if (!isAssemblyAIEnabled()) {
        await sendMessage(this.botToken, chatId, 'پیام صوتی فعال نیست؛ لطفاً متن بفرست.');
        return null;
      }
      try {
        const { buffer } = await downloadFile(this.botToken, message.audio.file_id);
        text = await transcribeAudio(buffer);
      } catch (err) {
        console.error('[telegram] Audio transcription failed:', err);
        await sendMessage(this.botToken, chatId, 'تبدیل فایل صوتی به متن ناموفق بود.');
        return null;
      }
    }

    if (message.photo?.length) {
      try {
        const largest = message.photo[message.photo.length - 1];
        const { buffer } = await downloadFile(this.botToken, largest.file_id);
        attachments.push({ category: 'image', mimeType: 'image/jpeg', data: buffer });
        if (!text && message.caption) text = message.caption;
      } catch (err) {
        console.error('[telegram] Photo download failed:', err);
      }
    }

    if (message.document) {
      try {
        const { buffer } = await downloadFile(this.botToken, message.document.file_id);
        attachments.push({
          category: 'document',
          mimeType: message.document.mime_type || 'application/octet-stream',
          data: buffer,
        });
        if (!text && message.caption) text = message.caption;
      } catch (err) {
        console.error('[telegram] Document download failed:', err);
      }
    }

    if (text) text = normalizeFactoryIntent(text, message.message_id);
    if (!text && attachments.length === 0) return null;
    return {
      channel: 'telegram',
      channelChatId: chatId,
      text: text || '',
      attachments,
      metadata: { messageId: message.message_id, chatId },
    };
  }

  // Deliberately no acknowledgement reaction: Telegram replies remain text-only.
  async acknowledge() {}

  startProcessingIndicator(metadata) {
    return startTypingIndicator(this.botToken, metadata.chatId);
  }

  async sendResponse(channelChatId, text) {
    await sendMessage(this.botToken, channelChatId, text);
  }

  async streamChatResponse(chatId, chunks) {
    let response;
    try {
      response = await collectTelegramResponse(chunks);
    } catch (err) {
      console.error('[telegram] Chat stream failed:', err);
      await sendMessage(this.botToken, chatId, '⚠️ پردازش درخواست با خطای داخلی متوقف شد. لطفاً دوباره تلاش کن.');
      return;
    }

    if (response.text) {
      await sendMessage(this.botToken, chatId, response.text);
    }
    if (response.error) {
      await sendMessage(this.botToken, chatId, `⚠️ اجرای درخواست ناموفق بود:\n${response.error}`);
      return;
    }
    if (!response.text && response.sawToolCall) {
      await sendMessage(
        this.botToken,
        chatId,
        'درخواست دریافت و ابزار اجرا شد، اما پاسخ متنی نهایی از عامل دریافت نشد.'
      );
    }
  }

  get supportsStreaming() {
    return false;
  }
}

export { TelegramAdapter };
