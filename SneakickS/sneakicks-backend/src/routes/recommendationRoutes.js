import express from "express";
import {
  getTrending,
  getSimilar,
  getRecentlyViewed,
  getForYou,
  getAlsoViewed,
} from "../controllers/recommendationController.js";
import { optionalAuth } from "../middlewares/authMiddleware.js";
import { asyncHandler } from "../middlewares/errorHandler.js";

const router = express.Router();

router.get("/trending", asyncHandler(getTrending));
router.get("/similar/:id", asyncHandler(getSimilar));
router.get("/also-viewed/:id", asyncHandler(getAlsoViewed));
router.get("/recently-viewed", optionalAuth, asyncHandler(getRecentlyViewed));
router.get("/for-you", optionalAuth, asyncHandler(getForYou));

export default router;
