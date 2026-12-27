import { bigint, bigserial, index, integer, pgTable, text } from 'drizzle-orm/pg-core';

const number = (name: string) => bigint(name, { mode: 'number' });

export const users = pgTable('users', {
  userId: number('user_id').primaryKey(),
  username: text('username'),
  firstName: text('first_name'),
  balance: number('balance').notNull().default(0),
  openedCases: number('opened_cases').notNull().default(0),
  totalDeposited: number('total_deposited').notNull().default(0),
  createdAt: number('created_at').notNull(),
});

export const payments = pgTable('payments', {
  chargeId: text('charge_id').primaryKey(),
  userId: number('user_id').notNull(),
  amount: integer('amount').notNull(),
  payload: text('payload'),
  createdAt: number('created_at').notNull(),
});

export const inventory = pgTable('inventory', {
  id: bigserial('id', { mode: 'number' }).primaryKey(),
  userId: number('user_id').notNull(),
  itemName: text('item_name').notNull(),
  itemValue: number('item_value').notNull(),
  rarity: text('rarity').notNull(),
  status: text('status').notNull().default('owned'),
  createdAt: number('created_at').notNull(),
}, (table) => [index('idx_inv_user').on(table.userId, table.status)]);

export const processedUpdates = pgTable('processed_updates', {
  id: number('id').primaryKey(),
});
