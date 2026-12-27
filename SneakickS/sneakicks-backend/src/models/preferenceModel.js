import { query } from "../config/db.js";

export const findByUser = async (userId) => {
  const { rows } = await query(
    `SELECT brands, shoe_size, apparel_size, budget_max, updated_at
       FROM user_preferences WHERE user_id = $1`,
    [userId]
  );
  return rows[0] || null;
};

export const upsert = async (userId, { brands, shoeSize, apparelSize, budgetMax }) => {
  const { rows } = await query(
    `INSERT INTO user_preferences (user_id, brands, shoe_size, apparel_size, budget_max, updated_at)
     VALUES ($1, $2, $3, $4, $5, NOW())
     ON CONFLICT (user_id) DO UPDATE
        SET brands = EXCLUDED.brands, shoe_size = EXCLUDED.shoe_size,
            apparel_size = EXCLUDED.apparel_size, budget_max = EXCLUDED.budget_max,
            updated_at = NOW()
     RETURNING brands, shoe_size, apparel_size, budget_max, updated_at`,
    [userId, brands, shoeSize, apparelSize, budgetMax]
  );
  return rows[0];
};

export const listBrands = async () => {
  const { rows } = await query(
    `SELECT brand, COUNT(*)::int AS count FROM products GROUP BY brand ORDER BY count DESC, brand ASC`
  );
  return rows;
};
