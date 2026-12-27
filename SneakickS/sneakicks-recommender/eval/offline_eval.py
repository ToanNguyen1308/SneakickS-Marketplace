"""
Danh gia offline cac mo hinh goi y — chia theo thoi gian (temporal split).

  python -m eval.offline_eval                # du lieu SneakickS, test = 14 ngay cuoi, K = 10
  python -m eval.offline_eval --test-days 21 --k 20

Ba nhom user:
  A. "Mọi sản phẩm"  : sản phẩm đã tương tác trong tập train vẫn được tính (hành vi quay lại xem/mua).
  B. "Sản phẩm mới"  : loại sản phẩm đã tương tác trong train; chỉ đo khả năng gợi ý cái MỚI.
  C. "User mới"      : user có ít hơn `min_train` tương tác trước mốc chia (cold-start).

Relevant cua 1 user = cac san pham co tuong tac trong giai doan test voi trong so >= 1
(xem >= 3 giay, theo doi, dat Bid, mua). Do do binary, NDCG theo IT4613 L07.2.
"""
import argparse
import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import HYBRID_BETAS
from app.models import (
    ALSModel, BPRModel, ContentModel, HybridModel, ItemCFModel, PopularityModel, RandomModel,
    RecentlyViewedModel, TrendingModel,
)
from eval.datasets import load_retailrocket, load_sneakicks

REPORT_DIR = Path(__file__).resolve().parent.parent / "reports"


def temporal_split(inter: pd.DataFrame, test_days: int):
    cutoff = inter["ts"].max() - pd.Timedelta(days=test_days)
    return inter[inter["ts"] < cutoff], inter[inter["ts"] >= cutoff], cutoff


def evaluation_sets(train: pd.DataFrame, test: pd.DataFrame, min_train: int = 3) -> dict:
    """Tap user va dap an (relevant) cho 3 nhom A, B, C. Chi tinh user da dang nhap."""
    registered = lambda df: df[df["user"].str.startswith("u")]
    train_counts = registered(train).groupby("user").size()
    seen = registered(train).groupby("user")["item"].apply(set).to_dict()
    test_pos = registered(test)[registered(test)["w"] >= 1.0]
    relevant = test_pos.groupby("user")["item"].apply(set).to_dict()
    warm = [u for u in relevant if train_counts.get(u, 0) >= min_train]
    cold = [u for u in relevant if train_counts.get(u, 0) < min_train]
    relevant_new = {u: relevant[u] - seen.get(u, set()) for u in warm}
    return {
        "seen": seen,
        "A": (warm, relevant, False),
        "B": ([u for u in warm if relevant_new[u]], relevant_new, True),
        "C": (cold, relevant, False),
    }


def user_metrics(recs: list[int], relevant: set[int], k: int) -> dict:
    hits = [1.0 if r in relevant else 0.0 for r in recs[:k]]
    dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return {
        "precision": sum(hits) / k,
        "recall": sum(hits) / len(relevant),
        "ndcg": dcg / idcg if idcg else 0.0,
        "hit": 1.0 if any(hits) else 0.0,
    }


def evaluate(model, users, relevant, seen, k, exclude_seen, n_items) -> dict:
    rows, shown = [], set()
    for u in users:
        ex = seen.get(u, set()) if exclude_seen else set()
        recs = [r.item for r in model.recommend(u, k=k, exclude=ex)]
        shown.update(recs)
        rows.append(user_metrics(recs, relevant[u], k))
    df = pd.DataFrame(rows)
    out = {m: float(df[m].mean()) for m in ("precision", "recall", "ndcg", "hit")}
    out["coverage"] = len(shown) / n_items
    return out


def evaluate_groups(model, sets: dict, k: int, n_items: int, groups=("A", "B", "C")) -> dict:
    out = {}
    for g in groups:
        users, relevant, exclude_seen = sets[g]
        if g == "B" and isinstance(model, RecentlyViewedModel):
            out[g] = None
            continue
        out[g] = evaluate(model, users, relevant, sets["seen"], k, exclude_seen, n_items)
    return out


def build_models(train: pd.DataFrame, products: pd.DataFrame, cutoff):
    items = products["id"].to_numpy()
    trending = TrendingModel(7, 30).fit(train, items, cutoff)
    content = ContentModel().fit(train, products, cutoff)
    als = ALSModel().fit(train, products)
    betas_label = " + ".join(f"{k} {v:g}" for k, v in HYBRID_BETAS.items())
    return [
        ("Random", RandomModel(seed=7).fit(train, items)),
        ("Popularity", PopularityModel().fit(train, items)),
        ("Trending (half-life 7 ngày)", trending),
        ("Content-based (TF-IDF)", content),
        ("Recently Viewed", RecentlyViewedModel().fit(train)),
        ("Item-based CF", ItemCFModel().fit(train, products)),
        ("WMF/ALS", als),
        ("BPR", BPRModel().fit(train, products)),
        (f"Hybrid ({betas_label})",
         HybridModel({"als": als, "content": content, "trending": trending}, HYBRID_BETAS)),
    ]


