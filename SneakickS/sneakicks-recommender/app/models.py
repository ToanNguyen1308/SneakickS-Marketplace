"""
Cac mo hinh goi y.

Baseline (GR2 lan 3):
  RandomModel          : ngau nhien (moc duoi khi danh gia)
  PopularityModel      : tong trong so tuong tac toan thoi gian
  TrendingModel        : tong trong so co giam dan theo thoi gian (half-life)
  ContentModel         : TF-IDF tren thuoc tinh san pham + cosine kNN; ho so user = trung binh
                         co trong so cac san pham da tuong tac (IT4613 L04)
  RecentlyViewedModel  : cac san pham xem gan nhat

Loc cong tac (GR2 lan 4) — chi dung hanh vi, khong dung thong tin san pham:
  ItemCFModel          : cosine giua cac cot san pham, giu top-N lang gieng (IT4613 L02)
  ALSModel             : WMF giai bang ALS, do tin cay c = 1 + alpha * w (IT4613 L03, Hu et al. 2008)
  BPRModel             : Bayesian Personalized Ranking (IT4613 L03, Rendle et al. 2009)
"""
import math
import re
import warnings
import zlib
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

# implicit kiem tra bien moi truong OPENBLAS_NUM_THREADS; luong BLAS da duoc gioi han bang threadpool_limits.
warnings.filterwarnings("ignore", message="OpenBLAS is configured")

DAY = pd.Timedelta(days=1)


@dataclass
class Rec:
    item: int
    score: float
    reason: str


def _top_k(items: np.ndarray, scores: np.ndarray, k: int, exclude, reason) -> list[Rec]:
    out: list[Rec] = []
    for idx in np.argsort(-scores, kind="stable"):
        item = int(items[idx])
        if item in exclude:
            continue
        out.append(Rec(item, float(scores[idx]), reason(idx) if callable(reason) else reason))
        if len(out) == k:
            break
    return out


class RandomModel:
    name = "random"

    def __init__(self, seed: int = 42):
        self.seed = seed

    def fit(self, interactions: pd.DataFrame, items: np.ndarray, now=None):
        self.items = np.asarray(items)
        return self

    def recommend(self, user=None, k=10, exclude=()):
        rng = np.random.default_rng([self.seed, zlib.crc32(str(user).encode())])
        return _top_k(self.items, rng.random(len(self.items)), k, set(exclude), "Random")


class PopularityModel:
    name = "popular"

    def fit(self, interactions: pd.DataFrame, items: np.ndarray, now=None):
        self.items = np.asarray(items)
        totals = interactions.groupby("item")["w"].sum()
        self.scores = totals.reindex(self.items, fill_value=0.0).to_numpy(float)
        return self

    def recommend(self, user=None, k=10, exclude=()):
        return _top_k(self.items, self.scores, k, set(exclude), "Most popular")


class TrendingModel:
    name = "trending"

    def __init__(self, half_life_days: float = 7.0, window_days: float = 30.0):
        self.half_life = half_life_days
        self.window = window_days

    def fit(self, interactions: pd.DataFrame, items: np.ndarray, now=None):
        self.items = np.asarray(items)
        now = pd.Timestamp(now) if now is not None else interactions["ts"].max()
        age = (now - interactions["ts"]) / DAY
        recent = interactions[(age >= 0) & (age <= self.window)]
        decay = np.power(0.5, age[recent.index] / self.half_life)
        totals = (recent["w"] * decay).groupby(recent["item"]).sum()
        self.scores = totals.reindex(self.items, fill_value=0.0).to_numpy(float)
        return self

    def recommend(self, user=None, k=10, exclude=()):
        return _top_k(self.items, self.scores, k, set(exclude), "Trending now")

    def score_vector(self, user=None):
        return self.scores

    def explain(self, user, idx) -> str:
        return "Trending now"


def _slug(text) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text or "").lower()).strip("_")


