import { registerTelegramWebhook } from '../lib/register-telegram.mjs';

try {
  await registerTelegramWebhook(process.argv[2], process.env.BOT_TOKEN);
  console.log('Telegram confirmed the webhook address.');
} catch {
  console.error('Webhook registration could not be verified.');
  process.exitCode = 1;
}
