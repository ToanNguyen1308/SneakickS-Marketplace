"""
Tim user ao co lich su day va da tung dat Bid / mua (biet duoc size) — de demo goi y.

  python -m eval.find_demo_users            # moi persona 3 user
  python -m eval.find_demo_users runner     # chi persona runner
"""
import sys

import psycopg

from app.config import db_params

SQL = """
SELECT u.email,
       COUNT(e.id) AS views,
       (SELECT COUNT(*) FROM bids b WHERE b.buyer_id = u.id) AS bids,
       (SELECT COUNT(*) FROM transactions t WHERE t.buyer_id = u.id) AS buys
  FROM users u JOIN user_events e ON e.user_id = u.id AND e.event_type = 'view'
 WHERE u.email LIKE %s
 GROUP BY u.id, u.email
HAVING (SELECT COUNT(*) FROM bids b WHERE b.buyer_id = u.id)
     + (SELECT COUNT(*) FROM transactions t WHERE t.buyer_id = u.id) >= 2
 ORDER BY views DESC
 LIMIT 3
"""


def main():
    personas = sys.argv[1:] or ["jordan", "budget", "runner", "street", "reseller"]
    with psycopg.connect(**db_params()) as conn:
        for p in personas:
            for row in conn.execute(SQL, (f"sim_{p}_%",)).fetchall():
                print(" | ".join(str(x) for x in row))


if __name__ == "__main__":
    main()