def product_document(p) -> str:
    """Bieu dien 1 san pham thanh chuoi token cho TF-IDF."""
    band = int(math.log2(max(float(p.retail_price or 25), 25) / 25))
    tokens = [
        f"brand_{_slug(p.brand)}", f"brand_{_slug(p.brand)}",
        f"sil_{_slug(p.silhouette)}", f"sil_{_slug(p.silhouette)}",
        f"cat_{_slug(p.category)}", f"gender_{p.gender}",
        f"color_{_slug(p.colorway)}", f"price_{band}",
    ]
    words = re.findall(r"[a-z0-9]+", f"{p.name} {p.tags or ''}".lower())
    return " ".join(tokens + words)


class ContentModel:
    name = "content"

    def __init__(self, profile_half_life_days: float = 30.0):
        self.profile_half_life = profile_half_life_days

    def fit(self, interactions: pd.DataFrame, products: pd.DataFrame, now=None):
        self.products = products.reset_index(drop=True)
        self.items = self.products["id"].to_numpy()
        self.index = {int(i): n for n, i in enumerate(self.items)}
        vec = TfidfVectorizer(token_pattern=r"[^ ]+", sublinear_tf=True)
        self.X = vec.fit_transform(self.products.apply(product_document, axis=1))
        self.sim = (self.X @ self.X.T).toarray()
        np.fill_diagonal(self.sim, 0.0)

        now = pd.Timestamp(now) if now is not None else interactions["ts"].max()
        inter = interactions[interactions["item"].isin(self.index)].copy()
        inter["dw"] = inter["w"] * np.power(0.5, ((now - inter["ts"]) / DAY).clip(lower=0) / self.profile_half_life)
        per_item = inter.groupby(["user", "item"])["dw"].sum().reset_index()
        per_item["row"] = per_item["item"].map(self.index)
        self.history = {
            u: (g["row"].to_numpy(), g["dw"].to_numpy(float))
            for u, g in per_item.groupby("user", sort=False)
        }
        return self

    def _reason_similar(self, base: int, other: int) -> str:
        a, b = self.products.iloc[base], self.products.iloc[other]
        if a.silhouette == b.silhouette:
            return f"Same silhouette · {a.silhouette}"
        if a.brand == b.brand:
            return f"More from {a.brand}"
        return "Similar style"

    def similar(self, item_id: int, k=10, exclude=()) -> list[Rec]:
        base = self.index.get(int(item_id))
        if base is None:
            return []
        ex = set(exclude) | {int(item_id)}
        return _top_k(self.items, self.sim[base], k, ex, lambda idx: self._reason_similar(base, idx))

    def score_vector(self, user):
        if user not in self.history:
            return None
        rows, weights = self.history[user]
        return self.sim[:, rows] @ weights

    def explain(self, user, idx) -> str:
        rows, weights = self.history[user]
        j = rows[int(np.argmax(self.sim[idx, rows] * weights))]
        return f"Because you viewed {self.products.iloc[j]['name']}"

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        scores = self.score_vector(user)
        if scores is None:
            return []
        return _top_k(self.items, scores, k, set(exclude), lambda idx: self.explain(user, idx))


class RecentlyViewedModel:
    name = "recent"

    def fit(self, interactions: pd.DataFrame, items=None, now=None):
        views = interactions[interactions["kind"] == "view"].sort_values("ts", ascending=False)
        views = views.drop_duplicates(["user", "item"])
        self.by_user = {u: g["item"].tolist() for u, g in views.groupby("user", sort=False)}
        return self

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        ex = set(exclude)
        seq = [i for i in self.by_user.get(user, []) if i not in ex][:k]
        return [Rec(int(i), float(len(seq) - n), "Recently viewed") for n, i in enumerate(seq)]


class UserItemMatrix:
    """Ma tran user x san pham; o (u, i) = log(1 + tong trong so tuong tac cua u voi i).

    log nen bot user xem lap lai mot san pham hang chuc lan, de khong lan at tin hieu mua/Bid.
    """

    def __init__(self, interactions: pd.DataFrame, products: pd.DataFrame):
        self.products = products.reset_index(drop=True)
        self.items = self.products["id"].to_numpy()
        self.index = {int(i): n for n, i in enumerate(self.items)}
        inter = interactions[interactions["item"].isin(self.index)]
        agg = inter.groupby(["user", "item"])["w"].sum().reset_index()
        self.users = agg["user"].unique()
        self.uindex = {u: n for n, u in enumerate(self.users)}
        self.R = csr_matrix(
            (np.log1p(agg["w"].to_numpy(float)),
             (agg["user"].map(self.uindex).to_numpy(), agg["item"].map(self.index).to_numpy())),
            shape=(len(self.users), len(self.items)),
        )

    def history(self, user):
        u = self.uindex.get(user)
        if u is None:
            return None
        row = self.R[u]
        return (row.indices, row.data) if row.nnz else None

    def name(self, idx: int) -> str:
        return self.products.iloc[idx]["name"]


