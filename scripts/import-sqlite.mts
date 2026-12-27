import { DatabaseSync } from 'node:sqlite';
import { sql } from 'drizzle-orm';
import { inventory, payments, processedUpdates, users } from '../db/schema.ts';

const path = process.argv[2];
if (!path || !process.env.NETLIFY_DB_URL) {
  console.error('Usage: node scripts/import-sqlite.mts /path/to/bot.db (with the target Netlify database connection configured)');
  process.exit(1);
}

try {
  const source = new DatabaseSync(path, { readOnly: true });
  const { db } = await import('../db/index.ts');
  const read = {
    users: source.prepare('SELECT user_id AS userId, username, first_name AS firstName, balance, opened_cases AS openedCases, total_deposited AS totalDeposited, created_at AS createdAt FROM users'),
    payments: source.prepare('SELECT charge_id AS chargeId, user_id AS userId, amount, payload, created_at AS createdAt FROM payments'),
    inventory: source.prepare('SELECT id, user_id AS userId, item_name AS itemName, item_value AS itemValue, rarity, status, created_at AS createdAt FROM inventory'),
  };

  try {
    source.exec('BEGIN');
    const oldSequence = source.prepare("SELECT seq FROM sqlite_sequence WHERE name = 'inventory'").get();
    const count = await db.transaction(async (tx) => {
      await tx.execute(sql`LOCK TABLE users, payments, inventory, processed_updates IN ACCESS EXCLUSIVE MODE`);
      for (const table of [users, payments, inventory, processedUpdates]) {
        if ((await tx.select().from(table).limit(1)).length) {
          throw new Error('Target database already contains bot records.');
        }
      }

      const counts = { users: 0, payments: 0, inventory: 0 };
      for (const row of read.users.iterate()) {
        await tx.insert(users).values(row as typeof users.$inferInsert);
        counts.users++;
      }
      for (const row of read.payments.iterate()) {
        await tx.insert(payments).values(row as typeof payments.$inferInsert);
        counts.payments++;
      }
      for (const row of read.inventory.iterate()) {
        await tx.insert(inventory).values(row as typeof inventory.$inferInsert);
        counts.inventory++;
      }
      await tx.execute(sql`
        SELECT setval(pg_get_serial_sequence('inventory', 'id'),
          GREATEST(COALESCE(MAX(id), 0), ${Number(oldSequence?.seq ?? 0)}) + 1, false)
        FROM inventory
      `);
      return counts;
    });
    console.log('Rows imported:', count);
  } finally {
    source.close();
    await db.$client.pool?.end();
  }
} catch {
  console.error('Import failed. Verify the SQLite schema, the target connection and that the target tables are empty.');
  process.exitCode = 1;
}
