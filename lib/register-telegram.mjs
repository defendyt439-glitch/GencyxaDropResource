import { webhookSecret } from './telegram-secret.mjs';

export async function registerTelegramWebhook(site, token) {
  const url = new URL('/api/telegram', site);
  if (url.protocol !== 'https:' || url.username || url.password || !token) {
    throw new Error('Webhook configuration is incomplete.');
  }

  const secret = webhookSecret(token);
  const probe = await fetch(url, {
    method: 'POST',
    headers: { 'X-Telegram-Bot-Api-Secret-Token': secret },
    signal: AbortSignal.timeout(10000),
    redirect: 'error',
  });
  if (probe.status !== 400 || probe.headers.get('X-GencyxaDrop-Webhook') !== '1') {
    throw new Error('Webhook is unavailable.');
  }

  async function callTelegram(method, body) {
    const response = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10000),
    });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error('Telegram rejected the request.');
    return result.result;
  }

  await callTelegram('setWebhook', {
    url: url.href,
    secret_token: secret,
    allowed_updates: ['message', 'callback_query', 'pre_checkout_query'],
    drop_pending_updates: false,
  });
  const info = await callTelegram('getWebhookInfo', {});
  if (info.url !== url.href) throw new Error('Telegram returned a different address.');
}
