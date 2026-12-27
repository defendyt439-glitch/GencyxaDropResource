import type { DeploySucceededEvent } from '@netlify/functions';
import { registerTelegramWebhook } from '../../lib/register-telegram.mjs';

export default {
  async deploySucceeded({ deploy, site }: DeploySucceededEvent) {
    if (deploy.context !== 'production' || !deploy.publishedAt) return;

    try {
      const url = new URL(site.url);
      url.protocol = 'https:';
      await registerTelegramWebhook(url, process.env.BOT_TOKEN);
      console.info('Telegram confirmed the production webhook address.');
    } catch {
      console.error('Telegram webhook registration failed for the published deploy.');
      throw new Error('Telegram webhook registration failed.');
    }
  },
};
