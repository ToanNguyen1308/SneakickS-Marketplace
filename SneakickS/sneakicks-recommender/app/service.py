"""Giu cac mo hinh da fit trong bo nho; tu nap lai du lieu khi qua REFRESH_SECONDS."""
import threading
import time
from datetime import datetime

import pandas as pd

from .config import HYBRID_BETAS, REFRESH_SECONDS, TRENDING_HALF_LIFE_DAYS, TRENDING_WINDOW_DAYS
from .constraints import Market, user_constraints
from .data import Snapshot, load_snapshot
from .models import (
    ALSModel, BPRModel, ContentModel, HybridModel, ItemCFModel, PopularityModel, PreferenceModel,
    RecentlyViewedModel, TrendingModel,
)


class ModelStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._fitted_at = 0.0
        self.snapshot: Snapshot | None = None

    def reload(self) -> None:
        snap = load_snapshot()
        now = pd.Timestamp(datetime.now())
        items = snap.products["id"].to_numpy()
        inter = snap.interactions
        self.popular = PopularityModel().fit(inter, items)
        self.trending = TrendingModel(TRENDING_HALF_LIFE_DAYS, TRENDING_WINDOW_DAYS).fit(inter, items, now)
        self.content = ContentModel().fit(inter, snap.products, now)
        self.recent = RecentlyViewedModel().fit(inter)
        self.itemcf = ItemCFModel().fit(inter, snap.products)
        self.als = ALSModel().fit(inter, snap.products)
        self.bpr = BPRModel().fit(inter, snap.products)
        self.hybrid = HybridModel(
            {"als": self.als, "content": self.content, "trending": self.trending}, HYBRID_BETAS
        )
        self.preference = PreferenceModel().fit(snap.preferences, snap.products, self.trending)
        self.market = Market(snap.market, snap.products)
        self.owned = snap.open_asks.groupby("user")["item"].apply(set).to_dict()
        self.seen = inter.groupby("user")["item"].apply(set).to_dict()
        self.history_size = inter.groupby("user").size().to_dict()
        self.snapshot = snap
        self._fitted_at = time.time()

    def ensure_fresh(self) -> "ModelStore":
        if time.time() - self._fitted_at > REFRESH_SECONDS:
            with self._lock:
                if time.time() - self._fitted_at > REFRESH_SECONDS:
                    self.reload()
        return self

    def constraints_for(self, user: str):
        return user_constraints(self.snapshot.preferences, self.snapshot.usual_sizes, user)

    def model(self, name: str):
        return {
            "content": self.content, "recent": self.recent, "trending": self.trending,
            "popular": self.popular, "itemcf": self.itemcf, "als": self.als, "bpr": self.bpr,
            "hybrid": self.hybrid, "preference": self.preference,
        }[name]

    def stats(self) -> dict:
        snap = self.snapshot
        if snap is None:
            return {}
        inter = snap.interactions
        return {
            "loaded_at": snap.loaded_at.isoformat(timespec="seconds"),
            "products": int(len(snap.products)),
            "users": int(inter["user"].nunique()),
            "interactions": int(len(inter)),
            "by_kind": {k: int(v) for k, v in inter["kind"].value_counts().items()},
            "users_with_preferences": len(snap.preferences),
        }
