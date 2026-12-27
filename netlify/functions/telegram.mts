import { randomBytes, randomInt, timingSafeEqual } from 'node:crypto';
import { and, desc, eq, gte, sql } from 'drizzle-orm';
import { webhookSecret } from '../../lib/telegram-secret.mjs';
import { db } from '../../db/index.ts';
import { inventory, payments, processedUpdates, users } from '../../db/schema.ts';

type User = { id: number; username?: string; first_name?: string };
type Payment = { currency: string; total_amount: number; invoice_payload: string };
type Message = {
  chat: { id: number };
  from?: User;
  message_id: number;
  text?: string;
  successful_payment?: Payment & { telegram_payment_charge_id: string };
};
type Update = {
  update_id: number;
  message?: Message;
  callback_query?: { id: string; data?: string; from: User; message?: Message };
  pre_checkout_query?: Payment & { id: string; from: User };
};

const cases = [
  ['obsidian', 'Obsidian Glass', 25], ['titanium', 'Titanium Pulse', 75],
  ['gold_enamel', 'Liquid Gold', 200], ['neon_core', 'Neon Core', 40],
  ['carbon_vault', 'Carbon Vault', 120], ['phantom_xtr', 'Phantom XTR', 150],
  ['royal_prism', 'Royal Prism', 300], ['ether_box', 'Ether Box', 500],
  ['hyper_drop', 'Hyper Drop', 750], ['gencyxa_prime', 'Gencyxa Prime', 1000],
] as const;
const packages = [50, 100, 250, 500, 1000, 2500];
const multipliers = [1.5, 2, 3, 5];
const rarityEmoji: Record<string, string> = { common: '⚪', rare: '🔵', epic: '🟣', legendary: '🟡' };
const button = (text: string, callback_data: string) => ({ text, callback_data });
type Keyboard = ReturnType<typeof button>[][];
const back = [button('⬅️ Назад', 'menu:home')];
const menu = [
  [button('🎁 Кейсы', 'menu:cases'), button('⚡ Апгрейдер', 'menu:upgrade')],
  [button('💳 Пополнить', 'menu:topup'), button('👤 Профиль', 'menu:profile')],
];
const escape = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
const chance = (multiplier: number) => 92 / multiplier;

function rollDrop(price: number) {
  const roll = randomInt(100);
  const [value, rarity] = roll < 46 ? [Math.max(5, Math.floor(price * 0.6)), 'common']
    : roll < 74 ? [price, 'common']
    : roll < 90 ? [price * 2, 'rare']
    : roll < 98 ? [price * 5, 'epic']
    : [price * 12, 'legendary'];
  return { itemName: `${value} Stars`, itemValue: value, rarity };
}

function validPayment(payment: Payment, userId: number) {
  const [kind, id, amount, nonce, extra] = payment.invoice_payload.split(':');
  return payment.currency === 'XTR' && kind === 'topup' && id === String(userId)
    && amount === String(payment.total_amount) && packages.includes(payment.total_amount)
    && Boolean(nonce && /^[a-f0-9]{12}$/.test(nonce)) && extra === undefined;
}

export const config = { path: '/api/telegram' };

