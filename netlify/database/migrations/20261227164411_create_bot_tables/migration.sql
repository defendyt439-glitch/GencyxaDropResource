CREATE TABLE "inventory" (
	"id" bigserial PRIMARY KEY,
	"user_id" bigint NOT NULL,
	"item_name" text NOT NULL,
	"item_value" bigint NOT NULL,
	"rarity" text NOT NULL,
	"status" text DEFAULT 'owned' NOT NULL,
	"created_at" bigint NOT NULL
);
--> statement-breakpoint
CREATE TABLE "payments" (
	"charge_id" text PRIMARY KEY,
	"user_id" bigint NOT NULL,
	"amount" integer NOT NULL,
	"payload" text,
	"created_at" bigint NOT NULL
);
--> statement-breakpoint
CREATE TABLE "processed_updates" (
	"id" bigint PRIMARY KEY
);
--> statement-breakpoint
CREATE TABLE "users" (
	"user_id" bigint PRIMARY KEY,
	"username" text,
	"first_name" text,
	"balance" bigint DEFAULT 0 NOT NULL,
	"opened_cases" bigint DEFAULT 0 NOT NULL,
	"total_deposited" bigint DEFAULT 0 NOT NULL,
	"created_at" bigint NOT NULL
);
--> statement-breakpoint
CREATE INDEX "idx_inv_user" ON "inventory" ("user_id","status");