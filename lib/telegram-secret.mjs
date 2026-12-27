import { createHmac } from 'node:crypto';

export function webhookSecret(botToken) {
  return createHmac('sha256', botToken).update('gencyxadrop/telegram-webhook/v1').digest('hex');
}
