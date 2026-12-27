"""
Kiem tra phan bo tuong tac theo thoi gian, tach user ao (mo phong) va user that.

  python -m eval.describe_time
"""
import psycopg

from app.config import db_params

SQL = """
SELECT CASE WHEN u.email LIKE '%@sim.sneakicks.local' THEN 'sim' ELSE 'real/guest' END AS who,
       COUNT(*) AS events, MIN(e.created_at) AS first, MAX(e.created_at) AS last
  FROM user_events e LEFT JOIN users u ON u.id = e.user_id
 GROUP BY 1 ORDER BY 1
"""


def main():
    with psycopg.connect(**db_params()) as conn, conn.cursor() as cur:
        cur.execute(SQL)
        for row in cur.fetchall():
            print(" | ".join(str(x) for x in row))


if __name__ == "__main__":
    main()
