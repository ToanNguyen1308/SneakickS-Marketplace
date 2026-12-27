import http from "node:http";
import express from "express";
import cors from "cors";
import dotenv from "dotenv";

import productRoutes from "./src/routes/productRoutes.js";
import categoryRoutes from "./src/routes/categoryRoutes.js";
import authRoutes from "./src/routes/authRoutes.js";
import bidRoutes from "./src/routes/bidRoutes.js";
import askRoutes from "./src/routes/askRoutes.js";
import transactionRoutes from "./src/routes/transactionRoutes.js";
import verificationRoutes from "./src/routes/verificationRoutes.js";
import ratingRoutes from "./src/routes/ratingRoutes.js";
import followRoutes from "./src/routes/followRoutes.js";
import userRoutes from "./src/routes/userRoutes.js";
import notificationRoutes from "./src/routes/notificationRoutes.js";
import eventRoutes from "./src/routes/eventRoutes.js";
import recommendationRoutes from "./src/routes/recommendationRoutes.js";
import { initIO } from "./src/realtime/io.js";
import {
  notFoundHandler,
  errorHandler,
} from "./src/middlewares/errorHandler.js";

dotenv.config();

const app = express();
const PORT = process.env.PORT || 3000;

app.use(cors());
app.use(express.json());

app.get("/", (req, res) => {
  res.json({
    message: "SneakickS Backend is running",
    version: "2.3.0 (GR2 lan 5 — hybrid, onboarding preferences, size/budget constraints)",
    endpoints: {
      products: [
        "GET    /api/products                          ?page=&limit=&brand=&category=&silhouette=&gender=&search=&sort=  (offset)",
        "GET    /api/products                          ?cursor=&limit=  (keyset pagination)",
        "GET    /api/products/facets                   (brands + silhouettes for filters)",
        "GET    /api/products/:id",
        "GET    /api/products/:id/orderbook?size=42",
        "GET    /api/products/:id/market               (lowest ask / highest bid / last sale per size)",
        "GET    /api/products/:id/sales                ?limit=10",
        "GET    /api/products/:id/price-history        ?days=30",
      ],
      events: [
        "POST   /api/events                            {session_id, events[]}  (guest or auth)",
      ],
      recommendations: [
        "GET    /api/recommendations/trending          ?limit=&exclude=  (recommender, SQL fallback)",
        "GET    /api/recommendations/similar/:id       ?limit=           (content-based, SQL fallback)",
        "GET    /api/recommendations/recently-viewed   ?session_id=&limit=&exclude=  (guest or auth)",
        "GET    /api/recommendations/for-you           ?limit=           (auth: WMF/ALS; guest/new user: trending)",
        "GET    /api/recommendations/also-viewed/:id   ?limit=           (item-based CF, SQL fallback)",
      ],
      categories: [
        "GET    /api/categories",
        "GET    /api/categories/:id/products",
      ],
      auth: [
        "POST   /api/auth/register",
        "POST   /api/auth/login",
        "GET    /api/auth/me                           (auth required)",
      ],
      bids: [
        "POST   /api/bids                              (auth required)",
        "POST   /api/bids/buy-now                      (auth required)",
        "GET    /api/bids/me                           ?page=&limit=&status=  (auth required)",
        "DELETE /api/bids/:id                          (auth required)",
      ],
      asks: [
        "POST   /api/asks                              (auth required)",
        "POST   /api/asks/sell-now                     (auth required)",
        "GET    /api/asks/me                           ?page=&limit=&status=  (auth required)",
        "DELETE /api/asks/:id                          (auth required)",
      ],
      transactions: [
        "GET    /api/transactions/me                   ?page=&limit=&role=&status= (auth required)",
        "GET    /api/transactions/:id                  (auth required, owner or admin)",
        "POST   /api/transactions/:id/ship             (seller only)",
        "POST   /api/transactions/:id/complete         (buyer only)",
        "POST   /api/transactions/:id/rate             {rating, comment}  (buyer only, after completed)",
      ],
      verifications: [
        "GET    /api/admin/verifications               ?result=pending|passed|failed  (admin only)",
        "POST   /api/admin/verifications/:tid/start    (admin only)",
        "POST   /api/admin/verifications/:tid/pass     {notes?}              (admin only)",
        "POST   /api/admin/verifications/:tid/fail     {notes}               (admin only)",
      ],
      sellers: ["GET    /api/sellers/:id/ratings        ?page=&limit="],
      follows: [
        "POST   /api/follows                           {product_id}            (auth required)",
        "DELETE /api/follows/:productId                                        (auth required)",
        "GET    /api/follows/:productId/status                                 (auth required)",
        "GET    /api/users/me/follows                  ?page=&limit=           (auth required)",
        "GET    /api/users/me/preferences                                      (auth required)",
        "PUT    /api/users/me/preferences              {brands[], shoe_size, apparel_size, budget_max}",
      ],
      notifications: [
        "GET    /api/notifications                     ?page=&limit=           (auth required)",
        "GET    /api/notifications/unread-count                                (auth required)",
        "POST   /api/notifications/:id/read                                    (auth required)",
        "POST   /api/notifications/read-all                                    (auth required)",
      ],
      realtime: [
        "WS     /socket.io   join:product/leave:product -> product:update; auth(token) -> notification:new (room user:<id>)",
      ],
    },
  });
});

app.use("/api/products", productRoutes);
app.use("/api/categories", categoryRoutes);
app.use("/api/auth", authRoutes);
app.use("/api/bids", bidRoutes);
app.use("/api/asks", askRoutes);
app.use("/api/transactions", transactionRoutes);
app.use("/api/admin/verifications", verificationRoutes);
app.use("/api/sellers", ratingRoutes);
app.use("/api/follows", followRoutes);
app.use("/api/users", userRoutes);
app.use("/api/notifications", notificationRoutes);
app.use("/api/events", eventRoutes);
app.use("/api/recommendations", recommendationRoutes);

app.use(notFoundHandler);
app.use(errorHandler);

// HTTP server long Express + Socket.IO (real-time order book).
const httpServer = http.createServer(app);
initIO(httpServer);

httpServer.listen(PORT, () => {
  console.log(`Server is running on http://localhost:${PORT}`);
  console.log(`Socket.IO ready on ws://localhost:${PORT}/socket.io`);
});