export default async function webhook(request: Request) {
  if (request.method !== 'POST') return new Response(null, { status: 405, headers: { Allow: 'POST' } });
  const token = process.env.BOT_TOKEN;
  if (!token) return new Response(null, { status: 503 });
  const received = Buffer.from(request.headers.get('X-Telegram-Bot-Api-Secret-Token') ?? '');
  const expected = Buffer.from(webhookSecret(token));
  if (received.length !== expected.length || !timingSafeEqual(received, expected)) {
    return new Response(null, { status: 401 });
  }

  const badRequest = () => new Response(null, { status: 400, headers: { 'X-GencyxaDrop-Webhook': '1' } });
  let update: Update;
  try {
    update = await request.json();
    if (!Number.isSafeInteger(update?.update_id)) return badRequest();
  } catch {
    return badRequest();
  }

  async function telegram(method: string, body: object) {
    const response = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) throw new Error(`Telegram ${method} returned ${response.status}`);
  }

  try {
    const checkout = update.pre_checkout_query;
    if (checkout) {
      const ok = validPayment(checkout, checkout.from.id);
      return Response.json({
        method: 'answerPreCheckoutQuery', pre_checkout_query_id: checkout.id, ok,
        ...(ok ? {} : { error_message: 'Некорректный счёт.' }),
      });
    }

    const callback = update.callback_query;
    const message = callback?.message ?? update.message;
    const user = callback?.from ?? message?.from;
    if (!message || !user) return new Response(null, { status: 204 });
    const data = callback?.data ?? '';
    const payment = message.successful_payment;
    const start = /^\/start(?:@\w+)?(?:\s|$)/.test(message.text ?? '');
    if (!callback && !payment && !start) return new Response(null, { status: 204 });

    const chat_id = message.chat.id;
    const now = Math.floor(Date.now() / 1000);
    const userId = user.id;
    const profile = { userId, username: user.username ?? '', firstName: user.first_name ?? 'Player', createdAt: now };
    const updateUser = { username: profile.username, firstName: profile.firstName };

    const answer = (text?: string, show_alert = false) => callback
      ? telegram('answerCallbackQuery', { callback_query_id: callback.id, text, show_alert })
      : Promise.resolve();
    const send = (text: string, keys: Keyboard = menu) => telegram(callback ? 'editMessageText' : 'sendMessage', {
      chat_id, ...(callback ? { message_id: message.message_id } : {}), text,
      parse_mode: 'HTML', reply_markup: { inline_keyboard: keys },
    });
    const screen = (text: string, keys?: Keyboard) => async () => {
      await answer();
      await send(text, keys);
    };
    const alert = (text: string) => () => answer(text, true);
    const unavailable = alert('Предмет не найден');
    const userFilter = eq(users.userId, userId);
    const itemFilter = and(eq(inventory.userId, userId), eq(inventory.status, 'owned'));
    const [action, argument, multiplier] = data.split(':');

    const reply = await db.transaction(async (tx) => {
      const [claimed] = await tx.insert(processedUpdates).values({ id: update.update_id }).onConflictDoNothing().returning();
      if (!claimed) return;

      if (payment) {
        if (!validPayment(payment, userId)) return;
        const amount = payment.total_amount;
        const [credited] = await tx.insert(payments).values({
          chargeId: payment.telegram_payment_charge_id, userId, amount,
          payload: payment.invoice_payload, createdAt: now,
        }).onConflictDoNothing().returning();
        if (!credited) return;
        await tx.insert(users).values({ ...profile, balance: amount, totalDeposited: amount }).onConflictDoUpdate({
          target: users.userId,
          set: { balance: sql`${users.balance} + ${amount}`, totalDeposited: sql`${users.totalDeposited} + ${amount}` },
        });
        return screen(`✅ Оплата прошла! Баланс пополнен на <b>${amount} ⭐</b>.`);
      }

      const [account] = await tx.insert(users).values(profile).onConflictDoUpdate({
        target: users.userId, set: updateUser,
      }).returning();

      if (start || data === 'menu:home') {
        const title = start ? '👋 Добро пожаловать в <b>GencyxaDrop</b>!' : '🏠 <b>GencyxaDrop</b>';
        return screen(`${title}\n\n💰 Баланс: <b>${account.balance} ⭐</b>\nВыбирай режим ниже:`);
      }
      if (data === 'menu:cases') {
        const buttons = cases.map(([id, title, price]) => button(`${title} • ${price}⭐`, `case:${id}`));
        const rows = [0, 2, 4, 6, 8].map((i) => buttons.slice(i, i + 2));
        return screen('🎁 <b>Премиальные кейсы (10)</b>\nВыбери кейс для открытия:', [...rows, back]);
      }
      if (data === 'menu:topup') {
        const buttons = packages.map((amount) => button(`+${amount} ⭐`, `pay:${amount}`));
        return screen('💳 Выбери пакет Telegram Stars:', [buttons.slice(0, 3), buttons.slice(3), back]);
      }
      if (action === 'pay') {
        const amount = Number(argument);
        if (!packages.includes(amount)) return alert('Неверный пакет');
        return async () => {
          await telegram('sendInvoice', {
            chat_id, currency: 'XTR', provider_token: '',
            title: `Пополнение GencyxaDrop (${amount} ⭐)`,
            description: 'Реальные Telegram Stars на внутренний баланс GencyxaDrop.',
            payload: `topup:${userId}:${amount}:${randomBytes(6).toString('hex')}`,
            prices: [{ label: 'Telegram Stars', amount }],
          });
          await answer('Счёт отправлен!');
        };
      }
      if (data === 'menu:profile' || data === 'menu:upgrade') {
        const upgrading = data === 'menu:upgrade';
        const items = await tx.select().from(inventory).where(itemFilter).orderBy(desc(inventory.id)).limit(upgrading ? 15 : 10);
        const rows = items.map((item) => [
          button(`${rarityEmoji[item.rarity] ?? '⭐'} ${item.itemName} (${item.itemValue}⭐)`,
            `${upgrading ? 'upg_pick' : 'sell'}:${item.id}`),
        ]);
        const title = upgrading ? '⚡ Выбери предмет для апгрейда:' :
          `👤 <b>Профиль</b>\n💰 Баланс: <b>${account.balance} ⭐</b>\n📦 Открыто кейсов: <b>${account.openedCases}</b>\n💳 Пополнено всего: <b>${account.totalDeposited} ⭐</b>\n\n🎒 <b>Инвентарь (последние 10):</b>`;
        return screen(items.length ? title : `${title}\nПока пусто.`, [...rows, back]);
      }

      if (action === 'case') {
        const selected = cases.find(([id]) => id === argument);
        if (!selected) return alert('Кейс не найден');
        const [id, title, price] = selected;
        const [balance] = await tx.update(users).set({
          balance: sql`${users.balance} - ${price}`, openedCases: sql`${users.openedCases} + 1`,
        }).where(and(userFilter, gte(users.balance, price))).returning();
        if (!balance) return alert('Недостаточно звёзд');
        const [item] = await tx.insert(inventory).values({ ...rollDrop(price), userId, createdAt: now }).returning();
        return async () => {
          await answer();
          for (const frame of ['🎰 Прокрутка…', '✨ Выбираем дроп…', '🎁 Почти готово…']) {
            try {
              await send(`📦 <b>${title}</b>\n\n${frame}`, []);
              await new Promise((resolve) => setTimeout(resolve, 550));
            } catch {
              break;
            }
          }
          await send(`🎉 <b>Выпало из «${title}»!</b>\n\n${rarityEmoji[item.rarity]} Предмет: <b>${item.itemName}</b>\n💰 Баланс: <b>${balance.balance} ⭐</b>`, [
            [button(`💰 Продать +${item.itemValue}⭐`, `sell:${item.id}`), button('⚡ Апгрейд', `upg_pick:${item.id}`)],
            [button('🔄 Открыть ещё', `case:${id}`), ...back],
          ]);
          const feed = process.env.WIN_FEED_CHAT_ID;
          if (feed) {
            await telegram('sendMessage', {
              chat_id: feed, parse_mode: 'HTML',
              text: `🎰 <b>GencyxaDrop</b> • Новый выигрыш!\n👤 Игрок: <b>${escape(user.username ? `@${user.username}` : profile.firstName)}</b>\n📦 Источник: кейс «${title}»\n🎁 Дроп: <b>${item.itemName}</b> (${item.itemValue} ⭐)\n✨ Редкость: ${rarityEmoji[item.rarity]} ${item.rarity}`,
            }).catch(() => console.warn('Telegram win notification failed'));
          }
        };
      }

      if (['sell', 'upg_pick', 'upg_go'].includes(action)) {
        const itemId = Number(argument);
        if (!Number.isSafeInteger(itemId) || itemId <= 0) return unavailable;
        const owned = and(itemFilter, eq(inventory.id, itemId));
        const [item] = await tx.select().from(inventory).where(owned).for('update');
        if (!item) return unavailable;
        if (action === 'sell') {
          await tx.update(inventory).set({ status: 'sold' }).where(owned);
          const [balance] = await tx.update(users).set({ balance: sql`${users.balance} + ${item.itemValue}` }).where(userFilter).returning();
          return screen(`✅ Предмет продан за <b>+${item.itemValue} ⭐</b>\n💰 Баланс: <b>${balance.balance} ⭐</b>`);
        }
        if (action === 'upg_pick') {
          const options = multipliers.map((value) => button(`${value}x (${Math.round(chance(value))}%)`, `upg_go:${itemId}:${value}`));
          return screen(`⚡ <b>Апгрейд предмета:</b> ${escape(item.itemName)} (${item.itemValue} ⭐)\nВыбери множитель:`,
            [options.slice(0, 2), options.slice(2), [button('⬅️ Назад', 'menu:upgrade')]]);
        }
        const mult = Number(multiplier);
        if (!multipliers.includes(mult)) return alert('Неверный множитель');
        const won = randomInt(10000) / 100 < chance(mult);
        if (!won) {
          await tx.update(inventory).set({ status: 'lost' }).where(owned);
          return screen('Апгрейд не удался. Предмет потерян.');
        }
        const value = Math.round(item.itemValue * mult);
        await tx.update(inventory).set({ itemName: `${value} Stars`, itemValue: value }).where(owned);
        return screen(`⚡ Апгрейд удался! Новый предмет стоит <b>${value} ⭐</b>.`, [
          [button(`💰 Продать +${value}⭐`, `sell:${itemId}`), button('⚡ Апгрейд', `upg_pick:${itemId}`)], back,
        ]);
      }
      return () => answer();
    });

    if (reply) {
      await reply().catch(() => console.warn('Telegram response failed after database commit'));
    }
    return new Response(null, { status: 204 });
  } catch {
    console.error('Telegram update processing failed');
    return new Response(null, { status: 500 });
  }
}
