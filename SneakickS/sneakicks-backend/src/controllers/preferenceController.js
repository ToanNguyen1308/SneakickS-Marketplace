import * as preferenceModel from "../models/preferenceModel.js";
import { SIZE_SETS } from "../utils/sizes.js";

const MAX_BRANDS = 10;
const BUDGET_MIN = 20;
const BUDGET_MAX = 5000;

/** GET /api/users/me/preferences — so thich da khai bao + cac lua chon hop le cho form. */
export const getMyPreferences = async (req, res) => {
  const [prefs, brands] = await Promise.all([
    preferenceModel.findByUser(req.user.id),
    preferenceModel.listBrands(),
  ]);
  res.json({
    success: true,
    data: prefs,
    options: { brands, shoeSizes: SIZE_SETS.shoe, apparelSizes: SIZE_SETS.apparel },
  });
};

/** PUT /api/users/me/preferences  { brands: [], shoe_size, apparel_size, budget_max } */
export const putMyPreferences = async (req, res) => {
  const { brands = [], shoe_size: shoeSize = null, apparel_size: apparelSize = null,
    budget_max: budgetRaw = null } = req.body || {};

  if (!Array.isArray(brands) || brands.length > MAX_BRANDS) {
    return res.status(400).json({ success: false, message: `brands must be an array of at most ${MAX_BRANDS}` });
  }
  const known = new Set((await preferenceModel.listBrands()).map((b) => b.brand));
  const unknown = brands.filter((b) => !known.has(b));
  if (unknown.length) {
    return res.status(400).json({ success: false, message: `Unknown brands: ${unknown.join(", ")}` });
  }
  if (shoeSize !== null && !SIZE_SETS.shoe.includes(String(shoeSize))) {
    return res.status(400).json({ success: false, message: "Invalid shoe_size" });
  }
  if (apparelSize !== null && !SIZE_SETS.apparel.includes(String(apparelSize))) {
    return res.status(400).json({ success: false, message: "Invalid apparel_size" });
  }
  let budgetMax = null;
  if (budgetRaw !== null && budgetRaw !== "") {
    budgetMax = Number(budgetRaw);
    if (!Number.isFinite(budgetMax) || budgetMax < BUDGET_MIN || budgetMax > BUDGET_MAX) {
      return res.status(400).json({
        success: false, message: `budget_max must be between ${BUDGET_MIN} and ${BUDGET_MAX}`,
      });
    }
  }

  const saved = await preferenceModel.upsert(req.user.id, {
    brands: [...new Set(brands)],
    shoeSize: shoeSize === null ? null : String(shoeSize),
    apparelSize: apparelSize === null ? null : String(apparelSize),
    budgetMax,
  });
  res.json({ success: true, data: saved });
};
