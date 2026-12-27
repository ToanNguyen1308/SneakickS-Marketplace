"""
Chon tham so tren tap KIEM DINH (khong cham vao 14 ngay test).

  python -m eval.tune                     # Item-CF, ALS, BPR va trong so hybrid
  python -m eval.tune --only hybrid       # chi chon trong so hybrid

  train (truoc moc test)  =  [ fit ............ | validation 7 ngay cuoi ]
  Tieu chi chon: NDCG@10 nhom B (goi y san pham moi) — dung cho khoi "Recommended For You".
"""
import argparse
import itertools
import json
import time
from datetime import datetime

import numpy as np

from app.models import ALSModel, BPRModel, ContentModel, HybridModel, ItemCFModel, TrendingModel
from eval.datasets import load_retailrocket, load_sneakicks
from eval.offline_eval import REPORT_DIR, evaluate_groups, evaluation_sets, temporal_split

GRIDS = {
    "itemcf": (ItemCFModel, {"neighbors": [20, 50, 100]}),
    "als": (ALSModel, {"factors": [8, 16, 32, 64], "regularization": [0.01, 0.1, 1.0, 5.0, 20.0],
                       "alpha": [0.5, 1.0, 5.0, 20.0], "iterations": [15]}),
    "bpr": (BPRModel, {"factors": [16, 32, 64, 128], "learning_rate": [0.005, 0.01, 0.05],
                       "regularization": [0.001, 0.01, 0.1], "iterations": [100]}),
}


# Luoi nho hon cho RetailRocket (du lieu lon hon nhieu, moi lan fit lau hon).
GRIDS_RR = {
    "als": (ALSModel, {"factors": [16, 64], "regularization": [0.1, 1.0, 10.0],
                       "alpha": [1.0, 10.0, 40.0], "iterations": [15]}),
    "bpr": (BPRModel, {"factors": [32, 64], "learning_rate": [0.01, 0.05],
                       "regularization": [0.001, 0.01], "iterations": [100]}),
}


def beta_grid(step: float = 0.1):
    """Moi bo (ALS, Content, Trending) khong am, tong bang 1."""
    n = round(1 / step)
    for a in range(n + 1):
        for c in range(n + 1 - a):
            yield {"als": a / n, "content": c / n, "trending": (n - a - c) / n}


def tune_hybrid(fit_part, products, sets, cutoff, n_items):
    items = products["id"].to_numpy()
    parts = {
        "als": ALSModel().fit(fit_part, products),
        "content": ContentModel().fit(fit_part, products, cutoff),
        "trending": TrendingModel(7, 30).fit(fit_part, items, cutoff),
    }
    rows = []
    for betas in beta_grid():
        m = evaluate_groups(HybridModel(parts, betas), sets, 10, n_items, ("A", "B"))
        rows.append({"params": betas, "ndcg_A": m["A"]["ndcg"], "ndcg_B": m["B"]["ndcg"],
                     "coverage_A": m["A"]["coverage"], "coverage_B": m["B"]["coverage"]})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["itemcf", "als", "bpr", "hybrid"])
    ap.add_argument("--dataset", choices=["sneakicks", "retailrocket"], default="sneakicks")
    args = ap.parse_args()
    rr = args.dataset == "retailrocket"
    grids = GRIDS_RR if rr else GRIDS

    inter, products = load_retailrocket() if rr else load_sneakicks()
    train, _test, _cutoff = temporal_split(inter, 14)
    fit_part, val_part, val_cutoff = temporal_split(train, 7)
    sets = evaluation_sets(fit_part, val_part)
    n_items = len(products)
    print(f"Fit {len(fit_part):,} | validation {len(val_part):,} | "
          f"user A {len(sets['A'][0])}, B {len(sets['B'][0])}\n")

    summary = {}
    names = [args.only] if args.only else [*grids] + ([] if rr else ["hybrid"])
    for name in names:
        t = time.perf_counter()
        if name == "hybrid":
            rows = tune_hybrid(fit_part, products, sets, val_cutoff, n_items)
        else:
            cls, grid = grids[name]
            rows = []
            for values in itertools.product(*grid.values()):
                params = dict(zip(grid.keys(), values))
                m = evaluate_groups(cls(**params).fit(fit_part, products), sets, 10, n_items, ("A", "B"))
                rows.append({"params": params, "ndcg_A": m["A"]["ndcg"], "ndcg_B": m["B"]["ndcg"]})
        rows.sort(key=lambda r: r["ndcg_B"], reverse=True)
        summary[name] = rows
        best = rows[0]
        print(f"{name}: {len(rows)} cấu hình, {time.perf_counter() - t:.1f}s")
        for r in rows[:5]:
            extra = f"  cov B {r['coverage_B']:.1%}" if "coverage_B" in r else ""
            print(f"   NDCG@10 B {r['ndcg_B']:.4f}  A {r['ndcg_A']:.4f}{extra}  {r['params']}")
        print(f"   tệ nhất: B {rows[-1]['ndcg_B']:.4f}  {rows[-1]['params']}  -> tốt nhất {best['params']}\n")
        if name == "hybrid":
            als_only = next(r for r in rows if r["params"]["als"] == 1.0)
            near = [r for r in rows if r["ndcg_B"] >= 0.99 * als_only["ndcg_B"]]
            pick = max(near, key=lambda r: r["coverage_A"])
            print(f"   ALS đơn: B {als_only['ndcg_B']:.4f}, coverage A {als_only['coverage_A']:.1%}")
            print(f"   Chọn (mất <= 1% NDCG so với ALS, đa dạng nhất): {pick['params']} "
                  f"B {pick['ndcg_B']:.4f}, coverage A {pick['coverage_A']:.1%}\n")

    REPORT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    suffix = (f"_{args.dataset}" if rr else "") + (f"_{args.only}" if args.only else "")
    (REPORT_DIR / f"tuning_{stamp}{suffix}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