class ItemCFModel:
    name = "itemcf"

    def __init__(self, neighbors: int = 50):
        self.neighbors = neighbors

    def fit(self, interactions: pd.DataFrame, products: pd.DataFrame, now=None):
        self.m = UserItemMatrix(interactions, products)
        self.items, self.index = self.m.items, self.m.index
        cols = normalize(self.m.R.tocsc(), norm="l2", axis=0)
        sim = (cols.T @ cols).toarray()
        np.fill_diagonal(sim, 0.0)
        if self.neighbors < sim.shape[1]:
            drop = np.argpartition(-sim, self.neighbors, axis=1)[:, self.neighbors:]
            np.put_along_axis(sim, drop, 0.0, axis=1)
        self.sim = sim  # dong j = top-N lang gieng cua san pham j
        return self

    def similar(self, item_id: int, k=10, exclude=()) -> list[Rec]:
        base = self.index.get(int(item_id))
        if base is None:
            return []
        ex = set(exclude) | {int(item_id)}
        recs = _top_k(self.items, self.sim[base], k, ex, "Customers also viewed")
        return [r for r in recs if r.score > 0]

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        hist = self.m.history(user)
        if hist is None:
            return []
        rows, weights = hist
        scores = weights @ self.sim[rows]
        seen = set(rows.tolist())

        def reason(idx):
            if idx in seen:
                return "You viewed this before"
            return f"Because you viewed {self.m.name(rows[int(np.argmax(self.sim[rows, idx]))])}"

        return [r for r in _top_k(self.items, scores, k, set(exclude), reason) if r.score > 0]


class _FactorModel:
    """Phan chung cua ALS va BPR: diem = vector user . vector san pham."""

    def _set_factors(self, user_factors, item_factors):
        self.user_f = np.asarray(user_factors, dtype=float)
        self.item_f = np.asarray(item_factors, dtype=float)
        norms = np.linalg.norm(self.item_f, axis=1, keepdims=True)
        self.item_unit = self.item_f / np.where(norms == 0, 1, norms)

    def score_vector(self, user):
        u = self.m.uindex.get(user)
        if u is None or self.m.history(user) is None:
            return None
        return self.item_f @ self.user_f[u]

    def explain(self, user, idx) -> str:
        rows, _weights = self.m.history(user)
        if idx in set(rows.tolist()):
            return "You viewed this before"
        closeness = self.item_unit[rows] @ self.item_unit[idx]
        return f"Because you viewed {self.m.name(rows[int(np.argmax(closeness))])}"

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        scores = self.score_vector(user)
        if scores is None:
            return []
        return _top_k(self.items, scores, k, set(exclude), lambda idx: self.explain(user, idx))


class ALSModel(_FactorModel):
    name = "als"

    # Mac dinh = cau hinh tot nhat tren tap kiem dinh (python -m eval.tune).
    def __init__(self, factors=8, regularization=5.0, alpha=0.5, iterations=15, seed=7):
        self.params = dict(factors=factors, regularization=regularization, alpha=alpha,
                           iterations=iterations)
        self.seed = seed

    def fit(self, interactions: pd.DataFrame, products: pd.DataFrame, now=None):
        from implicit.als import AlternatingLeastSquares

        self.m = UserItemMatrix(interactions, products)
        self.items = self.m.items
        model = AlternatingLeastSquares(**self.params, random_state=self.seed, num_threads=1,
                                        calculate_training_loss=False)
        with threadpool_limits(1, "blas"):
            model.fit(self.m.R.astype(np.float32), show_progress=False)
        self._set_factors(model.user_factors, model.item_factors)
        return self


