"""
Nguon du lieu cho danh gia offline. Moi loader tra ve DataFrame chung:
    user (str), item (int), ts (datetime64), w (float), kind (str)

- sneakicks   : du lieu tren DB (mo phong persona + nguoi dung that).
- retailrocket: file events.csv tai tu Kaggle (dat vao data/retailrocket/), dung tu lan 4.
"""
from pathlib import Path

import pandas as pd

from app.data import W_BID, W_BUY, W_VIEW, load_snapshot, simulation_scope

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_sneakicks(simulation_only: bool = True):
    """
    simulation_only=True: chi lay tuong tac cua user ao, den het khoang thoi gian cua bo mo phong.
    Vai su kien ngoai mo phong (duyet web thu, bai kiem thu dat Bid) se lam lech moc
    "14 ngay cuoi" va thay doi so lieu giua cac lan chay neu khong loai ra.
    """
    snap = load_snapshot()
    inter = snap.interactions
    if simulation_only:
        end, sim_users = simulation_scope()
        inter = inter[inter["user"].isin(sim_users)]
        if end is not None:
            inter = inter[inter["ts"] <= end]
    return inter, snap.products


def load_retailrocket(path: Path | None = None, max_items: int = 5000, min_user_events: int = 5):
    """
    RetailRocket (Kaggle): view / addtocart / transaction cua khach that tren 1 trang TMDT.
    Anh xa sang trong so cua SneakickS: view = xem (1), addtocart ~ dat Bid (4), transaction = mua (6).

    Lam sach: giu `max_items` san pham nhieu tuong tac nhat (de ma tran do giong cua Item-based
    vua bo nho) roi giu khach co it nhat `min_user_events` su kien tren cac san pham do.
    Tra ve (interactions, products) — products chi co id va ten gia, khong co thong tin noi dung.
    """
    path = path or DATA_DIR / "retailrocket" / "events.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing {path} — download events.csv from Kaggle RetailRocket.")
    df = pd.read_csv(path, usecols=["timestamp", "visitorid", "event", "itemid"])
    top_items = df["itemid"].value_counts().head(max_items).index
    df = df[df["itemid"].isin(top_items)]
    counts = df["visitorid"].value_counts()
    df = df[df["visitorid"].isin(counts[counts >= min_user_events].index)]

    weights = {"view": W_VIEW, "addtocart": W_BID, "transaction": W_BUY}
    kinds = {"view": "view", "addtocart": "bid", "transaction": "buy"}
    inter = pd.DataFrame({
        "user": "u" + df["visitorid"].astype(str),
        "item": df["itemid"].astype(int),
        "ts": pd.to_datetime(df["timestamp"], unit="ms"),
        "w": df["event"].map(weights).astype(float),
        "kind": df["event"].map(kinds),
    }).reset_index(drop=True)
    ids = sorted(inter["item"].unique())
    products = pd.DataFrame({"id": ids, "name": [f"Item {i}" for i in ids]})
    return inter, products