# Cau hinh ALS / BPR cho RetailRocket — chon bang python -m eval.tune --dataset retailrocket.
RR_PARAMS = {
    "als": dict(factors=64, regularization=1.0, alpha=40.0, iterations=15),
    "bpr": dict(factors=64, learning_rate=0.05, regularization=0.001, iterations=100),
}


def build_models_retailrocket(train: pd.DataFrame, products: pd.DataFrame, cutoff):
    """RetailRocket khong co thong tin san pham ro rang -> khong co Content-based / Hybrid."""
    items = products["id"].to_numpy()
    return [
        ("Random", RandomModel(seed=7).fit(train, items)),
        ("Popularity", PopularityModel().fit(train, items)),
        ("Trending (half-life 7 ngày)", TrendingModel(7, 30).fit(train, items, cutoff)),
        ("Recently Viewed", RecentlyViewedModel().fit(train)),
        ("Item-based CF", ItemCFModel().fit(train, products)),
        ("WMF/ALS", ALSModel(**RR_PARAMS["als"]).fit(train, products)),
        ("BPR", BPRModel(**RR_PARAMS["bpr"]).fit(train, products)),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=["sneakicks", "retailrocket"], default="sneakicks")
    ap.add_argument("--test-days", type=int, default=14)
    ap.add_argument("--k", type=int, default=10)
    ap.add_argument("--min-train", type=int, default=3)
    args = ap.parse_args()
    k = args.k

    if args.dataset == "retailrocket":
        inter, products = load_retailrocket()
        builder = build_models_retailrocket
    else:
        inter, products = load_sneakicks()
        builder = build_models
    train, test, cutoff = temporal_split(inter, args.test_days)
    sets = evaluation_sets(train, test, args.min_train)

    n_items = len(products)
    n_users = inter.loc[inter["user"].str.startswith("u"), "user"].nunique()
    density = len(inter.drop_duplicates(["user", "item"])) / (inter["user"].nunique() * n_items)
    sizes = {g: len(sets[g][0]) for g in ("A", "B", "C")}

    print(f"Dữ liệu: {len(inter):,} tương tác | {n_users:,} user đăng nhập | {n_items} sản phẩm | mật độ {density:.2%}")
    print(f"Mốc chia: {cutoff:%d/%m/%Y %H:%M} | train {len(train):,} | test {len(test):,}")
    print(f"User đánh giá: A = {sizes['A']} | B = {sizes['B']} | C = {sizes['C']} (K = {k})\n")

    results = []
    for name, model in builder(train, products, cutoff):
        results.append({"model": name, **evaluate_groups(model, sets, k, n_items)})

    def table(key: str, title: str) -> str:
        lines = [f"**{title}**", "",
                 f"| Mô hình | P@{k} | R@{k} | NDCG@{k} | HitRate@{k} | Coverage |",
                 "| :--- | ---: | ---: | ---: | ---: | ---: |"]
        for r in results:
            m = r[key]
            if m is None:
                lines.append(f"| {r['model']} | — | — | — | — | — |")
                continue
            lines.append(
                f"| {r['model']} | {m['precision']:.4f} | {m['recall']:.4f} | {m['ndcg']:.4f} "
                f"| {m['hit']:.4f} | {m['coverage']:.1%} |"
            )
        return "\n".join(lines)

    report = "\n\n".join([
        f"Dữ liệu: {len(inter):,} tương tác, {n_users:,} user đăng nhập, {n_items} sản phẩm, mật độ {density:.2%}. "
        f"Test = {args.test_days} ngày cuối; {sizes['A']} user (A), {sizes['B']} user (B), "
        f"{sizes['C']} user mới (C).",
        table("A", "Kịch bản A — mọi sản phẩm"),
        table("B", "Kịch bản B — chỉ sản phẩm mới"),
        table("C", f"Nhóm C — user mới (ít hơn {args.min_train} tương tác trước mốc chia)"),
    ])
    print(report)

    REPORT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    suffix = "" if args.dataset == "sneakicks" else f"_{args.dataset}"
    (REPORT_DIR / f"offline_eval_{stamp}{suffix}.md").write_text(report + "\n", encoding="utf-8")
    (REPORT_DIR / f"offline_eval_{stamp}{suffix}.json").write_text(
        json.dumps({"dataset": args.dataset, "k": k, "test_days": args.test_days, "cutoff": str(cutoff),
                    "users": sizes, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
