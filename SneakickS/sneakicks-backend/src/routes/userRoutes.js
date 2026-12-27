import express from "express";
import { requireAuth } from "../middlewares/authMiddleware.js";
import { asyncHandler } from "../middlewares/errorHandler.js";
import { getMyFollows } from "../controllers/followController.js";
import { getMyPreferences, putMyPreferences } from "../controllers/preferenceController.js";

const router = express.Router();

// GET /api/users/me/follows  -> danh sach wishlist cua user hien tai
router.get("/me/follows", requireAuth, asyncHandler(getMyFollows));

// So thich khai bao khi dang ky (GR2 lan 5): hang, size, ngan sach
router.get("/me/preferences", requireAuth, asyncHandler(getMyPreferences));
router.put("/me/preferences", requireAuth, asyncHandler(putMyPreferences));

export default router;