class BPRModel(_FactorModel):
    name = "bpr"

    # Mac dinh = cau hinh tot nhat tren tap kiem dinh (python -m eval.tune).
    def __init__(self, factors=16, learning_rate=0.005, regularization=0.001, iterations=100, seed=7):
        self.params = dict(factors=factors, learning_rate=learning_rate,
                           regularization=regularization, iterations=iterations)
        self.seed = seed

    def fit(self, interactions: pd.DataFrame, products: pd.DataFrame, now=None):
        from implicit.bpr import BayesianPersonalizedRanking

        self.m = UserItemMatrix(interactions, products)
        self.items = self.m.items
        model = BayesianPersonalizedRanking(**self.params, random_state=self.seed, num_threads=1)
        with threadpool_limits(1, "blas"):
            model.fit(self.m.R.astype(np.float32), show_progress=False)
        self._set_factors(model.user_factors, model.item_factors)
        return self


def _minmax(s: np.ndarray) -> np.ndarray:
    lo, hi = float(s.min()), float(s.max())
    return (s - lo) / (hi - lo) if hi > lo else np.zeros_like(s, dtype=float)


class PreferenceModel:
    """Goi y cho user moi tu so thich khai bao (hang, ngan sach) — gom mot phan Trending.

    diem = (0.7 * trung_hang + 0.3 * trending chuan hoa) * muc_vua_ngan_sach
    """

    name = "preference"

    def __init__(self, brand_weight: float = 0.7):
        self.brand_weight = brand_weight

    def fit(self, preferences: dict, products: pd.DataFrame, trending: "TrendingModel"):
        self.prefs = preferences
        self.products = products.reset_index(drop=True)
        self.items = self.products["id"].to_numpy()
        self.brands = self.products["brand"].to_numpy()
        self.retail = self.products["retail_price"].to_numpy(float)
        self.trend = _minmax(trending.score_vector())
        return self

    def score_vector(self, user):
        p = self.prefs.get(user)
        if not p or not (p["brands"] or p["budget"]):
            return None
        liked = np.isin(self.brands, p["brands"]).astype(float) if p["brands"] else np.zeros(len(self.items))
        score = self.brand_weight * liked + (1 - self.brand_weight) * self.trend
        if p["budget"]:
            b = p["budget"]
            score = score * np.where(self.retail <= b, 1.0, np.exp(-(self.retail - b) / (0.35 * b)))
        return score

    def explain(self, user, idx) -> str:
        brand = self.brands[idx]
        return f"Because you like {brand}" if brand in self.prefs[user]["brands"] else "Trending now"

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        scores = self.score_vector(user)
        if scores is None:
            return []
        return _top_k(self.items, scores, k, set(exclude), lambda idx: self.explain(user, idx))


class HybridModel:
    """Weighted hybrid (IT4613 L06): diem = sum(beta_k * diem_k chuan hoa ve [0, 1]).

    Cac mo hinh thanh phan da fit tren cung catalog (cung thu tu san pham theo id) va co
    score_vector / explain. Thanh phan khong co diem cho user (vd. user moi) duoc bo qua.
    Ly do goi y lay tu thanh phan dong gop nhieu nhat cho san pham do.
    """

    name = "hybrid"

    def __init__(self, parts: dict, betas: dict):
        self.parts = parts
        self.betas = {name: b for name, b in betas.items() if b > 0}
        self.items = next(iter(parts.values())).items

    def recommend(self, user, k=10, exclude=()) -> list[Rec]:
        contribs = {}
        for name, beta in self.betas.items():
            s = self.parts[name].score_vector(user)
            if s is None:
                continue
            lo, hi = float(s.min()), float(s.max())
            if hi > lo:
                contribs[name] = beta * (s - lo) / (hi - lo)
        if not contribs:
            return []
        names = list(contribs)
        stack = np.vstack([contribs[n] for n in names])

        def reason(idx):
            return self.parts[names[int(np.argmax(stack[:, idx]))]].explain(user, idx)

        return _top_k(self.items, stack.sum(axis=0), k, set(exclude), reason)
