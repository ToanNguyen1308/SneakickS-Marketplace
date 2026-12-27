import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent

# .env rieng cua dich vu (neu co) duoc uu tien; thieu bien nao thi lay tu .env cua backend.
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / "sneakicks-backend" / ".env")


def db_params() -> dict:
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "sneakicks"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", "postgres"),
    }


REFRESH_SECONDS = int(os.getenv("REC_REFRESH_SECONDS", "300"))
TRENDING_HALF_LIFE_DAYS = float(os.getenv("REC_TRENDING_HALF_LIFE_DAYS", "7"))
TRENDING_WINDOW_DAYS = float(os.getenv("REC_TRENDING_WINDOW_DAYS", "30"))

# Trong so weighted hybrid ALS,Content,Trending — python -m eval.tune --only hybrid (lan 5):
# trong cac to hop mat <= 1% NDCG@10 so voi ALS don, chon to hop da dang nhat.
HYBRID_BETAS = dict(zip(
    ("als", "content", "trending"),
    (float(x) for x in os.getenv("REC_HYBRID_BETAS", "0.8,0.1,0.1").split(",")),
))

# Mo hinh cho "Recommended For You" — chon theo ket qua eval.offline_eval.
FOR_YOU_MODEL = os.getenv("REC_FOR_YOU_MODEL", "hybrid")
# User co it tuong tac hon nguong nay -> dung Trending (nhom C trong danh gia offline).
MIN_HISTORY = int(os.getenv("REC_MIN_HISTORY", "3"))
