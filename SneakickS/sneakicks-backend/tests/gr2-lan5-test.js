/**
 * Kiem thu GR2 lan 5: so thich khai bao (onboarding), loc size / ngan sach, hybrid.
 * Chay sau `npm run db:migrate:lan5`, khi backend dang chay (dich vu Python bat hay tat deu PASS):
 *   node tests/gr2-lan5-test.js
 */
import { query, closePool } from "../src/config/db.js";

const BASE = process.env.API_BASE || "http://localhost:3000";
let passed = 0;
let failed = 0;

const check = (name, cond, detail = "") => {
  if (cond) passed += 1;
  else failed += 1;
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${detail ? `  -> ${detail}` : ""}`);
};

const api = async (method, path, { token, body } = {}) => {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: res.status, data: await res.json().catch(() => ({})) };
};

/** Moi goi y ghi "size X from $P" phai con Ask dang mo dung size do voi gia thap nhat <= budget. */
const verifyBuyable = async (items, budget) => {
  const bad = [];
  let checked = 0;
  for (const p of items) {
    const m = /^In (?:your size (\S+)|stock) from \$([\d,]+)/.exec(p.reason || "");
    if (!m) continue;
    checked += 1;
    const size = m[1] || "OS";
    const { rows: [row] } = await query(
      `SELECT MIN(price)::float AS price FROM asks WHERE product_id = $1 AND size = $2 AND status = 'active'`,
      [p.id, size]
    );
    if (row.price === null || (budget && row.price > budget + 0.5)) bad.push(`${p.name} (${size})`);
  }
  return { checked, bad };
};

const main = async () => {
  const stamp = Date.now();
  console.log("\n== 1. So thich khai bao ==");
  const reg = await api("POST", "/api/auth/register", {
    body: { username: `lan5_${stamp}`, email: `lan5_${stamp}@test.local`, password: "test1234" },
  });
  const token = reg.data.token;
  const userId = reg.data.data?.id;

  let r = await api("GET", "/api/users/me/preferences", { token });
  check("User moi chua co so thich, co danh sach hang de chon",
    r.status === 200 && r.data.data === null && r.data.options?.brands?.some((b) => b.brand === "New Balance"),
    `${r.data.options?.brands?.length} hang`);

  r = await api("PUT", "/api/users/me/preferences", { token, body: { brands: ["Khong Ton Tai"] } });
  check("Hang khong ton tai bi tu choi (400)", r.status === 400, r.data.message);
  r = await api("PUT", "/api/users/me/preferences", { token, body: { shoe_size: "99" } });
  check("Size khong hop le bi tu choi (400)", r.status === 400, r.data.message);

  r = await api("PUT", "/api/users/me/preferences", {
    token, body: { brands: ["New Balance"], shoe_size: "42", apparel_size: "M", budget_max: 200 },
  });
  const saved = await api("GET", "/api/users/me/preferences", { token });
  check("Luu va doc lai so thich", r.status === 200 && saved.data.data?.brands?.[0] === "New Balance" &&
    saved.data.data?.shoe_size === "42" && Number(saved.data.data?.budget_max) === 200);

  console.log("\n== 2. Recommended For You cho user moi da khai so thich ==");
  r = await api("GET", "/api/recommendations/for-you?limit=12", { token });
  const items = r.data.data || [];
  const nb = items.filter((p) => p.brand === "New Balance").length;
  check("Goi y dung so thich ngay khi chua co lich su (phan lon New Balance)",
    r.status === 200 && items.length === 12 && nb >= 6, `model=${r.data.model}, ${nb}/12 New Balance`);
  const v1 = await verifyBuyable(items, 200);
  check("Moi goi y 'In your size' con Ask size 42 va <= $200", v1.checked > 0 && v1.bad.length === 0,
    v1.bad.length ? `sai: ${v1.bad.join(", ")}` : `${v1.checked} goi y da doi chieu`);

  console.log("\n== 3. User co lich su (hybrid + size suy ra tu lich su) ==");
  const login = await api("POST", "/api/auth/login", {
    body: { email: "sim_jordan_0001@sim.sneakicks.local", password: "sim12345" },
  });
  r = await api("GET", "/api/recommendations/for-you?limit=12", { token: login.data.token });
  const simItems = r.data.data || [];
  check("User ao co lich su dung hybrid (hoac du phong khi tat Python)",
    r.status === 200 && simItems.length === 12 && /hybrid|trending-sql|preference-sql/.test(r.data.model),
    `model=${r.data.model}`);
  if (r.data.source === "recommender") {
    const v2 = await verifyBuyable(simItems, null);
    check("Goi y 'In your size' cua user ao that su con Ask dung size", v2.checked > 0 && v2.bad.length === 0,
      v2.bad.length ? `sai: ${v2.bad.join(", ")}` : `${v2.checked}/12 goi y con hang dung size`);
  }

  r = await api("GET", "/api/recommendations/for-you?limit=12");
  check("Khach chua dang nhap van nhan Trending", r.status === 200 && /trending/.test(r.data.model),
    `model=${r.data.model}`);

  if (userId) await query(`DELETE FROM users WHERE id = $1`, [userId]);
  console.log(`\nTong ket: ${passed} PASS, ${failed} FAIL`);
  process.exitCode = failed ? 1 : 0;
};

main()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(() => closePool());
