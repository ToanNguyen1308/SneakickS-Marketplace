/**
 * Kiem thu GR2 lan 4: "Recommended For You" (WMF/ALS) va "Customers Also Viewed" (Item-based CF).
 * Chay khi backend dang chay (dich vu goi y Python bat hay tat deu phai PASS):
 *   node tests/gr2-lan4-test.js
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

const main = async () => {
  console.log("\n== 1. Recommended For You ==");
  const login = await api("POST", "/api/auth/login", {
    body: { email: "sim_jordan_0001@sim.sneakicks.local", password: "sim12345" },
  });
  const token = login.data.token;
  const userId = login.data.data?.id;
  check("Dang nhap user ao persona Jordan", Boolean(token), `user #${userId}`);

  let r = await api("GET", "/api/recommendations/for-you?limit=12", { token });
  const ids = r.data.data?.map((p) => p.id) || [];
  check("For You tra 12 san pham kem rec_request_id",
    r.status === 200 && ids.length === 12 && typeof r.data.rec_request_id === "string",
    `source=${r.data.source}, model=${r.data.model}`);

  const { rows: touched } = await query(
    `SELECT product_id FROM user_events WHERE user_id = $1 AND event_type = 'view'
     UNION SELECT product_id FROM follows WHERE user_id = $1
     UNION SELECT product_id FROM bids WHERE buyer_id = $1
     UNION SELECT product_id FROM transactions WHERE buyer_id = $1
     UNION SELECT product_id FROM asks WHERE seller_id = $1 AND status = 'active'`,
    [userId]
  );
  const touchedSet = new Set(touched.map((x) => x.product_id));
  const repeated = ids.filter((id) => touchedSet.has(id));
  check("For You khong lap lai san pham user da xem / theo doi / mua / dang ban",
    repeated.length === 0, repeated.length ? `lap: ${repeated.join(",")}` : `${touchedSet.size} SP da tuong tac`);

  // Ban du phong (Trending SQL) khong ca nhan hoa nen chi kiem tra gu khi goi y den tu mo hinh.
  if (r.data.source === "recommender") {
    const jordan = r.data.data?.filter((p) => p.brand === "Jordan" || p.brand === "Nike").length;
    check("For You dung gu persona Jordan (phan lon Jordan/Nike)", jordan >= 8, `${jordan}/12 Jordan hoac Nike`);
  }

  r = await api("GET", "/api/recommendations/for-you?limit=12");
  check("Khach chua dang nhap nhan Trending", r.status === 200 && r.data.count === 12 && /trending/.test(r.data.model),
    `model=${r.data.model}`);

  const stamp = Date.now();
  const reg = await api("POST", "/api/auth/register", {
    body: { username: `lan4_${stamp}`, email: `lan4_${stamp}@test.local`, password: "test1234" },
  });
  r = await api("GET", "/api/recommendations/for-you?limit=12", { token: reg.data.token });
  check("User moi dang ky (chua co lich su) nhan Trending", r.status === 200 && r.data.count === 12 &&
    /trending/.test(r.data.model), `model=${r.data.model}`);
  if (reg.data.data?.id) await query(`DELETE FROM users WHERE id = $1`, [reg.data.data.id]);

  console.log("\n== 2. Customers Also Viewed ==");
  r = await api("GET", "/api/recommendations/also-viewed/12?limit=12");
  const also = r.data.data || [];
  check("Also Viewed tra danh sach, khong chua chinh san pham",
    r.status === 200 && also.length >= 8 && also.every((p) => p.id !== 12),
    `source=${r.data.source}, ${also.length} SP, dau tien: ${also[0]?.name}`);
  check("Also Viewed co ly do 'Customers also viewed'", also.every((p) => p.reason === "Customers also viewed"));
  r = await api("GET", "/api/recommendations/also-viewed/999999");
  check("Also Viewed san pham khong ton tai -> 404", r.status === 404);

  console.log("\n== 3. Ghi nhan click ==");
  const session = `lan4-${stamp}`;
  r = await api("POST", "/api/events", {
    token,
    body: {
      session_id: session,
      events: [{ type: "rec_click", product_id: ids[0], source: "rec_for_you", rec_request_id: "test" }],
    },
  });
  const { rows: [click] } = await query(
    `SELECT COUNT(*)::int AS n FROM user_events
      WHERE session_id = $1 AND event_type = 'rec_click' AND source = 'rec_for_you'`,
    [session]
  );
  check("rec_click tu khoi Recommended For You duoc luu", r.status === 202 && click.n === 1);
  await query(`DELETE FROM user_events WHERE session_id = $1`, [session]);

  console.log(`\nTong ket: ${passed} PASS, ${failed} FAIL`);
  process.exitCode = failed ? 1 : 0;
};

main()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(() => closePool());
