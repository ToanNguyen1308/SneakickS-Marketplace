/**
 * Migration GR2 lan 5: them bang user_preferences vao DB dang chay.
 * Chi THEM, khong xoa du lieu (khac `npm run db:migrate` la tao lai toan bo DB).
 *
 *   npm run db:migrate:lan5
 */
import dotenv from "dotenv";
import { query, closePool } from "../config/db.js";

dotenv.config();

const DDL = `
CREATE TABLE IF NOT EXISTS user_preferences (
    user_id      INT           PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    brands       TEXT[]        NOT NULL DEFAULT '{}',
    shoe_size    VARCHAR(10),
    apparel_size VARCHAR(10),
    budget_max   DECIMAL(10,2) CHECK (budget_max IS NULL OR budget_max > 0),
    updated_at   TIMESTAMP     NOT NULL DEFAULT NOW()
);`;

const main = async () => {
  try {
    await query(DDL);
    console.log("[migrate-lan5] user_preferences ready.");
  } catch (err) {
    console.error("[migrate-lan5] ERROR:", err.message);
    process.exitCode = 1;
  } finally {
    await closePool();
  }
};

main();
